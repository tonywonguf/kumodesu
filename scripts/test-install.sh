#!/usr/bin/env bash
# Test of scripts/install.sh and scripts/uninstall.sh on a copy of the Claude Code setup.
#
#   scripts/test-install.sh WORK_DIR [--arm R7|R7L|R7S|R6|R3|R2|R1] [--keep]
#
# The test makes a new HOME folder in WORK_DIR and copies the settings file and the skill
# folders into it. It does not change the live setup: no live settings change, no live
# service. A stub takes the place of "systemctl --user": it starts the daemon with the
# EnvironmentFile and the ExecStart line of the service file.
# If the live setup has a Kumodesu install, the test removes the entries of that install from
# the copy of the settings file. The copy then is a setup with no Kumodesu.
# The test adds three skills to the copy: one that the user set to "off", one that the user
# set to "name-only", and one with "disable-model-invocation: true".
# Result: WORK_DIR/evidence.json and one PASS or FAIL line for each condition.
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
WORK=${1:?give a work folder}
shift
ARM=R7 # the default arm of scripts/install.sh
KEEP=0
while [ $# -gt 0 ]; do
  case $1 in
    --arm)
      ARM=$2
      shift 2
      ;;
    --keep)
      KEEP=1
      shift
      ;; # stop after the fail-open part and keep the install in the copy
    *)
      echo "test: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)
LIVE_HOME=$HOME
COPY="$WORK/home"
[ ! -e "$COPY" ] || {
  echo "test: $COPY exists. Give a new work folder." >&2
  exit 2
}
PROMPTS="$REPO/scripts/test-prompts.txt"
LIVE_SETTINGS="$LIVE_HOME/.claude/settings.json"
LIVE_SHA=$(sha256sum "$LIVE_SETTINGS" | cut -d' ' -f1)
# The live setup can have its own Kumodesu install. The test must not change it.
live_state() {
  local f
  for f in "$LIVE_HOME/.config/systemd/user"/kumodesu*.service "$LIVE_HOME/.config/systemd/user"/kumodesu*.timer \
    "$LIVE_HOME/.config/kumodesu/env" "$LIVE_HOME/.local/share/kumodesu/bin/skv-rs" \
    "$LIVE_HOME/.local/share/kumodesu/overlay.json" "$LIVE_HOME/.local/state/kumodesu/manifest.json"; do
    if [ -f "$f" ]; then sha256sum "$f"; else echo "none $f"; fi
  done
}
LIVE_STATE=$(live_state)

FAILS=0
RESULTS="$WORK/results.jsonl"
: >"$RESULTS"
pass() {
  printf 'PASS  %s\n' "$1"
  jq -cn --arg n "$1" --arg d "${2:-}" '{name: $n, ok: true, detail: $d}' >>"$RESULTS"
}
fail() {
  printf 'FAIL  %s  %s\n' "$1" "${2:-}"
  jq -cn --arg n "$1" --arg d "${2:-}" '{name: $n, ok: false, detail: $d}' >>"$RESULTS"
  FAILS=$((FAILS + 1))
}
check() { # check NAME COMMAND...: PASS when the command gives exit code 0
  local name=$1
  shift
  if "$@" >/dev/null 2>&1; then pass "$name"; else fail "$name" "command: $*"; fi
}
verdict() { # verdict EXIT_CODE NAME [DETAIL_FOR_PASS] [DETAIL_FOR_FAIL]
  if [ "$1" -eq 0 ]; then pass "$2" "${3:-}"; else fail "$2" "${4:-}"; fi
}

# 1. The copy of the setup.
mkdir -p "$COPY/.claude/plugins" "$COPY/.agents" "$WORK/run" "$WORK/bin"
cp -p "$LIVE_SETTINGS" "$COPY/.claude/settings.json"
cp -a "$LIVE_HOME/.claude/skills" "$COPY/.claude/skills"
cp -a "$LIVE_HOME/.agents/skills" "$COPY/.agents/skills"
cp -p "$LIVE_HOME/.claude/plugins/installed_plugins.json" "$COPY/.claude/plugins/"
LIVE_MANIFEST="$LIVE_HOME/.local/state/kumodesu/manifest.json"
if [ "$(jq -r '.stage' "$LIVE_MANIFEST" 2>/dev/null)" = complete ]; then
  jq --slurpfile m "$LIVE_MANIFEST" '
    def strip: map(.hooks |= map(select((.command // "") | startswith($m[0].hook) | not))) | map(select((.hooks | length) > 0));
    reduce ($m[0].overrides // {} | to_entries[]) as $e (.;
      if .skillOverrides[$e.key] == $e.value then del(.skillOverrides[$e.key]) else . end)
    | (if .hooks.SessionStart then .hooks.SessionStart |= strip else . end)
    | (if .hooks.UserPromptSubmit then .hooks.UserPromptSubmit |= strip else . end)
    | (if .hooks.PostToolUse then .hooks.PostToolUse |= strip else . end)
    | (if .hooks.PostToolUse == [] then del(.hooks.PostToolUse) else . end)
    | if (.skillOverrides // {} | length) == 0 then del(.skillOverrides) else . end' \
    "$LIVE_SETTINGS" >"$COPY/.claude/settings.json"
fi
# Three skills for the tests of the native list. The special words in the descriptions are in
# no other skill, so a search for them finds only these skills.
test_skill() { # test_skill NAME DESCRIPTION [FRONTMATTER_LINE]
  mkdir -p "$COPY/.claude/skills/$1"
  {
    printf -- '---\nname: %s\ndescription: %s\n' "$1" "$2"
    [ -z "${3:-}" ] || printf '%s\n' "$3"
    printf -- '---\n\n# %s\n\nA skill for the install test.\n' "$1"
  } >"$COPY/.claude/skills/$1/SKILL.md"
}
test_skill kumodesu-test-off "Calibrate the zorbaflux widget of the test bench. Use when the user asks for a zorbaflux calibration."
test_skill kumodesu-test-named "Align the quibblex antenna of the test bench. Use when the user asks for a quibblex alignment."
test_skill kumodesu-test-manual "Drain the plonkwater tank of the test bench. Use when the user asks to drain the plonkwater tank." "disable-model-invocation: true"
jq '.skillOverrides = ((.skillOverrides // {}) + {"kumodesu-test-off": "off", "kumodesu-test-named": "name-only"})' \
  "$COPY/.claude/settings.json" >"$WORK/tmp.json" && cp "$WORK/tmp.json" "$COPY/.claude/settings.json"
cp -p "$COPY/.claude/settings.json" "$WORK/settings.original.json"

# 2. The stub for "systemctl --user".
cat >"$WORK/bin/systemctl-stub" <<'EOF'
#!/usr/bin/env bash
# Stub for "systemctl --user" in the install test. It keeps a list of the calls.
echo "$*" >>"$KUMODESU_TEST_DIR/systemctl.log"
unit="$HOME/.config/systemd/user/kumodesu.service"
pidf="$KUMODESU_TEST_DIR/daemon.pid"
stop() { [ -f "$pidf" ] && kill "$(cat "$pidf")" 2>/dev/null; rm -f "$pidf"; return 0; }
start() {
  [ -n "${KUMODESU_TEST_FAIL:-}" ] && exit 0 # the daemon does not start
  envf=$(sed -n 's/^EnvironmentFile=//p' "$unit")
  cmd=$(sed -n 's/^ExecStart=//p' "$unit")
  out=$(sed -n 's/^StandardOutput=append://p' "$unit")
  (
    set -a
    # shellcheck source=/dev/null
    . "$envf"
    set +a
    # shellcheck disable=SC2086  # the ExecStart line is a command with arguments
    setsid nice -n 10 $cmd >>"$out" 2>&1 &
    echo $! >"$pidf"
  )
}
case "$*" in
  daemon-reload) ;;
  "enable --now kumodesu.service" | "start kumodesu.service") start ;;
  "disable --now kumodesu.service" | "stop kumodesu.service") stop ;;
  "restart kumodesu.service")
    stop
    start
    ;;
  # The test starts no timer. The call is in the list of the calls.
  "enable --now kumodesu-optimize.timer" | "disable --now kumodesu-optimize.timer") ;;
  *) echo "systemctl-stub: unknown call: $*" >&2; exit 1 ;;
esac
EOF
chmod +x "$WORK/bin/systemctl-stub"

# The environment of each command of the test: the copy is HOME, and no XDG folder
# variable points to the live setup.
run() {
  env -i HOME="$COPY" PATH="$PATH" LANG=en_US.UTF-8 XDG_RUNTIME_DIR="$WORK/run" \
    CARGO_HOME="${CARGO_HOME:-$LIVE_HOME/.cargo}" KUMODESU_TEST_DIR="$WORK" \
    KUMODESU_SYSTEMCTL="$WORK/bin/systemctl-stub" KUMODESU_SOCK="$WORK/run/kumodesu.sock" \
    KUMODESU_MODEL_SRC="$LIVE_HOME/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx" \
    KUMODESU_TEST_FAIL="${TEST_FAIL:-}" "$@"
}
DATA="$COPY/.local/share/kumodesu"
STATE="$COPY/.local/state/kumodesu"
HOOK="$DATA/bin/kumodesu-hook"
UNIT="$COPY/.config/systemd/user/kumodesu.service"
SETTINGS="$COPY/.claude/settings.json"

# One hook call, as Claude Code does it: a new shell, the hook JSON on stdin.
# Prints "MILLISECONDS EXIT_CODE". The output of the hook goes to the file $2.
hook_call() {
  local json t0 t1 rc
  json=$(jq -cn --arg p "$1" '{session_id: "kumodesu-test", hook_event_name: "UserPromptSubmit", prompt: $p}')
  t0=${EPOCHREALTIME/./}
  printf '%s' "$json" | run sh -c "$HOOK hook-prompt" >"$2" 2>"$2.err"
  rc=$?
  t1=${EPOCHREALTIME/./}
  echo "$(((t1 - t0) / 1000)) $rc"
}
valid_out() { [ ! -s "$1" ] || jq -e '.hookSpecificOutput.hookEventName == "UserPromptSubmit"' "$1" >/dev/null 2>&1; }

# 2a. One default arm. The installer, the README, the install plan, the results document and the
# benchmark script must name the same arm, and the benchmark arm must have the same hint policy
# as the installer.
DEFAULT=$(sed -n 's/^DEFAULT_ARM=//p' "$REPO/scripts/install.sh")
run "$REPO/scripts/install.sh" --dry-run >"$WORK/dry-default.txt" 2>&1
check "default arm: a dry run with no --arm names the default arm" grep -q "arm $DEFAULT: " "$WORK/dry-default.txt"
check "default arm: the dry run changes nothing" test ! -e "$DATA" -a ! -e "$UNIT"
check "default arm: the README names it" grep -q "arm $DEFAULT\\." "$REPO/README.md"
check "default arm: the install plan names it" grep -q "The installer uses arm $DEFAULT " "$REPO/docs/07-install-plan.md"
check "default arm: the results document names it" grep -q "default arm, $DEFAULT" "$REPO/docs/13-eval-fixes.md"
run "$REPO/scripts/install.sh" --policy >"$WORK/policy-default.txt" 2>&1
python3 - "$REPO/prototype/bench/build_rust_arms.py" "$DEFAULT" >"$WORK/policy-bench.txt" 2>&1 <<'PY'
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("arms", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
env, core = mod.ARMS[sys.argv[2]]
for key in sorted(env):
    print(f'{key}="{env[key]}"')
print(f'LIST="{core if isinstance(core, str) else "core" if core else "none"}"')
PY
check "default arm: the benchmark arm has the hint policy of the installer" \
  diff <(grep -v '^KUMODESU_ARM=' "$WORK/policy-default.txt" | sort) <(sort "$WORK/policy-bench.txt")

# 3. A failed install leaves no part (the daemon does not start in this case).
if [ "$ARM" != R2 ]; then
  TEST_FAIL=1 run "$REPO/scripts/install.sh" --arm "$ARM" >"$WORK/install-fail.log" 2>&1
  rc=$?
  if [ $rc -ne 0 ]; then
    pass "failed install: exit code is not 0" "exit $rc"
  else
    fail "failed install: exit code is not 0"
  fi
  check "failed install: settings file not changed" cmp -s "$SETTINGS" "$WORK/settings.original.json"
  check "failed install: data folder removed" test ! -e "$DATA"
  check "failed install: service file removed" test ! -e "$UNIT"
fi

# 4. The install.
t0=$(date +%s)
run "$REPO/scripts/install.sh" --arm "$ARM" >"$WORK/install.log" 2>&1
rc=$?
INSTALL_S=$(($(date +%s) - t0))
if [ $rc -eq 0 ]; then
  pass "install: exit code 0" "${INSTALL_S} s"
else
  fail "install: exit code 0" "exit $rc, see $WORK/install.log"
fi
jq -e . "$SETTINGS" >/dev/null 2>&1
verdict $? "install: settings file is valid JSON"
jq -e --arg c "$HOOK hook-prompt" '[.hooks.UserPromptSubmit[].hooks[].command] | index($c)' "$SETTINGS" >/dev/null 2>&1
verdict $? "install: UserPromptSubmit hook entry"
jq -e --arg c "$HOOK hook-session" '[.hooks.SessionStart[].hooks[].command] | index($c)' "$SETTINGS" >/dev/null 2>&1
verdict $? "install: SessionStart hook entry"
jq -e --arg c "$HOOK log-load" '[.hooks.PostToolUse[] | select(.matcher == "Skill|Read") | .hooks[].command] | index($c)' "$SETTINGS" >/dev/null 2>&1
verdict $? "install: PostToolUse hook entry for Skill and Read"
jq -e --slurpfile o "$WORK/settings.original.json" '
  . as $n | [$o[0].hooks | to_entries[] | .key as $k | .value as $v | ($n.hooks[$k][0:($v | length)] == $v)] | all' "$SETTINGS" >/dev/null 2>&1
verdict $? "install: each old hook entry is still there, in the same order"
jq -e --slurpfile o "$WORK/settings.original.json" '
  (del(.hooks, .skillOverrides)) == ($o[0] | del(.hooks, .skillOverrides))' "$SETTINGS" >/dev/null 2>&1
verdict $? "install: the other settings did not change"
check "install: backup is equal to the old settings file" cmp -s "$(jq -r .backup "$STATE/manifest.json")" "$WORK/settings.original.json"
SKILLS=$(jq '[.[] | select(.state == "indexed")] | length' "$DATA/sources.json" 2>/dev/null || echo 0)
HIDDEN=$(jq '[.[] | select(. == "user-invocable-only")] | length' "$DATA/overrides.json" 2>/dev/null || echo 0)
if [ "$SKILLS" -gt 100 ]; then
  pass "install: index has the live skills" "$SKILLS skills, $HIDDEN hidden from the native list"
else
  fail "install: index has the live skills" "$SKILLS"
fi
if [ "$ARM" != R2 ]; then
  check "install: daemon process is alive" kill -0 "$(cat "$WORK/daemon.pid")"
  check "install: daemon socket exists" test -S "$WORK/run/kumodesu.sock"
  if command -v systemd-analyze >/dev/null; then
    if out=$(systemd-analyze --user verify "$UNIT" 2>&1) && ! printf '%s' "$out" | grep -q 'kumodesu.service'; then
      pass "install: systemd accepts the service file" "systemd-analyze --user verify"
    else
      fail "install: systemd accepts the service file" "$out"
    fi
  fi
  RSS=$(awk '/VmRSS/ {print int($2 / 1024)}' "/proc/$(cat "$WORK/daemon.pid")/status" 2>/dev/null || echo 0)
fi
check "install: a second install is refused" bash -c "! env -i HOME='$COPY' PATH='$PATH' '$REPO/scripts/install.sh' --arm '$ARM'"
check "install: session hook gives the note" bash -c "echo '{}' | env -i HOME='$COPY' PATH='$PATH' '$HOOK' hook-session | jq -e '.hookSpecificOutput.additionalContext | length > 20'"

# 4a. The skillOverrides entries of the user, and the skills that only the user starts.
src_state() { jq -r --arg n "$1" '.[] | select(.name == $n) | .state' "$DATA/sources.json"; }
absent() { ! grep -q "$1" "$2"; } # absent TEXT FILE
check "user entries: the off entry of the user stays" jq -e '.skillOverrides["kumodesu-test-off"] == "off"' "$SETTINGS"
check "user entries: the name-only entry of the user stays" jq -e '.skillOverrides["kumodesu-test-named"] == "name-only"' "$SETTINGS"
check "user entries: the install record does not own them" jq -e '.overrides | (has("kumodesu-test-off") or has("kumodesu-test-named")) | not' "$STATE/manifest.json"
check "user entries: a skill that the user set to off is not indexed" test "$(src_state kumodesu-test-off)" = off-by-user
check "user entries: a name-only skill is indexed" test "$(src_state kumodesu-test-named)" = indexed
hook_call "align the quibblex antenna of the test bench, i need a quibblex alignment" "$WORK/out.named" >/dev/null
check "user entries: the hook gives a hint for the name-only skill" grep -q kumodesu-test-named "$WORK/out.named"
hook_call "calibrate the zorbaflux widget of the test bench, i need a zorbaflux calibration" "$WORK/out.offskill" >/dev/null
check "user entries: the hook gives no hint for the off skill" absent kumodesu-test-off "$WORK/out.offskill"
run "$DATA/bin/kumodesu" search zorbaflux calibration of the widget >"$WORK/search-off.txt" 2>&1
check "user entries: a search does not find the off skill" absent kumodesu-test-off "$WORK/search-off.txt"
check "manual skills: mode hint keeps the skill in the index" test "$(src_state kumodesu-test-manual)" = indexed
check "manual skills: the record has the manual mark" jq -e '.[] | select(.name == "kumodesu-test-manual") | .manual == true' "$DATA/sources.json"
hook_call "drain the plonkwater tank of the test bench" "$WORK/out.manual" >/dev/null
check "manual skills: mode hint gives a hint for the skill" grep -q kumodesu-test-manual "$WORK/out.manual"
run "$DATA/bin/kumodesu" status >"$WORK/status.txt" 2>&1
verdict $? "status: exit code 0" "" "see $WORK/status.txt"
check "status: shows the arm" grep -q "^arm $ARM:" "$WORK/status.txt"
check "status: shows the entries of the user" grep -q "skills with your own skillOverrides entry: 2" "$WORK/status.txt"
check "status: the settings file agrees with the index" grep -q "native list: the settings file agrees with the index" "$WORK/status.txt"

# 4c. A new skill after the install. reindex and status do not change the settings file.
# "kumodesu apply" changes it, after a backup.
cp -p "$SETTINGS" "$WORK/settings.before-apply.json"
test_skill kumodesu-test-new "Polish the grumbit lens of the test bench. Use when the user asks for a grumbit polish."
run "$DATA/bin/kumodesu" reindex >"$WORK/reindex.log" 2>&1
verdict $? "new skill: reindex has exit code 0" "" "see $WORK/reindex.log"
check "new skill: reindex does not change the settings file" cmp -s "$SETTINGS" "$WORK/settings.before-apply.json"
check "new skill: the index has it" test "$(src_state kumodesu-test-new)" = indexed
run "$DATA/bin/kumodesu" status >"$WORK/status-drift.txt" 2>&1
check "new skill: status shows 1 skill to hide" grep -q "native list: 1 skills to hide are not hidden" "$WORK/status-drift.txt"
run "$DATA/bin/kumodesu" apply --dry-run >"$WORK/apply-dry.txt" 2>&1
check "apply --dry-run: names the new skill" grep -qx "hide from the native list: kumodesu-test-new" "$WORK/apply-dry.txt"
check "apply --dry-run: no change to the settings file" cmp -s "$SETTINGS" "$WORK/settings.before-apply.json"
run "$DATA/bin/kumodesu" apply >"$WORK/apply.txt" 2>&1
verdict $? "apply: exit code 0" "" "see $WORK/apply.txt"
jq -e --slurpfile o "$WORK/settings.before-apply.json" '
  . == ($o[0] | .skillOverrides["kumodesu-test-new"] = "user-invocable-only")' "$SETTINGS" >/dev/null 2>&1
verdict $? "apply: the only change is the entry for the new skill"
APPLY_BACKUP=$(find "$STATE/backup" -name 'settings.json.before-apply.*' | head -1)
check "apply: a backup of the settings file from before the change" cmp -s "$APPLY_BACKUP" "$WORK/settings.before-apply.json"
check "apply: the install record owns the new entry" jq -e '.overrides["kumodesu-test-new"] == "user-invocable-only"' "$STATE/manifest.json"
check "apply: the install record has the new hash of the settings file" test "$(jq -r .sha256_after "$STATE/manifest.json")" = "$(sha256sum "$SETTINGS" | cut -d' ' -f1)"
run "$DATA/bin/kumodesu" apply >"$WORK/apply-again.txt" 2>&1
check "apply: a second apply makes no change" grep -q "No change" "$WORK/apply-again.txt"
rm -rf "$COPY/.claude/skills/kumodesu-test-new"
run "$DATA/bin/kumodesu" reindex >>"$WORK/reindex.log" 2>&1
sleep 1 # the name of the backup has the time in seconds
run "$DATA/bin/kumodesu" apply >"$WORK/apply-drop.txt" 2>&1
check "apply: a removed skill loses its entry" grep -qx "remove the old entry: kumodesu-test-new" "$WORK/apply-drop.txt"
jq -e --slurpfile o "$WORK/settings.before-apply.json" '. == $o[0]' "$SETTINGS" >/dev/null 2>&1
verdict $? "apply: the settings file is again the file from after the install"

# 4b. The update of the install, with the timer for the optimizer.
OPT_TIMER="$COPY/.config/systemd/user/kumodesu-optimize.timer"
cp -p "$SETTINGS" "$WORK/settings.before-update.json"
cp -p "$COPY/.config/kumodesu/env" "$WORK/env.before-update"
run "$REPO/scripts/install.sh" --update --optimize-timer --bin "$REPO/crates/skv-rs/target/release/skv-rs" >"$WORK/update.log" 2>&1
verdict $? "update: exit code 0" "" "see $WORK/update.log"
check "update: settings file not changed" cmp -s "$SETTINGS" "$WORK/settings.before-update.json"
check "update: configuration file not changed" cmp -s "$COPY/.config/kumodesu/env" "$WORK/env.before-update"
check "update: the program from before the update stays" test -x "$DATA/bin/skv-rs.prev"
check "update: the recipe is in the data folder" test -s "$DATA/data/optimize/B1.txt"
check "update: the prompts that need no skill are in the data folder" test -s "$DATA/data/optimize/none-prompts.txt"
check "update: timer file and its service file" test -s "$OPT_TIMER" -a -s "${OPT_TIMER%.timer}.service"
check "update: the timer is in the calls of systemctl" grep -qx "enable --now kumodesu-optimize.timer" "$WORK/systemctl.log"
if command -v systemd-analyze >/dev/null; then
  if out=$(systemd-analyze --user verify "$OPT_TIMER" 2>&1) && ! printf '%s' "$out" | grep -q 'kumodesu-optimize'; then
    pass "update: systemd accepts the timer file" "systemd-analyze --user verify"
  else
    fail "update: systemd accepts the timer file" "$out"
  fi
fi
check "update: kumodesu optimize status answers" run "$DATA/bin/kumodesu" optimize status
# the timer command of the installed tool: off removes the two files, on makes them again
run "$DATA/bin/kumodesu" optimize timer off >/dev/null 2>&1
check "timer off: the two files are removed" test ! -e "$OPT_TIMER" -a ! -e "${OPT_TIMER%.timer}.service"
check "timer off: the call of systemctl" grep -qx "disable --now kumodesu-optimize.timer" "$WORK/systemctl.log"
run "$DATA/bin/kumodesu" optimize timer on >/dev/null 2>&1
check "timer on: the two files exist again" test -s "$OPT_TIMER" -a -s "${OPT_TIMER%.timer}.service"
if [ "$ARM" != R2 ]; then check "update: daemon process is alive after the restart" kill -0 "$(cat "$WORK/daemon.pid")"; fi

# 4d. A change of the arm with --update --arm. Only the hint policy lines change.
POLICY='^(SKV_MODE|SKV_THRESHOLD|SKV_GRAY|SKV_GRAY_TEXT|SKV_GRAY_DESC|SKV_SURE_MAX|SKV_GRAY_MAX|SKV_GRAY_ALONE|SKV_GRAY_ALONE_TEXT|SKV_GRAY_LEAD|SKV_HINT_BUDGET|KUMODESU_ARM)='
same_lines() { # same_lines FILE FILE [PATTERN_TO_IGNORE]
  diff <(grep -Ev "${3:-^$}" "$1" | sort) <(grep -Ev "${3:-^$}" "$2" | sort)
}
if [ "$ARM" != R2 ]; then
  # R7S has the most hint policy lines, thus the change adds lines and removes them again.
  OTHER=R7S
  [ "$ARM" != R7S ] || OTHER=R6
  ENVF="$COPY/.config/kumodesu/env"
  cp -p "$ENVF" "$WORK/env.before-arm"
  run "$REPO/scripts/install.sh" --update --arm "$OTHER" --bin "$REPO/crates/skv-rs/target/release/skv-rs" >"$WORK/update-arm.log" 2>&1
  verdict $? "update --arm: exit code 0" "$ARM to $OTHER" "see $WORK/update-arm.log"
  check "update --arm: the configuration file has the new arm" grep -qx "KUMODESU_ARM=\"$OTHER\"" "$ENVF"
  check "update --arm: the file from before stays as env.prev" cmp -s "$ENVF.prev" "$WORK/env.before-arm"
  check "update --arm: the lines that are not hint policy did not change" same_lines "$ENVF" "$WORK/env.before-arm" "$POLICY"
  check "update --arm: settings file not changed" cmp -s "$SETTINGS" "$WORK/settings.before-update.json"
  check "update --arm: the install record has the new arm" test "$(jq -r .arm "$STATE/manifest.json")" = "$OTHER"
  run "$DATA/bin/kumodesu" status >"$WORK/status-arm.txt" 2>&1
  check "update --arm: status shows the new arm" grep -q "^arm $OTHER:" "$WORK/status-arm.txt"
  run "$REPO/scripts/install.sh" --update --arm R2 --bin "$REPO/crates/skv-rs/target/release/skv-rs" >"$WORK/update-arm-r2.log" 2>&1
  rc=$?
  if [ $rc -ne 0 ] && grep -qx "KUMODESU_ARM=\"$OTHER\"" "$ENVF"; then
    pass "update --arm: an arm with a different service setup is refused, with no change" "exit $rc"
  else
    fail "update --arm: an arm with a different service setup is refused, with no change" "exit $rc"
  fi
  run "$REPO/scripts/install.sh" --update --arm "$ARM" --bin "$REPO/crates/skv-rs/target/release/skv-rs" >>"$WORK/update-arm.log" 2>&1
  verdict $? "update --arm: back to arm $ARM" "" "see $WORK/update-arm.log"
  check "update --arm: the configuration file has the same lines as before" same_lines "$ENVF" "$WORK/env.before-arm"
fi

# 4f. A change of the list mode with --update --list. The configuration file gets the new mode.
#     The settings file changes only with "kumodesu apply". In the mode "names", each core skill
#     that Kumodesu can change has the value name-only. In the mode "core", it has no entry.
sorted_json() { jq -S . "$1"; }
named_ok() { # each name-only entry of the plan is in the settings file, and there is one or more
  jq -e --slurpfile s "$SETTINGS" '[to_entries[] | select(.value == "name-only")]
    | length > 0 and all(.[]; $s[0].skillOverrides[.key] == "name-only")' "$DATA/overrides.json" >/dev/null
}
no_named() { # no name-only entry in the plan, and the install record has none
  jq -e '[.[] | select(. == "name-only")] | length == 0' "$DATA/overrides.json" >/dev/null &&
    jq -e '[(.overrides // {})[] | select(. == "name-only")] | length == 0' "$STATE/manifest.json" >/dev/null
}
ENVF="$COPY/.config/kumodesu/env"
LIST0=$(sed -n 's/^KUMODESU_LIST="\(.*\)"$/\1/p' "$ENVF")
NEWLIST=names
[ "$LIST0" != names ] || NEWLIST=core
if [ "$LIST0" = names ]; then
  check "install: each core skill that can change has the value name-only" named_ok
fi
cp -p "$SETTINGS" "$WORK/settings.before-list.json"
cp -p "$ENVF" "$WORK/env.before-list"
run "$REPO/scripts/install.sh" --update --list "$NEWLIST" --bin "$REPO/crates/skv-rs/target/release/skv-rs" >"$WORK/update-list.log" 2>&1
verdict $? "update --list: exit code 0" "$LIST0 to $NEWLIST" "see $WORK/update-list.log"
check "update --list: the configuration file has the new list mode" grep -qx "KUMODESU_LIST=\"$NEWLIST\"" "$ENVF"
check "update --list: the other lines did not change" same_lines "$ENVF" "$WORK/env.before-list" '^KUMODESU_LIST='
check "update --list: settings file not changed" cmp -s "$SETTINGS" "$WORK/settings.before-list.json"
run "$DATA/bin/kumodesu" apply --dry-run >"$WORK/apply-list-dry.txt" 2>&1
check "update --list: the dry run of apply changes nothing" cmp -s "$SETTINGS" "$WORK/settings.before-list.json"
run "$DATA/bin/kumodesu" apply >"$WORK/apply-list.txt" 2>&1
verdict $? "update --list: apply, exit code 0" "" "see $WORK/apply-list.txt"
if [ "$NEWLIST" = names ]; then
  check "update --list: apply gives each core skill that can change the value name-only" named_ok
  check "update --list: the dry run named the change" grep -q "show only the name in the native list" "$WORK/apply-list-dry.txt"
else
  check "update --list: apply removes the name-only entries of Kumodesu" no_named
  check "update --list: the dry run named the change" grep -q "remove the old entry" "$WORK/apply-list-dry.txt"
fi
jq -e --slurpfile o "$WORK/settings.before-list.json" '
  (del(.skillOverrides)) == ($o[0] | del(.skillOverrides))' "$SETTINGS" >/dev/null 2>&1
verdict $? "update --list: apply changed only skillOverrides"
run "$DATA/bin/kumodesu" apply >"$WORK/apply-list2.txt" 2>&1
check "update --list: a second apply changes nothing" grep -q "agrees with the index" "$WORK/apply-list2.txt"
run "$REPO/scripts/install.sh" --update --list "$LIST0" --bin "$REPO/crates/skv-rs/target/release/skv-rs" >>"$WORK/update-list.log" 2>&1
run "$DATA/bin/kumodesu" apply >>"$WORK/apply-list.txt" 2>&1
check "update --list: the change back gives the same settings" diff <(sorted_json "$SETTINGS") <(sorted_json "$WORK/settings.before-list.json")
check "update --list: the change back gives the same configuration lines" same_lines "$ENVF" "$WORK/env.before-list"

# 4e. The load log. A load after a hint is counted, and the next prompt of that session does
#     not hint the loaded skill again. An install with no load log hook gets it from "apply".
LOAD_SESSION=kumodesu-test-load
load_hint() {
  jq -cn --arg s $LOAD_SESSION '{session_id: $s, hook_event_name: "UserPromptSubmit", prompt: "make a powerpoint slide deck for the team meeting"}' |
    run sh -c "$HOOK hook-prompt" | jq -r '.hookSpecificOutput.additionalContext // ""'
}
load_call() { run sh -c "$HOOK log-load"; }
load_hint >"$WORK/load-hint1.txt"
read -r LOAD_SKILL LOAD_HOW < <(sed -n 's/^- \([a-z0-9-]*\):.* Load: \(.*\)$/\1 \2/p' "$WORK/load-hint1.txt" | head -1)
check "load log: the test prompt gets a sure skill" test -n "$LOAD_SKILL"
case $LOAD_HOW in
  Read\ *) LOAD_JSON=$(jq -cn --arg s $LOAD_SESSION --arg p "${LOAD_HOW#Read }" '{session_id: $s, hook_event_name: "PostToolUse", tool_name: "Read", tool_input: {file_path: $p}}') ;;
  *) LOAD_JSON=$(jq -cn --arg s $LOAD_SESSION --arg n "$LOAD_SKILL" '{session_id: $s, hook_event_name: "PostToolUse", tool_name: "Skill", tool_input: {skill: $n}}') ;;
esac
jq -cn --arg s $LOAD_SESSION '{session_id: $s, hook_event_name: "PostToolUse", tool_name: "Read", tool_input: {file_path: "/tmp/not-a-skill.txt"}}' | load_call >"$WORK/load-other.out" 2>&1
printf '%s' "$LOAD_JSON" | load_call >"$WORK/load.out" 2>&1
check "load log: the hook prints nothing" test ! -s "$WORK/load.out" -a ! -s "$WORK/load-other.out"
run "$DATA/bin/kumodesu" usage >"$WORK/usage.txt" 2>"$WORK/usage.err"
check "usage: the loaded skill has 1 load, and it came after a hint" grep -qP "^$LOAD_SKILL\t\d+\t\d+\t1\t1\$" "$WORK/usage.txt"
check "usage: a Read call for a different file is not a load" test "$(awk -F'\t' 'NR > 1 {n += $4} END {print n + 0}' "$WORK/usage.txt")" = 1
load_hint >"$WORK/load-hint2.txt"
check "repeat filter: the next hint of the session does not show the loaded skill" absent "^- $LOAD_SKILL:" "$WORK/load-hint2.txt"
# An install from before the load log hook: remove the entry, then "apply" adds it again.
cp -p "$SETTINGS" "$WORK/settings.before-hook.json"
jq --arg c "$HOOK log-load" '.hooks.PostToolUse |= map(select([.hooks[].command] | index($c) | not))' "$WORK/settings.before-hook.json" >"$SETTINGS"
run "$DATA/bin/kumodesu" status >"$WORK/status-nohook.txt" 2>&1
check "status: reports the missing load log hook" grep -q "load log: the settings file has no load log hook" "$WORK/status-nohook.txt"
sleep 1 # the name of the backup has the time in seconds
run "$DATA/bin/kumodesu" apply >"$WORK/apply-hook.txt" 2>&1
check "apply: adds the load log hook" grep -qx "add the load log hook (PostToolUse, Skill and Read)" "$WORK/apply-hook.txt"
check "apply: the settings file is again the file from after the install, byte for byte" cmp -s "$SETTINGS" "$WORK/settings.before-hook.json"
run "$DATA/bin/kumodesu" status >"$WORK/status-hook.txt" 2>&1
check "status: no report after the apply" absent "load log:" "$WORK/status-hook.txt"

# 5. Time of the hook on 20 prompts, with the daemon. One warm call first.
hook_call "open the file" "$WORK/out.warm" >/dev/null
: >"$WORK/latency.tsv"
n=0
bad=0
while IFS= read -r prompt; do
  [ -n "$prompt" ] || continue
  n=$((n + 1))
  read -r ms rc < <(hook_call "$prompt" "$WORK/out.$n")
  valid_out "$WORK/out.$n" && [ "$rc" = 0 ] || bad=$((bad + 1))
  hints=$(jq -r '.hookSpecificOutput.additionalContext // "" | [scan("(?m)^- ([a-z0-9-]+):")[0]] | join(",")' "$WORK/out.$n" 2>/dev/null)
  printf '%s\t%s\t%s\t%s\n' "$ms" "$rc" "${hints:-none}" "$prompt" >>"$WORK/latency.tsv"
done <"$PROMPTS"
P50=$(cut -f1 "$WORK/latency.tsv" | sort -n | sed -n "$(((n + 1) / 2))p")
P95=$(cut -f1 "$WORK/latency.tsv" | sort -n | sed -n "$(((n * 95 + 99) / 100))p")
MAX=$(cut -f1 "$WORK/latency.tsv" | sort -n | tail -1)
WITH_HINT=$(awk -F'\t' '$3 != "none"' "$WORK/latency.tsv" | wc -l)
if [ "$n" -eq 20 ] && [ "$bad" -eq 0 ]; then
  pass "latency: 20 prompts, each with exit code 0 and valid output" "$WITH_HINT with a hint"
else
  fail "latency: 20 prompts, each with exit code 0 and valid output" "n=$n bad=$bad"
fi
if [ "${P95:-9999}" -lt 150 ]; then
  pass "latency: p95 is less than 150 ms" "p50 $P50 ms, p95 $P95 ms, max $MAX ms"
else
  fail "latency: p95 is less than 150 ms" "p50 $P50 p95 $P95 max $MAX"
fi
check "latency: the hook log has the calls" test "$(wc -l <"$STATE/hook.jsonl")" -ge 20
if [ "$ARM" != R2 ]; then
  VIA=$(tail -n 20 "$STATE/hook.jsonl" | jq -r .via | sort | uniq -c | tr -s ' \n' ' ')
  if [ "$(tail -n 20 "$STATE/hook.jsonl" | jq -r .via | grep -c daemon)" -eq 20 ]; then
    pass "latency: the daemon answered each call" "$VIA"
  else
    fail "latency: the daemon answered each call" "$VIA"
  fi
fi

# 6. Fail open. A stopped daemon, a hung daemon, the off switch, no index, no binary.
FO=""
if [ "$ARM" != R2 ]; then
  run "$WORK/bin/systemctl-stub" stop kumodesu.service
  sleep 0.3
  okc=0
  for p in "make a powerpoint deck for the team" "do a security audit of this code" "fix the typo in the readme file"; do
    read -r ms rc < <(hook_call "$p" "$WORK/out.stopped")
    [ "$rc" = 0 ] && valid_out "$WORK/out.stopped" && okc=$((okc + 1))
    # Keep the output of the first prompt. That prompt names PowerPoint.
    [ -e "$WORK/out.stopped.1" ] || cp "$WORK/out.stopped" "$WORK/out.stopped.1"
    FO="$FO $ms"
  done
  if [ $okc -eq 3 ]; then
    pass "fail open: daemon stopped, the prompt continues" "exit code 0 for 3 of 3, times in ms:$FO, the hook searched in its own process"
  else
    fail "fail open: daemon stopped, the prompt continues" "$okc of 3"
  fi
  check "fail open: daemon stopped, the hint is still correct" grep -q pptx "$WORK/out.stopped.1"
  # a daemon that accepts the connection and does not answer
  rm -f "$WORK/run/kumodesu.sock"
  python3 -c "import socket,sys,time; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); s.listen(8); time.sleep(20)" "$WORK/run/kumodesu.sock" &
  HUNG=$!
  sleep 0.3
  read -r ms rc < <(hook_call "make a powerpoint deck for the team" "$WORK/out.hung")
  kill $HUNG 2>/dev/null
  rm -f "$WORK/run/kumodesu.sock"
  if [ "$rc" = 0 ] && valid_out "$WORK/out.hung" && [ "$ms" -lt 5000 ]; then
    pass "fail open: daemon does not answer, the prompt continues" "$ms ms (limit of the hook entry: 10 s)"
  else
    fail "fail open: daemon does not answer, the prompt continues" "$ms ms rc $rc"
  fi
  HUNG_MS=$ms
fi
# a sender that does not close the hook input: the hook stops at its deadline, with no output
mkfifo "$WORK/slow.in"
sleep 8 >"$WORK/slow.in" &
SLOW=$!
t0=${EPOCHREALTIME/./}
run sh -c "$HOOK hook-prompt" <"$WORK/slow.in" >"$WORK/out.slow" 2>/dev/null
rc=$?
t1=${EPOCHREALTIME/./}
kill $SLOW 2>/dev/null
ms=$(((t1 - t0) / 1000))
if [ "$rc" = 0 ] && [ ! -s "$WORK/out.slow" ] && [ "$ms" -lt 5000 ] &&
  [ "$(tail -n 1 "$STATE/hook.jsonl" | jq -r .event)" = deadline ]; then
  pass "fail open: the hook input does not end, the hook stops at its deadline" "$ms ms with the deadline of 3000 ms from the env file, the log has the event"
else
  fail "fail open: the hook input does not end, the hook stops at its deadline" "$ms ms rc $rc"
fi
run "$DATA/bin/kumodesu" off >/dev/null
read -r ms rc < <(hook_call "make a powerpoint deck for the team" "$WORK/out.off")
if [ "$rc" = 0 ] && [ ! -s "$WORK/out.off" ]; then
  pass "fail open: off switch, no hint and exit code 0" "$ms ms"
else
  fail "fail open: off switch, no hint and exit code 0"
fi
run "$DATA/bin/kumodesu" on >/dev/null
mv "$DATA/index/skills.sqlite" "$DATA/index/skills.sqlite.away"
read -r ms rc < <(hook_call "make a powerpoint deck for the team" "$WORK/out.nodb")
if [ "$rc" = 0 ] && valid_out "$WORK/out.nodb"; then
  pass "fail open: no index file, exit code 0" "$ms ms"
else
  fail "fail open: no index file, exit code 0" "rc $rc"
fi
rm -f "$DATA/index/skills.sqlite" "$DATA/index/skills.sqlite-wal" "$DATA/index/skills.sqlite-shm"
mv "$DATA/index/skills.sqlite.away" "$DATA/index/skills.sqlite"
mv "$DATA/bin/skv-rs" "$DATA/bin/skv-rs.away"
read -r ms rc < <(hook_call "make a powerpoint deck for the team" "$WORK/out.nobin")
if [ "$rc" = 0 ] && [ ! -s "$WORK/out.nobin" ]; then
  pass "fail open: no binary, exit code 0" "$ms ms"
else
  fail "fail open: no binary, exit code 0" "rc $rc"
fi
mv "$DATA/bin/skv-rs.away" "$DATA/bin/skv-rs"
printf '%s' '{"prompt":"make a powerpoint deck for the team"}' | env -i HOME="$WORK/nohome" PATH="$PATH" "$HOOK" hook-prompt >"$WORK/out.noenv" 2>&1
rc=$?
if [ $rc -eq 0 ] && [ ! -s "$WORK/out.noenv" ]; then
  pass "fail open: no configuration file, exit code 0" ""
else
  fail "fail open: no configuration file, exit code 0" "rc $rc"
fi
if [ "$ARM" != R2 ]; then run "$WORK/bin/systemctl-stub" start kumodesu.service; fi

if [ $KEEP = 1 ]; then
  echo "kept: the install in $COPY is active. Configuration: $COPY/.config/kumodesu/env"
  echo "remove it with: HOME=$COPY KUMODESU_TEST_DIR=$WORK KUMODESU_SYSTEMCTL=$WORK/bin/systemctl-stub $DATA/bin/kumodesu-uninstall"
  exit "$FAILS"
fi

# 7. The uninstall, with no change to the settings file after the install.
cp -p "$SETTINGS" "$WORK/settings.installed.json"
run "$DATA/bin/kumodesu-uninstall" >"$WORK/uninstall.log" 2>&1
rc=$?
if [ $rc -eq 0 ]; then
  pass "uninstall: exit code 0" ""
else
  fail "uninstall: exit code 0" "exit $rc"
fi
if cmp -s "$SETTINGS" "$WORK/settings.original.json"; then
  pass "uninstall: settings file is equal to the old file, byte for byte" "sha256 $(sha256sum "$SETTINGS" | cut -c1-16)"
else
  fail "uninstall: settings file is equal to the old file, byte for byte"
fi
check "uninstall: same file mode" test "$(stat -c %a "$SETTINGS")" = "$(stat -c %a "$WORK/settings.original.json")"
check "uninstall: data folder removed" test ! -e "$DATA"
check "uninstall: configuration folder removed" test ! -e "$COPY/.config/kumodesu"
check "uninstall: service file removed" test ! -e "$UNIT"
check "uninstall: timer file and its service file removed" test ! -e "$OPT_TIMER" -a ! -e "${OPT_TIMER%.timer}.service"
check "uninstall: daemon stopped" test ! -e "$WORK/daemon.pid"
check "uninstall: socket removed" test ! -e "$WORK/run/kumodesu.sock"
check "uninstall: logs and backups stay" test -s "$STATE/hook.jsonl"
check "uninstall: a second uninstall makes no change" run "$REPO/scripts/uninstall.sh"

# 8. The uninstall after a change to the settings file by the user.
run "$REPO/scripts/install.sh" --arm "$ARM" --manual skip --bin "$REPO/crates/skv-rs/target/release/skv-rs" >"$WORK/install2.log" 2>&1
rc=$?
if [ $rc -eq 0 ]; then
  pass "install again: exit code 0" "with --manual skip"
else
  fail "install again: exit code 0" "exit $rc"
fi
check "manual skills: mode skip does not index the skill" test "$(src_state kumodesu-test-manual)" = manual-skip
hook_call "drain the plonkwater tank of the test bench" "$WORK/out.manual-skip" >/dev/null
check "manual skills: mode skip gives no hint for the skill" absent kumodesu-test-manual "$WORK/out.manual-skip"
# A new skill and "kumodesu apply" before the change by the user. The uninstall must remove
# the entry that apply wrote, and it must keep the entries of the user.
test_skill kumodesu-test-new "Polish the grumbit lens of the test bench. Use when the user asks for a grumbit polish."
run "$DATA/bin/kumodesu" apply >"$WORK/apply2.txt" 2>&1
check "install again: apply wrote the entry for a new skill" jq -e '.skillOverrides["kumodesu-test-new"] == "user-invocable-only"' "$SETTINGS"
jq '.kumodesuTestKey = "a change by the user after the install"' "$SETTINGS" >"$WORK/tmp.json" && cp "$WORK/tmp.json" "$SETTINGS"
run "$REPO/scripts/uninstall.sh" >"$WORK/uninstall2.log" 2>&1
rc=$?
if [ $rc -eq 0 ]; then
  pass "uninstall after a user change: exit code 0" ""
else
  fail "uninstall after a user change: exit code 0" "exit $rc"
fi
jq -e --slurpfile o "$WORK/settings.original.json" '
  . == ($o[0] + {kumodesuTestKey: "a change by the user after the install"})' "$SETTINGS" >/dev/null 2>&1
verdict $? "uninstall after a user change: only the Kumodesu entries are removed"
check "uninstall after a user change: data folder removed" test ! -e "$DATA"

# 9. The live setup did not change.
if [ "$(sha256sum "$LIVE_SETTINGS" | cut -d' ' -f1)" = "$LIVE_SHA" ]; then
  pass "live setup: settings file not changed" "sha256 ${LIVE_SHA:0:16}"
else
  fail "live setup: settings file not changed"
fi
check "live setup: the Kumodesu files did not change (or there are none)" test "$(live_state)" = "$LIVE_STATE"

jq -s --arg arm "$ARM" --arg at "$(date -Is)" --argjson p50 "${P50:-0}" --argjson p95 "${P95:-0}" \
  --argjson max "${MAX:-0}" --argjson skills "${SKILLS:-0}" --argjson hidden "${HIDDEN:-0}" \
  --argjson rss "${RSS:-0}" --argjson install_s "${INSTALL_S:-0}" --arg stopped "${FO# }" \
  --argjson hung "${HUNG_MS:-0}" --argjson with_hint "${WITH_HINT:-0}" \
  --arg load "$(cut -d' ' -f1-3 /proc/loadavg)" --arg commit "$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null)" '
  {arm: $arm, at: $at, commit: $commit, load_average: $load, skills: $skills, hidden_from_list: $hidden,
   install_seconds: $install_s, daemon_rss_mb: $rss,
   latency_ms: {prompts: 20, p50: $p50, p95: $p95, max: $max, with_hint: $with_hint},
   fail_open_ms: {daemon_stopped: $stopped, daemon_hung: $hung},
   checks: ., passed: (map(select(.ok)) | length), failed: (map(select(.ok | not)) | length)}' "$RESULTS" >"$WORK/evidence.json"
echo
echo "arm $ARM: $(jq .passed "$WORK/evidence.json") passed, $FAILS failed. p50 ${P50:-?} ms, p95 ${P95:-?} ms. Evidence: $WORK/evidence.json"
[ $FAILS -eq 0 ]
