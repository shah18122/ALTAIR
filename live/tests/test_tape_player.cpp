// live/tape_player.hpp: a tape's frames come back in order (trades, books,
// quotes), control records are skipped, and the replay clock honours speed,
// pause, step one event, step one minute and jumps forward and back.
//
// No check description here may contain the substring "F" "AIL" joined.

#include <live/tape_player.hpp>

#include <cstdio>
#include <filesystem>
#include <vector>

namespace {
int bad = 0;
void check(bool ok, const char* what) {
    std::printf("%s %s\n", ok ? "ok  " : "BAD ", what);
    if (!ok) ++bad;
}

using namespace altair;
using namespace altair::live;

// 2026-11-12 09:15:00 IST in ns since the epoch.
constexpr std::int64_t kOpen = (20'404LL * 86'400 + 9 * 3600 + 15 * 60 - 19'800) * 1'000'000'000LL;

std::vector<std::uint8_t> frame(std::uint32_t topic, std::int64_t eng, std::uint32_t token, std::int64_t last) {
    std::vector<std::uint8_t> out(kFrameHeaderBytes + 512);
    std::size_t body = 0;
    if (topic == kTopicQuote) {
        QuotePayload q;
        q.token = token;
        q.bid = last - 5;
        q.ask = last + 5;
        body = *encode_quote(q, out.data() + kFrameHeaderBytes, out.size() - kFrameHeaderBytes);
    } else {
        PricePayload p;
        p.token = token;
        p.last_paise = last;
        p.exchange_ts_ns = eng;
        body = *encode_price(p, nullptr, nullptr, out.data() + kFrameHeaderBytes, out.size() - kFrameHeaderBytes);
    }
    FrameHeader h;
    h.kind = FrameKind::Delta;
    h.channel = Channel::State;
    h.topic = topic;
    h.seq = 1;
    h.payload_len = static_cast<std::uint32_t>(body);
    h.engine_time_ns = eng;
    (void)encode_header(h, out.data(), kFrameHeaderBytes);
    out.resize(kFrameHeaderBytes + body);
    return out;
}
}  // namespace

int main() {
    const auto path = (std::filesystem::temp_directory_path() / "altair_tape_player_test.tape").string();
    {
        TapeWriter w(path);
        w.write(TapeKind::Connected, 0);
        // three minutes, one trade a second; a quote every 30 s. Two frames per record, split across records.
        std::vector<std::uint8_t> pending;
        for (int s = 0; s < 180; ++s) {
            auto f = frame(kTopicTrades, kOpen + s * 1'000'000'000LL, 101, 100'00 + s);
            pending.insert(pending.end(), f.begin(), f.end());
            if (s % 30 == 0) {
                auto q = frame(kTopicQuote, kOpen + s * 1'000'000'000LL, 101, 100'00 + s);
                pending.insert(pending.end(), q.begin(), q.end());
            }
            if (s % 2 == 1) {   // cut the bytes mid-frame on purpose
                const std::size_t cut = pending.size() - 7;
                w.write(TapeKind::Data, 0, pending.data(), cut);
                pending.erase(pending.begin(), pending.begin() + static_cast<std::ptrdiff_t>(cut));
            }
        }
        w.write(TapeKind::Stale, 0, std::string("1"));
        w.write(TapeKind::Data, 0, pending.data(), pending.size());
    }

    {
        TapeFrames t(path);
        check(t.ok(), "tape opens");
        TapeFrame f;
        int trades = 0, quotes = 0;
        std::int64_t last = 0;
        bool ordered = true;
        while (t.next(f)) {
            if (f.engine_ns < last) ordered = false;
            last = f.engine_ns;
            if (f.topic == kTopicTrades) ++trades;
            if (f.topic == kTopicQuote) ++quotes;
        }
        check(trades == 180 && quotes == 6, "every trade and quote comes back across split records");
        check(ordered && t.bad() == 0, "in feed-time order, nothing undecodable");
    }

    check(ist_second_of_day(kOpen) == 9 * 3600 + 15 * 60, "IST second of the day");
    const auto c = parse_replay_control(R"({"seq": 4, "speed": 10, "paused": false, "jump": "11:05", "step": "minute"})");
    check(c.seq == 4 && c.speed == 10.0 && !c.paused && c.jump_to == 11 * 3600 + 5 * 60 && c.step == ReplayControl::Step::Minute,
          "control file read");
    check(parse_replay_control("").speed == 1.0, "no control file: 1x, playing");

    {   // 10x: a frame 10 s later is due 1 s later on the wall
        ReplayClock k;
        ReplayControl rc;
        rc.speed = 10.0;
        k.control(rc, 0);
        std::int64_t w = 0;
        check(k.decide(kOpen, 0, w) == ReplayClock::Act::Publish, "first frame at once");
        check(k.decide(kOpen + 10'000'000'000LL, 0, w) == ReplayClock::Act::Wait && w == 1'000'000'000LL, "10x: 10 s of tape is 1 s of wall");
        check(k.decide(kOpen + 10'000'000'000LL, 1'000'000'000LL, w) == ReplayClock::Act::Publish, "then published");
        rc.speed = 0.0;
        k.control(rc, 0);
        check(k.decide(kOpen + 3'600'000'000'000LL, 1'000'000'000LL, w) == ReplayClock::Act::Publish, "max speed never waits");
    }
    {   // pause, step one event, step one minute
        ReplayClock k;
        ReplayControl rc;
        rc.paused = true;
        rc.seq = 1;
        k.control(rc, 0);
        std::int64_t w = 0;
        check(k.decide(kOpen, 0, w) == ReplayClock::Act::Hold, "paused holds");
        rc.seq = 2;
        rc.step = ReplayControl::Step::Event;
        k.control(rc, 0);
        check(k.decide(kOpen, 0, w) == ReplayClock::Act::Publish, "step: one event");
        check(k.decide(kOpen + 1, 0, w) == ReplayClock::Act::Hold, "then holds");
        k.control(rc, 0);   // the same seq read again: no second step
        check(k.decide(kOpen + 1, 0, w) == ReplayClock::Act::Hold, "a re-read command does not step again");
        rc.seq = 3;
        rc.step = ReplayControl::Step::Minute;
        k.control(rc, 0);
        int n = 0;
        for (int s = 1; s < 120; ++s)
            if (k.decide(kOpen + s * 1'000'000'000LL, 0, w) == ReplayClock::Act::Publish) ++n; else break;
        check(n == 59, "step a minute: to the end of 09:15");
    }
    {   // jump forward fast-forwards, jump back asks for a rewind
        ReplayClock k;
        ReplayControl rc;
        rc.seq = 1;
        rc.jump_to = 9 * 3600 + 16 * 60;
        k.control(rc, 0);
        std::int64_t w = 0;
        bool all = true;
        for (int s = 0; s < 60; ++s) all = all && k.decide(kOpen + s * 1'000'000'000LL, 0, w) == ReplayClock::Act::Publish;
        check(all, "jump forward: every frame before it, no waiting");
        check(k.decide(kOpen + 60'000'000'000LL, 0, w) == ReplayClock::Act::Publish, "playing at 1x from the jump");
        check(k.decide(kOpen + 70'000'000'000LL, 0, w) == ReplayClock::Act::Wait, "then paced again");
        rc.seq = 2;
        rc.jump_to = 9 * 3600 + 15 * 60 + 30;
        k.control(rc, 0);
        check(k.decide(kOpen + 70'000'000'000LL, 0, w) == ReplayClock::Act::Rewind, "jump back: read the tape again");
        k.rewound();
        check(k.decide(kOpen, 0, w) == ReplayClock::Act::Publish, "after the rewind, fast-forward from the start");
    }
    std::filesystem::remove(path);
    return bad == 0 ? 0 : 1;
}
