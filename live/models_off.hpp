#pragma once
// config/models_off.txt: the paper models the engine leaves out of a session.
//
// One model name per line, exactly as the scoreboard and the Live Models page
// show it ("Diffusion option-sell NIFTY"). '#' starts a comment; blank lines
// are skipped. Delete a line (or put '#' in front) to switch the model back
// on: the engine reads the file when it starts, so no rebuild is needed.
// A missing file means every model runs.

#include <fstream>
#include <set>
#include <string>

namespace altair::live {

[[nodiscard]] inline std::set<std::string> read_models_off(const std::string& path) {
    std::set<std::string> off;
    std::ifstream f(path);
    std::string line;
    while (std::getline(f, line)) {
        if (const auto hash = line.find('#'); hash != std::string::npos) line.erase(hash);
        const auto a = line.find_first_not_of(" \t\r");
        if (a == std::string::npos) continue;
        const auto b = line.find_last_not_of(" \t\r");
        off.insert(line.substr(a, b - a + 1));
    }
    return off;
}

}  // namespace altair::live
