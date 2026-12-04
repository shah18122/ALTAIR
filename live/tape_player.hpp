// live/tape_player.hpp -- play a recorded session tape back onto the price bus.
//
// The OBI sim plan's phase 2 (docs/OBI_OPTION_SIM_PLAN.md): a recorder tape
// (data/store/tapes/<day>/*.tape) or an engine tape (data/live/tapes/*.tape)
// holds the bus frames exactly as they arrived. Played back through
// altair_price_service --replay-tape, the CURRENT pages (Terminal, Order Book,
// Option Chain, ladder) show the session unchanged, every frame flagged
// REPLAY. Feed time drives every clock: nothing reads the wall clock for a
// market decision.
//
// This header is the part with no sockets: TapeFrames walks a tape frame by
// frame (trades, books, quotes), and ReplayClock decides when each frame is
// due from the controls the desktop writes to data/live/replay_control.json --
// play / pause, step one event, step one minute, speed (1x, 10x, 100x, max)
// and jump to a time. A jump back re-reads the tape from the start at max
// speed, so every book is rebuilt as it was, never guessed.

#pragma once

#include <live/tape.hpp>
#include <server/price_payload.hpp>
#include <server/protocol.hpp>
#include <server/quote_payload.hpp>

#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <optional>
#include <sstream>
#include <string>
#include <vector>

namespace altair::live {

/// One frame off a tape: a price (trades or book topic) or a quote.
struct TapeFrame {
    std::uint32_t topic = 0;
    std::int64_t engine_ns = 0;   ///< the frame's feed time
    DecodedPrice price{};         ///< topic kTopicTrades / kTopicBook
    QuotePayload quote{};         ///< topic kTopicQuote
};

/// Frames of a tape in order, across its Data records. Control records
/// (connects, stale, ...) carry no market data and are skipped.
class TapeFrames {
public:
    explicit TapeFrames(const std::string& path) : path_(path), in_(path) {}
    [[nodiscard]] bool ok() const noexcept { return in_.ok(); }
    [[nodiscard]] const std::string& path() const noexcept { return path_; }
    /// Frames the tape's bytes would not decode as (a damaged record): skipped, counted.
    [[nodiscard]] std::uint64_t bad() const noexcept { return bad_; }

    bool next(TapeFrame& f) {
        for (;;) {
            while (buf_.size() - at_ >= kFrameHeaderBytes) {
                const auto h = decode_header(buf_.data() + at_, buf_.size() - at_);
                if (!h) { ++bad_; buf_.clear(); at_ = 0; break; }
                const std::size_t need = kFrameHeaderBytes + h->payload_len;
                if (buf_.size() - at_ < need) break;
                const std::uint8_t* body = buf_.data() + at_ + kFrameHeaderBytes;
                at_ += need;
                f.topic = h->topic;
                f.engine_ns = h->engine_time_ns;
                if (h->topic == kTopicQuote) {
                    const auto q = decode_quote(body, h->payload_len);
                    if (!q) { ++bad_; continue; }
                    f.quote = *q;
                    return true;
                }
                if (h->topic == kTopicTrades || h->topic == kTopicBook) {
                    const auto d = decode_price(body, h->payload_len);
                    if (!d) { ++bad_; continue; }
                    f.price = *d;
                    return true;
                }
                // another topic: not market data the pages read
            }
            if (at_ > 0) { buf_.erase(buf_.begin(), buf_.begin() + static_cast<std::ptrdiff_t>(at_)); at_ = 0; }
            TapeRecord r;
            if (!in_.next(r)) return false;
            if (r.kind == TapeKind::Connected) { buf_.clear(); continue; }
            if (r.kind != TapeKind::Data) continue;
            buf_.insert(buf_.end(), r.bytes.begin(), r.bytes.end());
        }
    }

private:
    std::string path_;
    TapeReader in_;
    std::vector<std::uint8_t> buf_;
    std::size_t at_ = 0;
    std::uint64_t bad_ = 0;
};

/// IST seconds of the day of a feed time.
[[nodiscard]] inline int ist_second_of_day(std::int64_t ns) noexcept {
    const std::int64_t s = ns / 1'000'000'000LL + 19'800;
    return static_cast<int>(((s % 86'400) + 86'400) % 86'400);
}

/// What the desktop asks of the player. `seq` grows with every command, so a
/// step or a jump is done once, not on every read of the file.
struct ReplayControl {
    std::uint64_t seq = 0;
    double speed = 1.0;          ///< session seconds a wall second; 0 = as fast as possible
    bool paused = false;
    int jump_to = -1;            ///< IST seconds of the day, or -1
    enum class Step : std::uint8_t { None, Event, Minute } step = Step::None;
};

/// The value of "key" in a flat JSON object, as text (quotes removed); nullopt when absent.
[[nodiscard]] inline std::optional<std::string> replay_json_field(const std::string& j, const std::string& key) {
    const std::string k = "\"" + key + "\"";
    auto p = j.find(k);
    if (p == std::string::npos) return std::nullopt;
    p = j.find(':', p + k.size());
    if (p == std::string::npos) return std::nullopt;
    ++p;
    while (p < j.size() && (j[p] == ' ' || j[p] == '\t')) ++p;
    if (p < j.size() && j[p] == '"') {
        const auto e = j.find('"', p + 1);
        if (e == std::string::npos) return std::nullopt;
        return j.substr(p + 1, e - p - 1);
    }
    auto e = p;
    while (e < j.size() && j[e] != ',' && j[e] != '}' && j[e] != '\n') ++e;
    std::string v = j.substr(p, e - p);
    while (!v.empty() && (v.back() == ' ' || v.back() == '\r')) v.pop_back();
    return v;
}

/// "HH:MM" or "HH:MM:SS" -> seconds of the day; -1 when it is not a time.
[[nodiscard]] inline int replay_parse_time(const std::string& t) {
    int h = 0, m = 0, s = 0;
    char c1 = 0, c2 = 0;
    std::istringstream in(t);
    if (!(in >> h >> c1 >> m) || c1 != ':') return -1;
    if (in >> c2 && c2 == ':') in >> s;
    if (h < 0 || h > 23 || m < 0 || m > 59 || s < 0 || s > 59) return -1;
    return h * 3600 + m * 60 + s;
}

/// The control file's commands; the defaults when it is missing or unreadable.
[[nodiscard]] inline ReplayControl parse_replay_control(const std::string& j) {
    ReplayControl c;
    if (auto v = replay_json_field(j, "seq")) c.seq = std::strtoull(v->c_str(), nullptr, 10);
    if (auto v = replay_json_field(j, "speed")) {
        const double s = std::strtod(v->c_str(), nullptr);
        if (s >= 0.0 && s <= 100'000.0) c.speed = s;
    }
    if (auto v = replay_json_field(j, "paused")) c.paused = *v == "true";
    if (auto v = replay_json_field(j, "jump")) c.jump_to = replay_parse_time(*v);
    if (auto v = replay_json_field(j, "step")) {
        if (*v == "event") c.step = ReplayControl::Step::Event;
        else if (*v == "minute") c.step = ReplayControl::Step::Minute;
    }
    return c;
}

[[nodiscard]] inline ReplayControl read_replay_control(const std::string& path) {
    std::ifstream in(path);
    if (!in) return {};
    std::stringstream ss;
    ss << in.rdbuf();
    return parse_replay_control(ss.str());
}

/// Decides, frame by frame, whether to publish now, wait, or hold. Pure:
/// the caller supplies the wall clock and does the sleeping.
class ReplayClock {
public:
    enum class Act : std::uint8_t { Publish, Wait, Hold, Rewind };

    /// A new control read. Steps and jumps act once per `seq`.
    void control(const ReplayControl& c, std::int64_t wall_ns) {
        const bool fresh = c.seq != seq_;
        seq_ = c.seq;
        if (c.speed != speed_ || c.paused != paused_) anchor_valid_ = false;
        speed_ = c.speed;
        paused_ = c.paused;
        if (!fresh) return;
        if (c.jump_to >= 0) {
            jump_to_ = c.jump_to;
            anchor_valid_ = false;
        }
        step_ = c.step;
        step_minute_ = -1;
        stepped_ = false;
        (void)wall_ns;
    }

    /// What to do with the next frame, at feed time `eng` and wall time `wall`.
    /// `wait_ns` is how long to sleep when the answer is Wait.
    Act decide(std::int64_t eng, std::int64_t wall, std::int64_t& wait_ns) {
        wait_ns = 0;
        const int sod = ist_second_of_day(eng);
        if (jump_to_ >= 0) {
            if (last_sod_ >= 0 && jump_to_ < last_sod_ && !rewound_) { rewound_ = true; return Act::Rewind; }
            if (sod < jump_to_) return publish(eng, sod);   // fast-forward: every frame, no waiting
            jump_to_ = -1;
            rewound_ = false;
            anchor_valid_ = false;
        }
        if (step_ == ReplayControl::Step::Event) {
            if (stepped_) return Act::Hold;
            stepped_ = true;
            return publish(eng, sod);
        }
        if (step_ == ReplayControl::Step::Minute) {
            if (step_minute_ < 0) step_minute_ = sod / 60;
            if (sod / 60 <= step_minute_) return publish(eng, sod);
            return Act::Hold;
        }
        if (paused_) return Act::Hold;
        if (speed_ <= 0.0) return publish(eng, sod);
        if (!anchor_valid_) { anchor_eng_ = eng; anchor_wall_ = wall; anchor_valid_ = true; }
        const auto due = anchor_wall_ + static_cast<std::int64_t>(static_cast<double>(eng - anchor_eng_) / speed_);
        if (due > wall) { wait_ns = due - wall; return Act::Wait; }
        return publish(eng, sod);
    }

    /// Called after the tape is reopened for a jump back.
    void rewound() { last_sod_ = -1; anchor_valid_ = false; }
    [[nodiscard]] int last_second() const noexcept { return last_sod_; }
    [[nodiscard]] bool paused() const noexcept { return paused_; }
    [[nodiscard]] double speed() const noexcept { return speed_; }
    /// A step finished: the player holds until the next command.
    [[nodiscard]] bool holding_after_step() const noexcept { return step_ != ReplayControl::Step::None; }

private:
    Act publish(std::int64_t, int sod) { last_sod_ = sod; return Act::Publish; }

    std::uint64_t seq_ = 0;
    double speed_ = 1.0;
    bool paused_ = false;
    int jump_to_ = -1;
    bool rewound_ = false;
    ReplayControl::Step step_ = ReplayControl::Step::None;
    int step_minute_ = -1;
    bool stepped_ = false;
    bool anchor_valid_ = false;
    std::int64_t anchor_eng_ = 0, anchor_wall_ = 0;
    int last_sod_ = -1;
};

}  // namespace altair::live
