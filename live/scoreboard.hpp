// live/scoreboard.hpp -- read data/live/scoreboard.csv: each model's status.
//
// research/scoreboard/scoreboard.py writes the table every night under the
// pre-registered rules in research/scoreboard/RULES.md: FAILED, TESTING,
// PAPER-PASS or LIVE per model, with why. The desktop shows it as a status chip
// next to each model. A model the table does not name takes the row of the
// longest family prefix it starts with ("Direction 10:15 ARMA" -> "Direction"),
// else it has no status.

#pragma once

#include <cstddef>
#include <fstream>
#include <map>
#include <string>
#include <vector>

namespace altair::live {

struct ScoreRow {
    std::string model, status, why, trades, sessions, net_after_brokerage, t_session;
};

/// One CSV line split into fields; quotes respected, doubled quotes kept as one.
[[nodiscard]] inline std::vector<std::string> scoreboard_split(const std::string& line) {
    std::vector<std::string> out(1);
    bool q = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char c = line[i];
        if (q) {
            if (c == '"' && i + 1 < line.size() && line[i + 1] == '"') { out.back() += '"'; ++i; }
            else if (c == '"') q = false;
            else out.back() += c;
        } else if (c == '"') q = true;
        else if (c == ',') out.emplace_back();
        else if (c != '\r') out.back() += c;
    }
    return out;
}

/// The table by model name; empty if the file is missing or has no model/status columns.
[[nodiscard]] inline std::map<std::string, ScoreRow> load_scoreboard(const std::string& path) {
    std::map<std::string, ScoreRow> out;
    std::ifstream in(path);
    std::string line;
    if (!std::getline(in, line)) return out;
    const auto head = scoreboard_split(line);
    auto col = [&](const char* n) -> int {
        for (std::size_t i = 0; i < head.size(); ++i) if (head[i] == n) return static_cast<int>(i);
        return -1;
    };
    const int m = col("model"), s = col("status"), w = col("why"), tr = col("trades"), se = col("sessions"),
              nb = col("net_after_brokerage"), t = col("t_session");
    if (m < 0 || s < 0) return out;
    auto at = [](const std::vector<std::string>& f, int i) { return i >= 0 && static_cast<std::size_t>(i) < f.size() ? f[i] : std::string(); };
    while (std::getline(in, line)) {
        const auto f = scoreboard_split(line);
        ScoreRow r{at(f, m), at(f, s), at(f, w), at(f, tr), at(f, se), at(f, nb), at(f, t)};
        if (!r.model.empty()) out[r.model] = r;
    }
    return out;
}

/// The model's row, or its longest family prefix's; nullptr when none.
[[nodiscard]] inline const ScoreRow* scoreboard_find(const std::map<std::string, ScoreRow>& t, const std::string& model) {
    if (const auto it = t.find(model); it != t.end()) return &it->second;
    const ScoreRow* best = nullptr;
    for (const auto& [k, v] : t)
        if (model.rfind(k, 0) == 0 && (!best || k.size() > best->model.size())) best = &v;
    return best;
}

}  // namespace altair::live
