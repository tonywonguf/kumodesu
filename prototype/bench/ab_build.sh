#!/usr/bin/env bash
# Build one SQLite index for each A/B arm of the merge test (epic c835e316).
# Usage: prototype/bench/ab_build.sh OUT_DIR
# Each arm sets the build knobs SKV_BODY_W and SKV_BODY_CHUNKS. The arm "base" uses no knobs.
set -euo pipefail
out=${1:?OUT_DIR}
repo=$(cd "$(dirname "$0")/../.." && pwd)
data=${SKV_DATA:-$HOME/.local/share/skill-research}
bin=$repo/crates/skv-rs/target/release/skv-rs
mkdir -p "$out"
build() {
  local arm=$1 w=$2 c=$3
  [[ -f $out/$arm.sqlite ]] && return 0
  SKV_BODY_W=$w SKV_BODY_CHUNKS=$c SKV_THREADS=2 nice -n 19 "$bin" build \
    --db "$out/$arm.sqlite" --corpus "$data/work/corpus" \
    --examples "$repo/prototype/data/examples" --order "$data/sqlite/order.txt" \
    --domains "$repo/prototype/data/domains.json" \
    --cal "$data/work/index/calibration-minilm.json" >"$out/$arm.build.json"
  echo "$arm built"
}
build base 0 0
build body03 0.3 0
build body10 1.0 0
build chunk4 0 4
build body03chunk4 0.3 4
