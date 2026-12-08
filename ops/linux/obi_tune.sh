#!/usr/bin/env bash
# The OBI option-sell fine-tune (docs/research/obi_tune_2026-12-07.md):
# every recorded FYERS tape replayed through the 28 pre-registered settings per underlying, at the
# lowest CPU and disk priority so the recorder and the feed are never starved.
# Never stops anything. Results: data/live/tune/obitune_* and
# research/obi_stop/TUNE_<under>.md (copied to altair-data/research/obi_stop/,
# /srv/altair-data or ../altair-data; the nightly push sends it).
#   ops/linux/obi_tune.sh [--unverified-costs]
set -euo pipefail
cd "$(dirname "$0")/../.."
BIN=build/app/altair_tune
[ -x "$BIN" ] || BIN=$(ls -d build*/app/altair_tune 2>/dev/null | head -1)
[ -x "$BIN" ] || { echo "altair_tune is not built: nice cmake --build build --target altair_tune"; exit 2; }
mkdir -p data/live/tune
nice -n 19 ionice -c3 "$BIN" --strategy obitune --dry-run "$@" | tee data/live/tune/obitune_run.log
for u in banknifty nifty; do
    python3 research/obi_stop/tune_analyse.py data/live/tune --under "$u" --out "research/obi_stop/TUNE_${u}.md" || true
done
DATA=/srv/altair-data; [ -d "$DATA/.git" ] || DATA=../altair-data
if [ -d "$DATA/.git" ]; then
    mkdir -p "$DATA/research/obi_stop"
    cp data/live/tune/obitune_* research/obi_stop/TUNE_*.md "$DATA/research/obi_stop/" 2>/dev/null || true
fi
echo "done: research/obi_stop/TUNE_nifty.md"
