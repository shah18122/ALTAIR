#!/usr/bin/env bash
# The OBI option-sell fine-tunes: every recorded FYERS tape replayed through the pre-registered
# settings per underlying, at the lowest CPU and disk priority so the recorder and the feed are
# never starved. Never stops anything.
#   ops/linux/obi_tune.sh [--unverified-costs]          # 2026-12-07 tune, 28 settings (docs/research/obi_tune_2026-12-07.md)
#   ops/linux/obi_tune.sh --wide [--unverified-costs]   # 2026-12-17 wide tune, 576 settings (docs/research/obi_tune_wide_2026-12-17.md)
#   ops/linux/obi_tune.sh --hold [...]                  # hold study: 24 settings a type (1-30 min holds x cost multiple x target)
#     The wide and hold tunes run its 8 grids (2 indices x 4 types) as separate processes, JOBS at a time
#     (default 4), each nice 19 / idle I/O; each writes only its own data/live/tune/<grid>* files.
# Results: data/live/tune/<prefix>_* and research/obi_stop/TUNE[_WIDE]_<under>.md (copied to
# altair-data/research/obi_stop/, /srv/altair-data or ../altair-data; the nightly push sends it).
set -euo pipefail
cd "$(dirname "$0")/../.."
PREFIX=obitune; SUFFIX=""
if [ "${1:-}" = "--wide" ]; then PREFIX=obiwide; SUFFIX="_WIDE"; shift; fi
if [ "${1:-}" = "--hold" ]; then PREFIX=obihold; SUFFIX="_HOLD"; shift; fi
BIN=build/app/altair_tune
[ -x "$BIN" ] || BIN=$(ls -d build*/app/altair_tune 2>/dev/null | head -1)
[ -x "$BIN" ] || { echo "altair_tune is not built: nice cmake --build build --target altair_tune"; exit 2; }
mkdir -p data/live/tune
if [ "$PREFIX" = obiwide ] || [ "$PREFIX" = obihold ]; then
    export BIN
    printf '%s\n' ${PREFIX}_{nifty,banknifty}_{A,B,C,D} | xargs -P "${JOBS:-4}" -I{} sh -c \
        'nice -n 19 ionice -c3 "$BIN" --strategy {} --dry-run "$@" > data/live/tune/{}_run.log 2>&1' _ "$@" || true
    cat data/live/tune/${PREFIX}_*_?_run.log > data/live/tune/${PREFIX}_run.log
else
    nice -n 19 ionice -c3 "$BIN" --strategy "$PREFIX" --dry-run "$@" | tee "data/live/tune/${PREFIX}_run.log"
fi
for u in banknifty nifty; do
    python3 research/obi_stop/tune_analyse.py data/live/tune --under "$u" --prefix "$PREFIX" \
        --out "research/obi_stop/TUNE${SUFFIX}_${u}.md" || true
done
DATA=/srv/altair-data; [ -d "$DATA/.git" ] || DATA=../altair-data
if [ -d "$DATA/.git" ]; then
    mkdir -p "$DATA/research/obi_stop"
    cp data/live/tune/${PREFIX}_* research/obi_stop/TUNE${SUFFIX}_*.md "$DATA/research/obi_stop/" 2>/dev/null || true
fi
echo "done: research/obi_stop/TUNE${SUFFIX}_nifty.md"
