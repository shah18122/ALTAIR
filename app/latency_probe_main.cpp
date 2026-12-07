// altair_latency_probe -- what latency this server can actually give ALTAIR.
//
//   altair_latency_probe [--n 20] [--hosts api-t1.fyers.in,socket.fyers.in]
//                        [--core N] [--wakeups 5000] [--no-network] [--out data/verified/latency]
//                        [--spin-ms 10000] [--spin-cores 1-3,5-7] [--force]
//
// Three measurements, and the host's tuning as it is in effect now:
//   1. NETWORK: TCP connect time to each FYERS host on 443, --n times (one
//      SYN/SYN-ACK round trip; nothing is sent, no login, no TLS). This is the
//      floor under every tick and every order: the number kernel bypass
//      would have to beat to matter.
//   2. TIMER WAKE-UP: a 100 us clock_nanosleep, --wakeups times, on --core
//      (default: the "feed" core in config/latency.toml), with the plan's
//      priority (skipped in market hours unless --force). The overshoot is the scheduling jitter a blocked thread pays
//      when its data arrives: what isolcpus/nohz_full/SCHED_FIFO shrink.
//   4. SPIN JITTER (what a busy-polling thread loses): one thread per core,
//      pinned, reads the clock in a tight loop for --spin-ms; every gap over
//      1 us is time the core was taken away (interrupt, tick, kernel thread,
//      hypervisor). Per core: gaps a second over 1/10/100 us, the worst gap and
//      the share of time lost. Default cores: the isolated ones (else 1..n-1).
//      All cores at once, the way the pinned threads run. Skipped in market
//      hours (09:00-15:35 IST weekdays: it would take the trading cores) unless --force.
//   3. MEMORY: whether mlockall succeeds under this session's limits, and
//      whether a 2 MiB hugepage can be mapped.
// Tick-to-decision inside the engine is measured by altair_live_engine itself
// (its "frames that ran the models" histogram, printed at the end of a run).
//
// Writes the report to <out>/probe-<IST day>.txt and .json. Read-only for the
// host: it changes no setting (ops/tune_host.sh does that).

#include <app/activity_log.hpp>
#include <core/affinity.hpp>
#include <core/host_tuning.hpp>
#include <live/latency.hpp>

#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#include <fcntl.h>
#include <sched.h>
#include <netdb.h>
#include <poll.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

namespace {

using altair::live::LatencyHistogram;

std::int64_t mono_ns() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return static_cast<std::int64_t>(t.tv_sec) * 1'000'000'000LL + t.tv_nsec;
}

/// One TCP connect to `ai`, in ns; -1 on failure or a 2 s timeout.
std::int64_t connect_ns(const addrinfo* ai) {
    const int fd = ::socket(ai->ai_family, ai->ai_socktype | SOCK_NONBLOCK | SOCK_CLOEXEC, ai->ai_protocol);
    if (fd < 0) return -1;
    const std::int64_t t0 = mono_ns();
    std::int64_t out = -1;
    int rc = ::connect(fd, ai->ai_addr, ai->ai_addrlen);
    if (rc == 0) {
        out = mono_ns() - t0;
    } else if (errno == EINPROGRESS) {
        pollfd p{fd, POLLOUT, 0};
        if (::poll(&p, 1, 2000) == 1) {
            int err = 0;
            socklen_t len = sizeof err;
            if (::getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &len) == 0 && err == 0) out = mono_ns() - t0;
        }
    }
    ::close(fd);
    return out;
}

struct HostResult {
    std::string host, address, error;
    LatencyHistogram rtt;
    int failed = 0;
};

HostResult probe_host(const std::string& host, int n) {
    HostResult r;
    r.host = host;
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    addrinfo* res = nullptr;
    const std::int64_t d0 = mono_ns();
    if (const int g = ::getaddrinfo(host.c_str(), "443", &hints, &res); g != 0 || res == nullptr) {
        r.error = std::string("DNS: ") + gai_strerror(g);
        return r;
    }
    const std::int64_t dns = mono_ns() - d0;
    char buf[NI_MAXHOST] = {0};
    ::getnameinfo(res->ai_addr, res->ai_addrlen, buf, sizeof buf, nullptr, 0, NI_NUMERICHOST);
    r.address = buf;
    r.error = "dns " + std::to_string(dns / 1000) + " us";
    for (int i = 0; i < n; ++i) {
        const std::int64_t ns = connect_ns(res);
        if (ns < 0) ++r.failed; else r.rtt.record(ns);
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    ::freeaddrinfo(res);
    return r;
}

LatencyHistogram wakeups(int n) {
    LatencyHistogram h;
    for (int i = 0; i < n; ++i) {
        timespec t{};
        clock_gettime(CLOCK_MONOTONIC, &t);
        const std::int64_t want = static_cast<std::int64_t>(t.tv_sec) * 1'000'000'000LL + t.tv_nsec + 100'000;
        timespec at{static_cast<time_t>(want / 1'000'000'000LL), static_cast<long>(want % 1'000'000'000LL)};
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &at, nullptr) == EINTR) {}
        h.record(mono_ns() - want);
    }
    return h;
}

struct SpinResult {
    int core = -1;
    bool pinned = false;
    std::int64_t span_ns = 0, lost_ns = 0;
    std::uint64_t over1 = 0, over10 = 0, over100 = 0;
    LatencyHistogram gaps;   // only the gaps over 1 us
};

/// Spin on `core` for `ms`, timing every gap between two clock reads.
SpinResult spin_core(int core, int ms) {
    SpinResult r;
    r.core = core;
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(static_cast<std::size_t>(core), &set);
    r.pinned = ::sched_setaffinity(0, sizeof set, &set) == 0;
    const std::int64_t t0 = mono_ns(), end = t0 + static_cast<std::int64_t>(ms) * 1'000'000;
    std::int64_t prev = t0;
    for (;;) {
        const std::int64_t now = mono_ns();
        const std::int64_t gap = now - prev;
        prev = now;
        if (gap > 1'000) {
            r.gaps.record(gap);
            r.lost_ns += gap;
            ++r.over1;
            if (gap > 10'000) ++r.over10;
            if (gap > 100'000) ++r.over100;
        }
        if (now >= end) break;
    }
    r.span_ns = prev - t0;
    return r;
}

std::vector<int> cpu_list(const std::string& s) {
    std::vector<int> out;
    std::size_t i = 0;
    while (i < s.size()) {
        std::size_t j = s.find(',', i);
        if (j == std::string::npos) j = s.size();
        const std::string part = s.substr(i, j - i);
        const auto dash = part.find('-');
        if (!part.empty()) {
            const int lo = std::atoi(part.c_str());
            const int hi = dash == std::string::npos ? lo : std::atoi(part.c_str() + dash + 1);
            for (int c = lo; c <= hi; ++c) out.push_back(c);
        }
        i = j + 1;
    }
    return out;
}

std::string read_line(const char* path) {
    std::ifstream f(path);
    std::string s;
    std::getline(f, s);
    while (!s.empty() && (s.back() == '\n' || s.back() == ' ')) s.pop_back();
    return s;
}

std::string hugepage_try() {
    void* p = ::mmap(nullptr, 2u << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_HUGETLB, -1, 0);
    if (p == MAP_FAILED) return std::string("no (") + std::strerror(errno) + ")";
    static_cast<volatile char*>(p)[0] = 1;
    ::munmap(p, 2u << 20);
    return "yes";
}

std::string json_escape(const std::string& s) {
    std::string o;
    for (const char c : s) {
        if (c == '"' || c == '\\') o += '\\';
        if (static_cast<unsigned char>(c) >= 0x20) o += c;
    }
    return o;
}

} // namespace

int main(int argc, char** argv) {
    namespace fs = std::filesystem;
    int n = 20, nwake = 5000, core = -2, spin_ms = 10000;
    bool network = true, force = false;
    std::string spin_cores;
    std::vector<std::string> hosts = {"api-t1.fyers.in", "socket.fyers.in"};
    fs::path out = fs::path(ALTAIR_SOURCE_DIR) / "data" / "verified" / "latency";
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const bool has = i + 1 < argc;
        if (a == "--n" && has) n = std::max(1, std::atoi(argv[++i]));
        else if (a == "--wakeups" && has) nwake = std::max(1, std::atoi(argv[++i]));
        else if (a == "--core" && has) core = std::atoi(argv[++i]);
        else if (a == "--out" && has) out = argv[++i];
        else if (a == "--no-network") network = false;
        else if (a == "--spin-ms" && has) spin_ms = std::max(0, std::atoi(argv[++i]));
        else if (a == "--spin-cores" && has) spin_cores = argv[++i];
        else if (a == "--force") force = true;
        else if (a == "--hosts" && has) {
            hosts.clear();
            std::string s = argv[++i], cur;
            for (const char c : s) { if (c == ',') { if (!cur.empty()) hosts.push_back(cur); cur.clear(); } else cur += c; }
            if (!cur.empty()) hosts.push_back(cur);
        } else {
            std::printf("usage: altair_latency_probe [--n 20] [--hosts a,b] [--core N] [--wakeups 5000] [--no-network] [--out DIR] [--spin-ms 10000] [--spin-cores LIST] [--force]\n");
            return a == "-h" || a == "--help" ? 0 : 2;
        }
    }

    std::string text, json = "{";
    const auto line = [&](const std::string& s) { std::printf("%s\n", s.c_str()); text += s + "\n"; };
    const auto ms_now = std::chrono::duration_cast<std::chrono::milliseconds>(
                            std::chrono::system_clock::now().time_since_epoch()).count();
    const std::string day = altair::activity::ist_day(ms_now);
    line("ALTAIR latency probe, " + altair::activity::ist_stamp(ms_now));

    line("\nhost tuning (in effect now):");
    const auto tuning = altair::host::read_host_tuning();
    json += "\"tuning\": [";
    bool first = true;
    for (const auto& it : tuning.items()) {
        line(std::string("  ") + (it.good ? "ok    " : "todo  ") + it.name + ": " + it.value + (it.good ? "" : "  -> " + it.advice));
        json += std::string(first ? "" : ", ") + "{\"name\": \"" + json_escape(it.name) + "\", \"value\": \""
              + json_escape(it.value) + "\", \"good\": " + (it.good ? "true" : "false") + "}";
        first = false;
    }
    json += "]";

    std::string note;
    altair::latency::Plan plan = altair::latency::load_plan(std::string(ALTAIR_SOURCE_DIR) + "/config/latency.toml", note);
    line("\nmemory:");
    line("  " + altair::latency::lock_memory(plan));
    const std::string huge = hugepage_try();
    line("  a 2 MiB hugepage maps: " + huge);
    json += ", \"mlock\": \"" + json_escape(altair::latency::lock_memory(plan)) + "\", \"hugepage\": \"" + json_escape(huge) + "\"";

    if (network) {
        line("\nnetwork: TCP connect to FYERS on 443 (one round trip; nothing sent)");
        json += ", \"network\": [";
        first = true;
        for (const auto& h : hosts) {
            const HostResult r = probe_host(h, n);
            if (r.address.empty()) {
                line("  " + h + ": " + r.error);
            } else {
                line("  " + h + " (" + r.address + ", " + r.error + "): " + r.rtt.text(1e3, "us")
                     + (r.failed ? ", " + std::to_string(r.failed) + " failed" : ""));
            }
            json += std::string(first ? "" : ", ") + "{\"host\": \"" + json_escape(h) + "\", \"address\": \"" + json_escape(r.address)
                  + "\", \"failed\": " + std::to_string(r.failed) + ", \"rtt_us\": " + r.rtt.json(1e3) + "}";
            first = false;
        }
        json += "]";
    }

    // Market hours (09:00-15:35 IST weekdays): the trading cores are in use.
    const std::int64_t ist_min = ((ms_now / 60'000) + 330) % 1440;
    const int ist_dow = static_cast<int>(((ms_now / 60'000 + 330) / 1440 + 4) % 7);   // 0 = Sunday
    const bool market = ist_dow >= 1 && ist_dow <= 5 && ist_min >= 9 * 60 && ist_min < 15 * 60 + 35;
    // The wake-up test runs where the feed thread would: its core and priority.
    if (core == -2) {
        const auto it = plan.roles.find("feed");
        core = it != plan.roles.end() ? it->second.core : -1;
    }
    if (core >= 0) plan.roles["feed"].core = core;
    std::string where;
    LatencyHistogram wake;
    if (market && !force) {
        // The feed's core belongs to the live feed thread (same SCHED_FIFO priority) in the session:
        // the probe would wait behind it and could delay it. Skipped unless --force.
        line("\ntimer wake-up: skipped (market hours; the feed's core is live). --force to run it anyway.");
    } else {
        std::thread th([&] { where = altair::latency::apply_thread(plan, "feed"); wake = wakeups(nwake); });
        th.join();
        line("\ntimer wake-up overshoot, 100 us sleeps (" + where + "): " + wake.text(1e3, "us"));
        json += ", \"wakeup_where\": \"" + json_escape(where) + "\", \"wakeup_us\": " + wake.json(1e3);
    }

    // Spin jitter: what a busy-polling pinned thread loses, every chosen core at once.
    if (spin_ms > 0 && market && !force) {
        line("\nspin jitter: skipped (market hours; it would take the trading cores). --force to run it anyway.");
    } else if (spin_ms > 0) {
        if (spin_cores.empty()) spin_cores = read_line("/sys/devices/system/cpu/isolated");
        const int ncpu = static_cast<int>(std::thread::hardware_concurrency());
        if (spin_cores.empty() && ncpu > 1) spin_cores = "1-" + std::to_string(ncpu - 1);
        std::vector<int> cores = cpu_list(spin_cores);
        std::vector<SpinResult> res(cores.size());
        std::vector<std::thread> ths;
        for (std::size_t k = 0; k < cores.size(); ++k) ths.emplace_back([&, k] { res[k] = spin_core(cores[k], spin_ms); });
        for (auto& t : ths) t.join();
        const std::string smt = read_line("/sys/devices/system/cpu/smt/control");
        line("\nspin jitter, " + std::to_string(spin_ms / 1000) + " s on cores " + spin_cores + " at once (SMT " + (smt.empty() ? "?" : smt)
             + "); gaps a second over 1 / 10 / 100 us, worst gap, time lost:");
        json += ", \"spin\": {\"ms\": " + std::to_string(spin_ms) + ", \"smt\": \"" + json_escape(smt) + "\", \"cores\": [";
        std::int64_t worst = 0;
        for (std::size_t k = 0; k < res.size(); ++k) {
            const SpinResult& r = res[k];
            const double secs = std::max<double>(1e-9, static_cast<double>(r.span_ns) / 1e9);
            const double o1 = static_cast<double>(r.over1) / secs, o10 = static_cast<double>(r.over10) / secs,
                         o100 = static_cast<double>(r.over100) / secs;
            char buf[256];
            std::snprintf(buf, sizeof buf, "  core %2d%s: %8.1f /s  %7.2f /s  %6.2f /s   worst %8.1f us   lost %.4f %%",
                          r.core, r.pinned ? "" : " (NOT pinned)", o1, o10, o100,
                          static_cast<double>(r.gaps.max()) / 1e3, 100.0 * static_cast<double>(r.lost_ns) / static_cast<double>(std::max<std::int64_t>(1, r.span_ns)));
            line(buf);
            worst = std::max<std::int64_t>(worst, static_cast<std::int64_t>(r.gaps.max()));
            std::snprintf(buf, sizeof buf, "{\"core\": %d, \"pinned\": %s, \"over1_per_s\": %.3f, \"over10_per_s\": %.3f, "
                          "\"over100_per_s\": %.3f, \"worst_us\": %.3f, \"lost_pct\": %.6f, \"gaps_us\": ",
                          r.core, r.pinned ? "true" : "false", o1, o10, o100,
                          static_cast<double>(r.gaps.max()) / 1e3, 100.0 * static_cast<double>(r.lost_ns) / static_cast<double>(std::max<std::int64_t>(1, r.span_ns)));
            json += std::string(k ? ", " : "") + buf + r.gaps.json(1e3) + "}";
        }
        json += "], \"worst_us\": " + std::to_string(static_cast<double>(worst) / 1e3) + "}";
        line("  worst gap on any core: " + std::to_string(static_cast<double>(worst) / 1e3).substr(0, 8) + " us (zero is not reachable on a VM; the hypervisor and the timer tick take a little)");
    }
    json += "}";

    line("\nWhat the numbers mean: the network round trip is the floor under every tick and order;"
         "\nkernel bypass could only cut the host's share, which is the wake-up overshoot plus the"
         "\nkernel's socket path (tens of us). Tick-to-decision: altair_live_engine's own histogram.");

    std::error_code ec;
    fs::create_directories(out, ec);
    std::ofstream(out / ("probe-" + day + ".txt"), std::ios::binary | std::ios::trunc) << text;
    std::ofstream(out / ("probe-" + day + ".json"), std::ios::binary | std::ios::trunc) << json << "\n";
    std::printf("\nwritten: %s\n", (out / ("probe-" + day + ".txt")).string().c_str());
    return 0;
}
