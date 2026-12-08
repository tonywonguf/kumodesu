#!/bin/sh
# Re-index test: change one SKILL.md, build again, and make sure that only that skill is read again.
# Usage: reindex_test.sh SKV_RS_BINARY CORPUS_DIR EXAMPLES_DIR WORK_DIR
set -eu
bin=$1 corpus=$2 examples=$3 work=$4
rm -rf "$work" && mkdir -p "$work"
cp -r "$corpus" "$work/corpus"
db="$work/index.sqlite"
"$bin" build --db "$db" --corpus "$work/corpus" --examples "$examples" >"$work/build1.json"
sqlite3 "$db" "SELECT id, hash, indexed_at FROM skills ORDER BY id" >"$work/before.txt"
sqlite3 "$db" "SELECT skill, seq, hex(vec) FROM vectors WHERE skill != 'pptx' ORDER BY 1, 2" | sha256sum >"$work/vec-before.txt"
sleep 1
sed -i '2a when_to_use: zebrafish test of the re-index' "$work/corpus/pptx/SKILL.md"
"$bin" build --db "$db" --corpus "$work/corpus" --examples "$examples" >"$work/build2.json"
sqlite3 "$db" "SELECT id, hash, indexed_at FROM skills ORDER BY id" >"$work/after.txt"
sqlite3 "$db" "SELECT skill, seq, hex(vec) FROM vectors WHERE skill != 'pptx' ORDER BY 1, 2" | sha256sum >"$work/vec-after.txt"
echo "first build:  $(jq -c '{skills, added: (.added|length), embedded_texts, ms}' "$work/build1.json")"
echo "second build: $(jq -c '{skills, changed, unchanged, embedded_texts, ms}' "$work/build2.json")"
echo "skill rows that changed: $(diff "$work/before.txt" "$work/after.txt" | grep -c '^>' || true)"
diff "$work/before.txt" "$work/after.txt" | grep '^>' | cut -d'|' -f1
if cmp -s "$work/vec-before.txt" "$work/vec-after.txt"; then echo "vectors of all other skills: unchanged"; else echo "vectors of other skills: CHANGED"; fi
sqlite3 "$db" "SELECT 'fts row for pptx has the new text: ' || count(*) FROM fts WHERE fts MATCH 'zebrafish' AND id = 'pptx'"
"$bin" build --db "$db" --corpus "$work/corpus" --examples "$examples" | jq -c '{third_build_no_change: {changed, unchanged, embedded_texts, ms}}'
