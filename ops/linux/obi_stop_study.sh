#!/usr/bin/env bash
# The OBI option-sell stop-loss study (docs/research/obi_stop_study_2026-12-07.md):
# every recorded FYERS tape replayed through the 7 pre-registered stops, at the
# lowest CPU and disk priority so the recorder and the feed are never starved.
# Never stops anything. Results: data/live/tune/obistop_* and
# research/obi_stop/RESULT_<under>.md (copied to altair-data/research/obi_stop/,
# /srv/altair-data or ../altair-data; the nightly push sends it).
#   ops/linux/obi_stop_study.sh [--unverified-costs]
set -euo pipefail
cd "$(dirname "$0")/../.."
BIN=build/app/altair_tune
[ -x "$BIN" ] || BIN=$(ls -d build*/app/altair_tune 2>/dev/null | head -1)
[ -x "$BIN" ] || { echo "altair_tune is not built: nice cmake --build build --target altair_tune"; exit 2; }
mkdir -p data/live/tune
nice -n 19 ionice -c3 "$BIN" --strategy obistop --dry-run "$@" | tee data/live/tune/obistop_run.log
for u in banknifty nifty; do
    python3 research/obi_stop/analyse.py data/live/tune --under "$u" --out "research/obi_stop/RESULT_${u}.md" || true
done
DATA=/srv/altair-data; [ -d "$DATA/.git" ] || DATA=../altair-data
if [ -d "$DATA/.git" ]; then
    mkdir -p "$DATA/research/obi_stop"
    cp data/live/tune/obistop_* research/obi_stop/RESULT_*.md "$DATA/research/obi_stop/" 2>/dev/null || true
fi
echo "done: research/obi_stop/RESULT_banknifty.md"
