#include <broker/fyers_historical.hpp>

#include <cstdio>

int main() {
    using namespace altair::fyers_history;
    int failures = 0;
    const auto check = [&failures](bool ok, const char* text) {
        std::printf("%s %s\n", ok ? "PASS" : "FAIL", text);
        if (!ok) ++failures;
    };
    const auto request = uri("NSE:SBIN-EQ", "1", "2026-09-01", "2026-09-02");
    check(request && request->find("/data/history?symbol=NSE:SBIN-EQ") == 0
              && request->find("resolution=1") != std::string::npos
              && request->find("date_format=1") != std::string::npos,
          "FYERS v3 one-minute history URI is explicit");
    check(request && request->find("oi_flag") == std::string::npos, "open interest is asked for only when wanted");
    const auto with_oi = uri("NSE:NIFTY26DECFUT", "1", "2026-09-01", "2026-09-02", true, true);
    check(with_oi && with_oi->find("&cont_flag=1") != std::string::npos && with_oi->ends_with("&oi_flag=1"),
          "oi_flag=1 asks for open interest, next to the stitched futures series");
    check(!uri("NSE:BAD&x=1", "1", "2026-09-01", "2026-09-02"),
          "query injection in symbol is refused");
    check(!uri("NSE:SBIN-EQ", "2", "2026-09-01", "2026-09-02"),
          "unsupported resolution is refused");
    const auto minute_chunks = chunk_requests("1", "2026-01-01", "2026-09-28");
    check(minute_chunks && minute_chunks->size() == 3
              && minute_chunks->front().from == "2026-01-01"
              && minute_chunks->front().to == "2026-04-10"
              && minute_chunks->back().to == "2026-09-28",
          "minute history is split into documented 100-day inclusive windows");
    const auto daily_chunks = chunk_requests("D", "2025-01-01", "2026-09-28");
    check(daily_chunks && daily_chunks->size() == 2,
          "daily history is split into documented 366-day windows");
    const auto candles = parse(
        R"({"s":"ok","candles":[[1788234300,250.00,251.05,249.95,250.50,1000],[1788234360,250.50,251.10,250.10,250.90,500]]})");
    check(candles && candles->size() == 2, "official epoch-array candle shape parses");
    check(parse(R"({"candles":[[1788234300,250,251,249,250.5,1000]],"code":200,"message":"","s":"ok"})").has_value(),
          "top-level FYERS fields parse regardless of JSON member order");
    if (candles) {
        check((*candles)[0].ts_ns == 1'788'234'300'000'000'000LL
                  && (*candles)[0].open == 250.0 && (*candles)[0].volume == 1000.0,
              "timestamp, OHLC and volume retain provider values");
    }
    const auto oi = parse(R"({"s":"ok","candles":[[1,10,11,9,10,5,120300],[2,10,11,9,10,0,null],[3,10,11,9,10,7]]})");
    check(oi && oi->size() == 3 && (*oi)[0].oi_known && (*oi)[0].oi == 120300.0 && !(*oi)[1].oi_known && !(*oi)[2].oi_known,
          "the seventh field is open interest; null or absent is unknown, not 0");
    check(!parse(R"({"s":"ok","candles":[[1,10,11,9,10,5,"x"]]})") && !parse(R"({"s":"ok","candles":[[1,10,11,9,10,5,1,2]]})"),
          "a seventh field that is no number, or an eighth, is refused");
    check(!parse(R"({"s":"error","message":"invalid"})"),
          "API error is not an empty trading day");
    check(!parse(R"({"s":"ok","candles":[[1,10,9,8,10,1]]})"),
          "invalid OHLC range is refused");
    check(!parse(R"({"s":"ok","candles":[[2,1,2,1,1,1],[1,1,2,1,1,1]]})"),
          "nonascending timestamps are refused");
    {
        std::size_t dropped = 0;
        const auto lenient = parse(R"({"s":"ok","candles":[[1,10,11,9,10,1],[2,10,9,8,10,1],[1,10,11,9,10,1],[3,10,12,9,11,5]]})", &dropped);
        check(lenient && lenient->size() == 2 && dropped == 2 && (*lenient)[1].ts_ns == 3'000'000'000LL,
              "with a counter, an impossible candle and a repeated stamp are left out and counted, the rest kept");
        std::size_t none = 0;
        check(!parse(R"({"s":"ok","candles":[[1,1,2,1,1]]})", &none), "a malformed body is refused even with a counter");
    }
    check(!parse(R"({"s":"ok","candles":[[1,1,2,1,1]]})"),
          "short candle is refused");
    return failures == 0 ? 0 : 1;
}
