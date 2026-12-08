#!/usr/bin/env bash
# Test of the repeat filter (SKV_REPEAT). Usage: prototype/bench/repeat_test.sh INDEX.sqlite
# The script copies the index, asks the hook for a PDF prompt, logs a load of the pdf skill,
# and asks again. The second answer must not hint pdf. With SKV_REPEAT=off, it must hint pdf.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
bin=$repo/crates/skv-rs/target/release/skv-rs
tmp=$(mktemp -d)
cp "${1:?INDEX.sqlite}" "$tmp/i.sqlite"
export SKV_DB=$tmp/i.sqlite SKV_SOCK=$tmp/none.sock SKV_MODE=parts SKV_THRESHOLD=0.6 SKV_GRAY=0.15
req='{"session_id":"t1","prompt":"fill in this PDF form and merge two PDF files"}'
has_pdf() { "$bin" hook-prompt | grep -q -- '- pdf:'; }
echo "$req" | has_pdf || {
  echo "FAIL: no pdf hint before the load"
  exit 1
}
echo '{"session_id":"t1","tool_name":"Skill","tool_input":{"skill":"anthropic-skills:pdf"}}' | "$bin" log-load
if echo "$req" | has_pdf; then
  echo "FAIL: pdf hinted after the load"
  exit 1
fi
echo "$req" | SKV_REPEAT=off has_pdf || {
  echo "FAIL: SKV_REPEAT=off did not hint pdf"
  exit 1
}
echo "PASS repeat filter"
