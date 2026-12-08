#!/usr/bin/env bash
# Test of the description optimizer (skv-rs optimize) with a fake model command.
#
#   scripts/test-optimize.sh WORK_DIR [--bin FILE]
#
# The test makes five small skills in WORK_DIR, builds an index, and does optimizer runs.
# A script takes the place of the model, so the test needs no network connection. It needs the
# embedding model files (KUMODESU_MODEL_SRC, default ~/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx).
# Result: one PASS or FAIL line for each condition. Exit code 1 if a condition fails.
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
WORK=${1:?give a work folder}
shift
BIN="$REPO/crates/skv-rs/target/release/skv-rs"
while [ $# -gt 0 ]; do
  case $1 in
    --bin)
      BIN=$2
      shift 2
      ;;
    *)
      echo "test: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done
[ ! -e "$WORK/corpus" ] || {
  echo "test: $WORK/corpus exists. Give a new work folder." >&2
  exit 2
}
[ -x "$BIN" ] || {
  echo "test: $BIN does not exist. Build it: cargo build --release in crates/skv-rs" >&2
  exit 2
}
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)
C="$WORK/corpus"
FIX="$WORK/fixtures"
STATE="$WORK/state"
DB="$WORK/skills.sqlite"
OVERLAY="$WORK/overlay.json"
EX="$WORK/examples"
mkdir -p "$C" "$FIX" "$EX" "$WORK/calls"

FAILS=0
pass() { printf 'PASS  %s\n' "$1"; }
fail() {
  printf 'FAIL  %s  %s\n' "$1" "${2:-}"
  FAILS=$((FAILS + 1))
}
# The conditions are functions, so that $? after them is the exit code of a command.
eq() { [ "$1" = "$2" ]; }
ne() { [ "$1" != "$2" ]; }
num_eq() { [ "$1" -eq "$2" ]; }
has() { [ -s "$1" ]; }    # the file exists and is not empty
gone() { [ ! -e "$1" ]; } # the file does not exist
verdict() {               # verdict EXIT_CODE NAME [DETAIL_FOR_FAIL]
  if [ "$1" -eq 0 ]; then pass "$2"; else fail "$2" "${3:-}"; fi
}

export SKV_MODEL_DIR=${KUMODESU_MODEL_SRC:-$HOME/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx}
# The thresholds are lower than the defaults of the hook (0.6 and 0.15). An index with five skills
# and almost no example prompts gives low confidence values.
export SKV_MODE=parts SKV_THRESHOLD=0.3 SKV_GRAY=0.1 SKV_CAL=weights SKV_THREADS=2
unset SKV_REGISTERED SKV_THRESHOLD_NOEX SKV_LOG SKV_SOCK

# 1. Five skills. The body of each skill has a line "fixture-id: NAME" for the fake model.
skill() { # skill NAME DESCRIPTION BODY
  mkdir -p "$C/$1"
  printf -- '---\nname: %s\ndescription: %s\n---\n\nfixture-id: %s\n\n%s\n' "$1" "$2" "$1" "$3" >"$C/$1/SKILL.md"
}
skill alpha "Helper for various data things. ZZDESCMARK" \
  "# Table file conversion
Convert CSV files to Parquet files with DuckDB. Read the CSV file, set the column types, and write a Parquet file with zstd compression."
skill beta "Resize, crop and compress images with ImageMagick. Use when the user asks to resize a photo, make thumbnails, or compress a PNG or JPEG file." \
  "# Image work
Use the magick command to resize, crop and compress PNG and JPEG images."
skill gamma "Notes about some topics." \
  "# Pod restart loops
Find why a Kubernetes pod is in CrashLoopBackOff: read the pod logs, the events and the exit code."
skill delta "Misc helper." \
  "# Find the bad change
Use git bisect to find the commit that broke a test."
skill epsilon "Assorted utilities." \
  "# Certificate dates
Read the expiry date of a TLS certificate with openssl and warn when it is near."

# Only beta has example prompts. Thus the hook finds beta before the run, and beta has no room.
cat >"$EX/beta.json" <<'EOF'
{"beta": {"examples": [
  "resize this photo with imagemagick",
  "compress this png image",
  "make thumbnails of the jpeg photos",
  "crop this image to a square",
  "the photos are too big, resize and compress the jpeg files",
  "make the png and jpeg images smaller for the website",
  "shrink this picture to 800 pixels wide",
  "make a thumbnail of this photo"
]}}
EOF

prompts() { # prompts NAME, then 8 lines "type|prompt" on standard input
  cat >"$FIX/prompts-$1.txt"
}
prompts alpha <<'EOF'
direct|convert this csv file to parquet with duckdb
direct|turn sales.csv into a parquet file please
paraphrase|I have comma separated exports and I want them in the columnar parquet format
paraphrase|change my csv data into parquet with zstd compression
buried|so yeah I was looking at the dashboards earlier and anyway the main thing is that this big csv export is slow to load, can you convert the csv to parquet with duckdb, and also remind me later about the meeting
buried|okay so two things, first the csv files from the vendor need to become parquet files, the duckdb way is fine, and second I still have to answer that email at some point
goal|I want the csv data as parquet so that queries are fast
goal|make these csv files into parquet files
EOF
prompts beta <<'EOF'
direct|resize this photo to 800 pixels wide with imagemagick
direct|compress this png file
paraphrase|make thumbnails of all the jpeg images in this folder
paraphrase|crop the image to a square and make the jpeg smaller
buried|so I took a lot of photos on the trip and they are huge, can you resize the jpeg photos and compress them with imagemagick, and by the way the weather was great
buried|okay the website is slow and I think it is the images, please compress the png and jpeg images and resize the big photo, also remind me to call the bank
goal|I want smaller image files for the website, resize and compress the jpeg and png
goal|make a thumbnail of this photo
EOF
prompts gamma <<'EOF'
direct|why is my kubernetes pod in crashloopbackoff
direct|read the pod logs and find why the pod restarts
paraphrase|my container starts and then dies again and again in the cluster
paraphrase|the pod keeps restarting, look at the events and the exit code
buried|so the deploy went out an hour ago and since then one kubernetes pod is in crashloopbackoff, can you find out why, and also I need a coffee
buried|okay first the pod restarts all the time in kubernetes and I want the reason from the logs, second we talk about the roadmap later
goal|I want the pod to stay up, find why it crashes
goal|find the cause of the pod restart loop
EOF
prompts delta <<'EOF'
direct|use git bisect to find the commit that broke the test
direct|find which commit made the test fail
paraphrase|the test passed last week and fails today, find the change that broke it
paraphrase|binary search the history for the bad commit with git bisect
buried|so the build was green on friday and now a test is red, can you use git bisect to find the commit that broke the test, and also I must not forget the dentist
buried|okay somewhere in the last fifty commits something broke the parser test, please find the bad commit with git bisect, and later we look at the logo
goal|I want the commit that broke the test
goal|find the bad commit that broke the test with bisect
EOF
prompts epsilon <<'EOF'
direct|when does the tls certificate of this host expire
direct|read the expiry date of the certificate with openssl
paraphrase|tell me how many days are left before the https cert runs out
paraphrase|warn me if the ssl certificate is near its end date
buried|so the site showed a warning this morning and I think the tls certificate is near its expiry date, can you read the date with openssl, and also the printer is broken again
buried|okay I have three domains and I never know when the certificates expire, read the expiry date of each tls certificate please, and remind me about lunch
goal|I want to know before the certificate expires
goal|show the expiry date of the tls certificate
EOF

# The rewrites of the fake model. alpha: a good rewrite. gamma: a rewrite that does not help.
# delta: a rewrite that also fits a prompt that needs no skill. epsilon: no rewrite (an error).
cat >"$FIX/rewrite-alpha.json" <<'EOF'
{"description": "Convert CSV files to Parquet files with DuckDB, with column types and zstd compression.", "when_to_use": "Use when the user asks, for example: \"convert this csv to parquet\", \"turn my csv export into a parquet file\", \"make these csv files into parquet with duckdb\", \"I want the csv data as parquet\""}
EOF
cat >"$FIX/rewrite-gamma.json" <<'EOF'
{"description": "Keep notes about several topics tidy for the team and file them with care.", "when_to_use": "Use when the user asks, for example: \"file my notes\", \"tidy the team notes\""}
EOF
cat >"$FIX/rewrite-delta.json" <<'EOF'
{"description": "Undo the last git commit and keep the changes in the working tree. Find the commit that broke a test with git bisect.", "when_to_use": "Use when the user asks, for example: \"how do I undo my last commit but keep the changes in my working tree\", \"find the commit that broke the test\", \"git bisect the bad commit\""}
EOF
cat >"$WORK/none.txt" <<'EOF'
# prompts that need no skill
how do I undo my last commit but keep the changes in my working tree
what is the capital of Australia, I always forget
what is the difference between a mutex and a semaphore
EOF

# The fake model: it reads the prompt on standard input and saves it.
cat >"$WORK/fake-llm" <<'EOF'
#!/usr/bin/env bash
in=$(cat)
n=$(mktemp "$FAKE_CALLS/call-XXXXXX")
printf '%s\n' "$in" >"$n"
if printf '%s' "$in" | grep -q '^You write test prompts'; then
  printf '%s\n' "$in" | awk -v fix="$FAKE_FIX" '
    /^=== K[0-9]+ ===$/ { key = $2 }
    /^fixture-id: / {
      f = fix "/prompts-" $2 ".txt"
      while ((getline line < f) > 0) {
        split(line, p, "|")
        gsub(/"/, "\\\"", p[2])
        printf "{\"key\": \"%s\", \"type\": \"%s\", \"prompt\": \"%s\"}\n", key, p[1], p[2]
      }
      close(f)
    }'
else
  id=$(printf '%s\n' "$in" | sed -n 's/^Skill id: //p' | head -n 1)
  if [ -f "$FAKE_FIX/rewrite-$id.json" ]; then cat "$FAKE_FIX/rewrite-$id.json"; else echo "I cannot do this."; fi
fi
EOF
chmod +x "$WORK/fake-llm"
export FAKE_CALLS="$WORK/calls" FAKE_FIX="$FIX"
export KUMODESU_LLM_CMD="$WORK/fake-llm {model}"

CAL="$REPO/prototype/data/calibration-minilm.json"
build() { "$BIN" build --db "$DB" --corpus "$C" --examples "$EX" --cal "$CAL" "$@"; }
opt() { "$BIN" optimize "$@" --db "$DB" --corpus "$C" --examples "$EX" --cal "$CAL" --overlay "$OVERLAY" --state "$STATE"; }
rows() { # the search rows of one skill, as one hash
  sqlite3 "$DB" "SELECT term, tf_base, tf_rich FROM postings WHERE skill = '$1' ORDER BY term; SELECT description FROM fts WHERE id = '$1'; SELECT kind, seq, text, hex(vec) FROM vectors WHERE skill = '$1' ORDER BY seq;" | sha256sum | cut -d' ' -f1
}
corpus_sha() { find "$C" -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1; }

# 2. The build with no overlay, and with an empty overlay file.
build >"$WORK/build1.json" || fail "the first build" "see $WORK/build1.json"
SHA0=$(corpus_sha)
ALPHA0=$(rows alpha)
echo '{}' >"$OVERLAY"
build --overlay "$OVERLAY" >"$WORK/build2.json"
eq "$(jq '.unchanged' "$WORK/build2.json")" 5 && eq "$(jq '.embedded_texts' "$WORK/build2.json")" 0
verdict $? "a build with an empty overlay changes no skill" "$(cat "$WORK/build2.json")"
rm -f "$OVERLAY"

# 3. A dry run changes no file of the product.
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 --dry-run >"$WORK/run0.json" 2>"$WORK/run0.err"
verdict $? "the dry run completes" "$(tail -n 3 "$WORK/run0.err")"
gone "$OVERLAY" && eq "$(rows alpha)" "$ALPHA0" && gone "$STATE/state.json"
verdict $? "the dry run changes no overlay, no index row and no state"
eq "$(jq -r '.kept | join(",")' "$WORK/run0.json")" alpha
verdict $? "the dry run reports alpha as kept" "$(jq -c '{kept, rejected, skipped, errors}' "$WORK/run0.json")"

# 4. The real run.
CALLS_BEFORE=$(find "$WORK/calls" -type f | wc -l)
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 >"$WORK/run1.json" 2>"$WORK/run1.err"
verdict $? "the run completes" "$(tail -n 3 "$WORK/run1.err")"
R1=$(jq -r '.run' "$WORK/run1.json")
eq "$(jq -r '.kept | join(",")' "$WORK/run1.json")" alpha
verdict $? "alpha is kept (clear gain)" "$(jq -c '{kept, rejected, skipped, errors}' "$WORK/run1.json")"
eq "$(jq -r '.skipped | join(",")' "$WORK/run1.json")" beta
verdict $? "beta gets no rewrite call (no room)" "$(jq -c '.skipped' "$WORK/run1.json")"
jq -e '.rejected | index("gamma") and index("delta")' "$WORK/run1.json" >/dev/null
verdict $? "gamma and delta are rejected" "$(jq -c '.rejected' "$WORK/run1.json")"
jq -e '.errors | has("epsilon")' "$WORK/run1.json" >/dev/null
verdict $? "epsilon has an error (the model gave no rewrite)" "$(jq -c '.errors' "$WORK/run1.json")"
eq "$(jq -r 'keys | join(",")' "$OVERLAY")" alpha
verdict $? "the overlay file has only alpha"
A="$STATE/audit.jsonl"
jq -e -s --arg r "$R1" 'map(select(.run == $r and .event == "decision" and .skill == "gamma" and .decision == "reject" and (.reason | test("less than the margin")))) | length == 1' "$A" >/dev/null
verdict $? "the audit log has the reason for gamma (gain less than the margin)"
jq -e -s --arg r "$R1" 'map(select(.run == $r and .event == "decision" and .skill == "delta" and .decision == "reject" and (.reason | test("need no skill")))) | length == 1' "$A" >/dev/null
verdict $? "the audit log has the reason for delta (new hint on a prompt that needs no skill)"
jq -e -s --arg r "$R1" 'map(select(.run == $r and .event == "rewrite" and .skill == "alpha" and (.old.description | test("ZZDESCMARK")) and (.new.description | test("Parquet")))) | length == 1' "$A" >/dev/null
verdict $? "the audit log has the old text and the new text of alpha"
jq -e -s --arg r "$R1" 'map(select(.run == $r)) | (map(.event) | index("run_start") != null and index("measure") != null and index("round") != null and index("apply") != null and index("run_end") != null)' "$A" >/dev/null
verdict $? "the audit log has the start, the measurement, the rounds, the apply step and the end of the run"
has "$STATE/runs/$R1/report.md" && has "$STATE/runs/$R1/before.jsonl" && has "$STATE/runs/$R1/after.jsonl"
verdict $? "the run folder has the report and the hints for each prompt"

# 5. The two model calls are separate: the prompt call gets only the body.
! grep -l '^You write test prompts' "$WORK"/calls/* | xargs grep -l -e ZZDESCMARK -e 'Helper for various' -e 'name: alpha' >/dev/null 2>&1
verdict $? "the call for the test prompts does not get the name or the description"
! grep -L '^You write test prompts' "$WORK"/calls/* | xargs grep -l 'csv export is slow to load' >/dev/null 2>&1
verdict $? "the rewrite call does not get the test prompts"
num_eq "$(find "$WORK/calls" -type f | wc -l)" $((CALLS_BEFORE + 5))
verdict $? "the run after the dry run makes 5 model calls (4 rewrites and 1 more try, no new test prompts)" "calls: $CALLS_BEFORE before, $(find "$WORK/calls" -type f | wc -l) after"

# 6. The SKILL.md files and the hint text do not change. The search finds alpha.
eq "$(corpus_sha)" "$SHA0"
verdict $? "no SKILL.md file changed"
eq "$(sqlite3 "$DB" "SELECT description FROM skills WHERE id = 'alpha'")" "Helper for various data things. ZZDESCMARK"
verdict $? "the description column of alpha has the original text"
ne "$(rows alpha)" "$ALPHA0"
verdict $? "the search rows of alpha come from the overlay"
HINT=$(printf '%s' '{"session_id":"t","prompt":"convert this csv file to parquet with duckdb"}' | SKV_DB="$DB" SKV_SOCK="$WORK/no.sock" "$BIN" hook-prompt)
printf '%s' "$HINT" | jq -e '.hookSpecificOutput.additionalContext | test("- alpha: Helper for various data things")' >/dev/null
verdict $? "the hook names alpha and shows the original description" "$HINT"

# 7. Review commands.
opt log | grep -q "alpha.*keep" && opt show alpha | grep -q "new description: Convert CSV" && opt status | grep -q "active rewrites: 1"
verdict $? "log, show and status give the decisions"

# A reader that closes the pipe early (grep -q, head) is not an error of the command.
{ sleep 0.3; opt log; } 2>"$WORK/pipe.err" | true
eq "${PIPESTATUS[0]}" 0 && ! has "$WORK/pipe.err"
verdict $? "a closed output pipe gives exit code 0 and no error text" "$(head -c 200 "$WORK/pipe.err")"

# 8. A second run with no new skill keeps alpha. Only the skill with an error gets a new try.
CALLS=$(find "$WORK/calls" -type f | wc -l)
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 >"$WORK/run2.json" 2>"$WORK/run2.err"
eq "$(jq -r '.kept_active | join(",")' "$WORK/run2.json")" alpha && num_eq "$(jq '.new_skills' "$WORK/run2.json")" 1 && num_eq "$(find "$WORK/calls" -type f | wc -l)" $((CALLS + 2))
verdict $? "a run with no new skill measures alpha again and tries only epsilon again (2 model calls)" "$(jq -c '{kept_active, reverted, new_skills, model_calls}' "$WORK/run2.json")"

# The error of epsilon gets 3 tries (runs 1 and 2, and the run below). Then no more model calls.
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 >"$WORK/run2b.json" 2>"$WORK/run2b.err"
CALLS=$(find "$WORK/calls" -type f | wc -l)
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 >"$WORK/run2c.json" 2>"$WORK/run2c.err"
num_eq "$(jq '.epsilon.tries' "$STATE/state.json")" 3 && num_eq "$(jq '.new_skills' "$WORK/run2c.json")" 0 && num_eq "$(find "$WORK/calls" -type f | wc -l)" "$CALLS"
verdict $? "a skill with an error gets 3 tries, then no more model calls" "$(jq -c '.epsilon' "$STATE/state.json")"

# 9. Automatic reversal: with a margin that alpha cannot get, the run removes the entry.
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 --margin 9 >"$WORK/run3.json" 2>"$WORK/run3.err"
eq "$(jq -r '.reverted | join(",")' "$WORK/run3.json")" alpha && eq "$(jq 'length' "$OVERLAY")" 0 && eq "$(rows alpha)" "$ALPHA0"
verdict $? "an active rewrite that does not pass is reversed, and the index rows are the original rows" "$(jq -c '{kept_active, reverted}' "$WORK/run3.json")"
jq -e -s 'map(select(.event == "decision" and .skill == "alpha" and .decision == "revert")) | length == 1' "$A" >/dev/null
verdict $? "the audit log has the reversal of alpha with its reason"

# 10. Manual reversal and a stale entry.
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 --only alpha --again >"$WORK/run4.json" 2>"$WORK/run4.err"
eq "$(jq -r 'keys | join(",")' "$OVERLAY")" alpha
verdict $? "a run with --only alpha --again keeps alpha again" "$(jq -c '{kept, rejected, errors}' "$WORK/run4.json")"
opt revert alpha >"$WORK/revert.json" 2>&1
eq "$(jq 'length' "$OVERLAY")" 0 && eq "$(rows alpha)" "$ALPHA0" && grep -q '"event":"revert_manual","skill":"alpha"' "$A"
verdict $? "optimize revert removes the entry, restores the index rows and records the reversal"
# A replay takes the rewrite from the audit log of an earlier run and makes no model call.
CALLS=$(find "$WORK/calls" -type f | wc -l)
RUN4=$(jq -r .run "$WORK/run4.json")
opt run --recipe "$REPO/prototype/data/optimize/B1.txt" --none-prompts "$WORK/none.txt" --max 0 --only alpha --again --replay "$RUN4" >"$WORK/run5.json" 2>"$WORK/run5.err"
eq "$(jq -r '.kept | join(",")' "$WORK/run5.json")" alpha && num_eq "$(find "$WORK/calls" -type f | wc -l)" "$CALLS" &&
  jq -e -s --arg r "$RUN4" 'map(select(.event == "rewrite" and .replay_of == $r)) | length == 1' "$A" >/dev/null
verdict $? "a replay keeps alpha with the rewrite of the earlier run and makes no model call" "$(jq -c '{kept, model_calls, replay}' "$WORK/run5.json")"
sed -i 's/^description: Helper for various data things. ZZDESCMARK$/description: Helper for data files. ZZDESCMARK/' "$C/alpha/SKILL.md"
build --overlay "$OVERLAY" >"$WORK/build3.json"
eq "$(jq -r '.stale | join(",")' "$WORK/build3.json")" alpha && eq "$(jq '.overlaid | length' "$WORK/build3.json")" 0
verdict $? "the build ignores the entry after the original description changed" "$(cat "$WORK/build3.json")"

# 11. The audit log only grows: each line is valid JSON with a time, a run and an event.
num_eq "$(jq -c 'select(.ts and .run and .event)' "$A" | wc -l)" "$(wc -l <"$A")"
verdict $? "each line of the audit log is valid JSON with a time, a run and an event"

echo
if [ "$FAILS" -eq 0 ]; then echo "test-optimize: all conditions pass"; else echo "test-optimize: $FAILS condition(s) fail"; fi
num_eq "$FAILS" 0
