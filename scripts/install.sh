#!/usr/bin/env bash
# Install Kumodesu into the Claude Code setup of this user. One command, no sudo.
#
#   scripts/install.sh [--arm R7|R7L|R7S|R6|R3|R2|R1] [--list keep|core|names|none] [--core FILE]
#                      [--manual hint|skip] [--plugins-off KEY,KEY] [--threads N] [--bin FILE]
#                      [--dry-run] [--optimize-timer]
#   scripts/install.sh --update [--arm ARM] [--list MODE] [--bin FILE] [--optimize-timer]
#   scripts/install.sh --policy [--arm ARM] [--list MODE]
#
# The script changes only files below $HOME. It changes ~/.claude/settings.json last, after a
# backup and after the hook answered a test prompt. scripts/uninstall.sh reverses each step.
# docs/07-install-plan.md lists each change.
#
# --arm sets the hint policy of the hook. The default is R7, the arm that docs/13-eval-fixes.md
# recommends: the highest recall. R7L and R7S give fewer incorrect skill loads and a lower
# recall (docs/13-eval-fixes.md, section 3). R1, R2, R3 and R6 are the older arms of
# docs/06-e2e-ab.md.
# --list sets the native skill list. keep: no change. none: each personal skill and each synced
# skill goes out of the list. core: the skills of the core file stay in the list. names: the
# skills of the core file stay in the list with the name only (no description), thus the Skill
# tool can load them and the list uses almost no tokens. Each arm has a default for --list.
# --manual says what to do with a skill that has "disable-model-invocation: true": hint (the
# default) shows it in hints, skip does not index it.
#
# --policy prints the hint policy lines and the list mode of an arm. It changes nothing.
#
# --update puts the program, the scripts and the data of this repository into an install that
# exists. It does not change the settings file. It changes the configuration file only when
# you give --arm or --list: then the hint policy lines or the list mode line change, and the
# file from before the update stays as env.prev. After a change of the list mode,
# "kumodesu apply" writes the new list entries to the settings file. The program from before
# the update stays as skv-rs.prev.
# --optimize-timer adds a timer that does "kumodesu optimize" one time each week. The optimizer
# calls a model (docs/12-description-optimizer.md). Without this flag there is no timer.
#
# Variables for tests: KUMODESU_SYSTEMCTL (default "systemctl --user"), KUMODESU_SOCK,
# KUMODESU_MODEL_SRC, KUMODESU_ENV.
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# The recommended arm. docs/13-eval-fixes.md has the test that selected it. The README, the
# install plan and scripts/test-install.sh use the same name.
DEFAULT_ARM=R7
ARM=""
MANUAL=hint
LIST=""
CORE="$REPO/scripts/core-skills.txt"
PLUGINS_OFF=""
THREADS=2
BIN=""
DRY=0
UPDATE=0
SHOW_POLICY=0
OPT_TIMER=0

while [ $# -gt 0 ]; do
  case $1 in
    --arm)
      ARM=$2
      shift 2
      ;;
    --list)
      LIST=$2
      shift 2
      ;;
    --core)
      CORE=$2
      shift 2
      ;;
    --manual)
      MANUAL=$2
      shift 2
      ;;
    --plugins-off)
      PLUGINS_OFF=$2
      shift 2
      ;;
    --threads)
      THREADS=$2
      shift 2
      ;;
    --bin)
      BIN=$2
      shift 2
      ;;
    --dry-run)
      DRY=1
      shift
      ;;
    --update)
      UPDATE=1
      shift
      ;;
    --policy)
      SHOW_POLICY=1
      shift
      ;;
    --optimize-timer)
      OPT_TIMER=1
      shift
      ;;
    -h | --help)
      sed -n '2,27p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "install: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

# The arms of the end-to-end tests (docs/06-e2e-ab.md and docs/13-eval-fixes.md). Each arm
# sets the hint policy of the hook and the default for the native skill list.
ARM_GIVEN=$ARM
ARM=${ARM:-$DEFAULT_ARM}
GRAY_TEXT=strict
GRAY_DESC=""
SURE_MAX=""
GRAY_ALONE=""
GRAY_ALONE_TEXT=""
GRAY_LEAD=""
HINT_BUDGET=""
DAEMON=1
case $ARM in
  R1)
    MODE=parts
    THRESHOLD=0.6
    GRAY=0.15
    ARM_LIST=none
    ;;
  R2)
    MODE=bm25
    THRESHOLD=0.3
    GRAY=""
    DAEMON=0
    ARM_LIST=none
    ;;
  R3)
    MODE=parts
    THRESHOLD=0.6
    GRAY=0.15
    ARM_LIST=core
    ;;
  R6)
    MODE=parts
    THRESHOLD=0.4
    GRAY=0.1
    GRAY_TEXT=open
    ARM_LIST=none
    ;;
  R7)
    # The hint policy of R6. The core skills stay in the native list with the name only.
    MODE=parts
    THRESHOLD=0.4
    GRAY=0.1
    GRAY_TEXT=open
    ARM_LIST=names
    ;;
  R7L)
    # R7 with fewer hints: the lead rule, 3 sure skills at most and a hint budget. A weak
    # possible skill with no sure skill gets the strict text.
    MODE=parts
    THRESHOLD=0.4
    GRAY=0.1
    GRAY_TEXT=open
    GRAY_ALONE_TEXT=mixed
    SURE_MAX=3
    GRAY_LEAD=1
    HINT_BUDGET=1200
    ARM_LIST=names
    ;;
  R7S)
    # R7L with the strict text for a possible skill beside a sure skill.
    MODE=parts
    THRESHOLD=0.4
    GRAY=0.1
    GRAY_TEXT=mixed
    SURE_MAX=3
    GRAY_LEAD=1
    HINT_BUDGET=1200
    ARM_LIST=names
    ;;
  *)
    echo "install: --arm must be R7, R7L, R7S, R6, R3, R2 or R1" >&2
    exit 2
    ;;
esac
LIST_GIVEN=$LIST
LIST=${LIST:-$ARM_LIST}
case $LIST in keep | core | names | none) ;; *)
  echo "install: --list must be keep, core, names or none" >&2
  exit 2
  ;;
esac
case $MANUAL in hint | skip) ;; *)
  echo "install: --manual must be hint or skip" >&2
  exit 2
  ;;
esac

# The hint policy lines of the configuration file. A line is there only when the arm sets a
# value that is not the default of the program.
policy_lines() {
  echo "SKV_MODE=\"$MODE\""
  echo "SKV_THRESHOLD=\"$THRESHOLD\""
  [ -z "$GRAY" ] || echo "SKV_GRAY=\"$GRAY\""
  [ "$GRAY_TEXT" = strict ] || echo "SKV_GRAY_TEXT=\"$GRAY_TEXT\""
  [ -z "$GRAY_DESC" ] || echo "SKV_GRAY_DESC=\"$GRAY_DESC\""
  [ -z "$SURE_MAX" ] || echo "SKV_SURE_MAX=\"$SURE_MAX\""
  [ -z "$GRAY_ALONE" ] || echo "SKV_GRAY_ALONE=\"$GRAY_ALONE\""
  [ -z "$GRAY_ALONE_TEXT" ] || echo "SKV_GRAY_ALONE_TEXT=\"$GRAY_ALONE_TEXT\""
  [ -z "$GRAY_LEAD" ] || echo "SKV_GRAY_LEAD=\"$GRAY_LEAD\""
  [ -z "$HINT_BUDGET" ] || echo "SKV_HINT_BUDGET=\"$HINT_BUDGET\""
  echo "KUMODESU_ARM=\"$ARM\""
}
# The note that each session gets at its start. The text is the text of the tested arms.
write_session_note() { # needs COUNT, the number of skills in the index
  local where
  case $LIST in
    none) where="they are not in the skill list" ;;
    core | names) where="only the core skills are in the skill list" ;;
    keep) where="the skill list does not show all of them" ;;
  esac
  echo "Skill Vault: $COUNT skills are installed, but $where. A hook shows the skills that fit each prompt. To load a skill: read its SKILL.md file with the Read tool, or use the Skill tool when the hook says so."
}
if [ "$SHOW_POLICY" = 1 ]; then
  policy_lines
  echo "LIST=\"$LIST\""
  exit 0
fi

DATA="$HOME/.local/share/kumodesu"
CONF="$HOME/.config/kumodesu"
STATE="$HOME/.local/state/kumodesu"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/kumodesu.service"
OPT_TIMER_UNIT="$UNIT_DIR/kumodesu-optimize.timer"
SETTINGS="$HOME/.claude/settings.json"
ENV_FILE=${KUMODESU_ENV:-$CONF/env}
SOCK=${KUMODESU_SOCK:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/kumodesu.sock}
MODEL_SRC=${KUMODESU_MODEL_SRC:-$HOME/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx}
read -r -a SYSTEMCTL <<<"${KUMODESU_SYSTEMCTL:-systemctl --user}"
HOOK="$DATA/bin/kumodesu-hook"
MANIFEST="$STATE/manifest.json"
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP="$STATE/backup/settings.json.$STAMP"

say() { printf 'install: %s\n' "$*"; }
die() {
  printf 'install: %s\n' "$*" >&2
  exit 1
}

# Build the release binary if the user gave none.
build_program() {
  if [ -z "$BIN" ]; then
    say "build of skv-rs (release)"
    (cd "$REPO/crates/skv-rs" && nice -n 10 cargo build --release --locked -j 3)
    BIN="$REPO/crates/skv-rs/target/release/skv-rs"
  fi
}

# Copy the program, the scripts and the index data, so that the install does not depend on the
# repository.
copy_program() {
  install -m 755 "$BIN" "$DATA/bin/skv-rs"
  install -m 755 "$REPO/scripts/kumodesu-hook" "$HOOK"
  install -m 755 "$REPO/scripts/kumodesu" "$DATA/bin/kumodesu"
  install -m 755 "$REPO/scripts/uninstall.sh" "$DATA/bin/kumodesu-uninstall"
  mkdir -p "$DATA/data/examples" "$DATA/data/optimize"
  install -m 644 "$REPO"/prototype/data/examples/*.json "$DATA/data/examples/"
  install -m 644 "$REPO/prototype/data/domains.json" "$REPO/prototype/data/calibration-minilm.json" "$DATA/data/"
  install -m 644 "$REPO"/prototype/data/optimize/*.txt "$DATA/data/optimize/"
}

# A test prompt through the hook, as Claude Code sends it.
probe_hook() { # probe_hook DAEMON(0|1)
  local probe ok err
  probe='{"session_id":"kumodesu-install-check","hook_event_name":"UserPromptSubmit","prompt":"make a powerpoint slide deck for the team meeting"}'
  ok=0
  err=""
  for _ in $(seq 1 40); do
    err=$(printf '%s' "$probe" | SKV_TIMING=1 KUMODESU_ENV="$ENV_FILE" "$HOOK" hook-prompt 2>&1 >"$STATE/probe.out") || true
    if grep -q pptx "$STATE/probe.out"; then
      if [ "$1" = 0 ] || printf '%s' "$err" | grep -q 'via daemon'; then
        ok=1
        break
      fi
    fi
    sleep 0.25
  done
  [ $ok = 1 ] || die "the hook did not answer the test prompt (last message: $err)."
  say "the hook answered the test prompt: $err"
}

# The timer for the optimizer. The service gets the PATH of this shell, because the optimizer
# starts the model command (default: claude) and a user service has a short PATH.
make_optimize_timer() {
  KUMODESU_ENV="$ENV_FILE" "$DATA/bin/kumodesu" optimize timer on || die "the timer for the optimizer did not start."
  say "timer for the optimizer: $OPT_TIMER_UNIT (one time each week). Stop it with: kumodesu optimize timer off"
}

# 1. Conditions that must be true before a change.
case $HOME in *[[:space:]]*) die "the HOME path has a space. The service file cannot use it." ;; esac
case $PATH in *[[:space:]]*) [ $OPT_TIMER = 0 ] || die "the PATH has a space. The timer service cannot use it." ;; esac
command -v jq >/dev/null || die "jq is not installed."
if [ -z "$BIN" ]; then command -v cargo >/dev/null || die "cargo is not installed. Give --bin FILE."; fi

# The update of an install that exists. The settings file and the configuration file stay.
if [ $UPDATE = 1 ]; then
  [ "$(jq -r '.stage' "$MANIFEST" 2>/dev/null)" = complete ] || die "no complete install ($MANIFEST). Do scripts/install.sh with no --update."
  [ -r "$ENV_FILE" ] || die "$ENV_FILE does not exist."
  if [ $DRY = 1 ]; then
    say "dry run. The update makes these changes:"
    say "  new files in $DATA/bin and $DATA/data (the program from before stays as skv-rs.prev)"
    [ -e "$UNIT" ] && say "  service: restart of kumodesu.service"
    [ $OPT_TIMER = 1 ] && say "  timer: $OPT_TIMER_UNIT (enable and start)"
    [ -z "$ARM_GIVEN" ] || say "  $ENV_FILE: the hint policy lines change to arm $ARM (the old file stays as env.prev)"
    [ -z "$LIST_GIVEN" ] || say "  $ENV_FILE: the list mode changes to '$LIST' (the old file stays as env.prev). Then 'kumodesu apply' writes the list entries to the settings file."
    if [ -n "$ARM_GIVEN$LIST_GIVEN" ]; then
      say "  no change to $SETTINGS"
    else
      say "  no change to $SETTINGS and $ENV_FILE"
    fi
    exit 0
  fi
  if [ -n "$LIST_GIVEN" ]; then
    case $LIST in core | names) [ -f "$CORE" ] || die "the core file $CORE does not exist." ;; esac
  fi
  if [ -n "$ARM_GIVEN" ]; then
    HAD_DAEMON=0
    [ ! -e "$UNIT" ] || HAD_DAEMON=1
    [ "$HAD_DAEMON" = "$DAEMON" ] || die "arm $ARM needs a different service setup. Do the uninstall, then a new install."
  fi
  LOG="$STATE/install.log"
  exec > >(tee -a "$LOG") 2>&1
  say "start of update $STAMP: repo $REPO"
  build_program
  cp -p "$DATA/bin/skv-rs" "$DATA/bin/skv-rs.prev"
  copy_program
  [ -z "$ARM_GIVEN$LIST_GIVEN" ] || cp -p "$ENV_FILE" "$ENV_FILE.prev"
  if [ -n "$LIST_GIVEN" ]; then
    # Only the list mode line changes. The settings file changes later, with "kumodesu apply".
    TMP=$(mktemp "$ENV_FILE.XXXXXX")
    {
      grep -v '^KUMODESU_LIST=' "$ENV_FILE"
      echo "KUMODESU_LIST=\"$LIST\""
    } >"$TMP"
    chmod --reference="$ENV_FILE.prev" "$TMP"
    mv "$TMP" "$ENV_FILE"
    case $LIST in core | names) install -m 644 "$CORE" "$DATA/data/core-skills.txt" ;; esac
    say "list mode: $LIST. The configuration file from before the update is $ENV_FILE.prev."
  fi
  if [ -n "$ARM_GIVEN" ]; then
    # Only the hint policy lines change. The list mode and each other line stay.
    TMP=$(mktemp "$ENV_FILE.XXXXXX")
    {
      grep -Ev '^(SKV_MODE|SKV_THRESHOLD|SKV_GRAY|SKV_GRAY_TEXT|SKV_GRAY_DESC|SKV_SURE_MAX|SKV_GRAY_MAX|SKV_GRAY_ALONE|SKV_GRAY_ALONE_TEXT|SKV_GRAY_LEAD|SKV_HINT_BUDGET|KUMODESU_ARM)=' "$ENV_FILE"
      policy_lines
    } >"$TMP"
    chmod --reference="$ENV_FILE.prev" "$TMP"
    mv "$TMP" "$ENV_FILE"
    say "hint policy: arm $ARM. The configuration file from before the update is $ENV_FILE.prev."
  fi
  HAS_DAEMON=0
  if [ -e "$UNIT" ]; then
    HAS_DAEMON=1
    "${SYSTEMCTL[@]}" restart kumodesu.service
  fi
  KUMODESU_ENV="$ENV_FILE" "$DATA/bin/kumodesu" reindex
  if [ -n "$LIST_GIVEN" ]; then
    COUNT=$(jq '[.[] | select(.state == "indexed")] | length' "$DATA/sources.json")
    write_session_note >"$DATA/session.txt"
  fi
  probe_hook $HAS_DAEMON
  [ $OPT_TIMER = 0 ] || make_optimize_timer
  TMP=$(mktemp "$MANIFEST.XXXXXX")
  jq --arg at "$STAMP" --arg repo "$REPO" --argjson timer $OPT_TIMER --arg arm "$ARM_GIVEN" \
    --arg list "$LIST_GIVEN" \
    '.updated_at = $at | .updated_from = $repo | if $timer == 1 then .optimize_timer = true else . end
     | if $arm != "" then .arm = $arm else . end | if $list != "" then .list = $list else . end' "$MANIFEST" >"$TMP"
  mv "$TMP" "$MANIFEST"
  [ -z "$LIST_GIVEN" ] || say "The settings file did not change. Write the list entries: $DATA/bin/kumodesu apply --dry-run, then $DATA/bin/kumodesu apply."
  say "update complete. Go back: cp $DATA/bin/skv-rs.prev $DATA/bin/skv-rs, then restart kumodesu.service."
  exit 0
fi

[ -f "$SETTINGS" ] || die "$SETTINGS does not exist."
jq -e 'type == "object"' "$SETTINGS" >/dev/null || die "$SETTINGS is not a JSON object."
[ ! -e "$MANIFEST" ] || die "Kumodesu is installed ($MANIFEST exists). Do scripts/uninstall.sh first, or use --update."
[ -f "$MODEL_SRC/model.onnx" ] && [ -f "$MODEL_SRC/tokenizer.json" ] || die "no model in $MODEL_SRC."
case $LIST in core | names) [ -f "$CORE" ] || die "the core file $CORE does not exist." ;; esac

if [ $DRY = 1 ]; then
  say "dry run. The install makes these changes:"
  say "  folders: $DATA, $CONF, $STATE"
  [ $DAEMON = 1 ] && say "  service: $UNIT (enable and start)"
  [ $OPT_TIMER = 1 ] && say "  timer: $OPT_TIMER_UNIT (enable and start)"
  say "  $SETTINGS: 1 SessionStart hook, 1 UserPromptSubmit hook, 1 PostToolUse hook (Skill and Read), list mode '$LIST'"
  [ -n "$PLUGINS_OFF" ] && say "  plugins set to off: $PLUGINS_OFF"
  say "  arm $ARM: mode $MODE, confidence $THRESHOLD, gray ${GRAY:-none} (text $GRAY_TEXT)"
  exit 0
fi

mkdir -p "$DATA/bin" "$DATA/model" "$DATA/data" "$DATA/index" "$CONF" "$STATE/backup"
LOG="$STATE/install.log"
exec > >(tee -a "$LOG") 2>&1
say "start $STAMP: arm $ARM, list $LIST, repo $REPO"

# A failure after this line removes each part that the script made.
INSTALLED_OK=0
rollback() {
  if [ $INSTALLED_OK = 0 ]; then
    say "the install did not complete. Removing the parts."
    "$REPO/scripts/uninstall.sh" --partial || true
  fi
}
trap rollback EXIT
touch "$DATA/.kumodesu-install"
jq -n --arg stage partial --arg at "$STAMP" --arg repo "$REPO" '{stage: $stage, at: $at, repo: $repo}' >"$MANIFEST"

# 2. Build the release binary and copy it.
build_program

# 3. Copy the program, the embedding model and the index data, so that the install does not
#    depend on a cache folder or on the repository.
copy_program
install -m 644 "$MODEL_SRC/model.onnx" "$MODEL_SRC/tokenizer.json" "$DATA/model/"
case $LIST in core | names) install -m 644 "$CORE" "$DATA/data/core-skills.txt" ;; esac

# 4. The configuration file. The hook and the service read the same file.
{
  echo "# Kumodesu configuration. Made by scripts/install.sh on $STAMP (arm $ARM, list $LIST)."
  echo "SKV_BIN=\"$DATA/bin/skv-rs\""
  echo "SKV_DB=\"$DATA/index/skills.sqlite\""
  echo "SKV_MODEL_DIR=\"$DATA/model\""
  echo "SKV_SOCK=\"$SOCK\""
  policy_lines
  echo "SKV_CAL=\"weights\""
  echo "SKV_THREADS=\"$THREADS\""
  echo "SKV_REGISTERED=\"$DATA/registered.txt\""
  echo "SKV_SESSION=\"$DATA/session.txt\""
  echo "SKV_LOG=\"$STATE/hook.jsonl\""
  echo "SKV_DAEMON_TIMEOUT_MS=\"1000\""
  echo "SKV_HOOK_DEADLINE_MS=\"3000\""
  echo "KUMODESU_LIST=\"$LIST\""
  echo "KUMODESU_MANUAL=\"$MANUAL\""
} >"$ENV_FILE"

# 5. Find the live skill folders and build the index.
say "index build from the skill folders below $HOME"
KUMODESU_ENV="$ENV_FILE" "$DATA/bin/kumodesu" reindex
COUNT=$(jq '[.[] | select(.state == "indexed")] | length' "$DATA/sources.json")
KEPT=$(jq '[.[] | select(.user_override != null)] | length' "$DATA/sources.json")
[ "$KEPT" = 0 ] || say "$KEPT skills have your own skillOverrides entry. The install does not change these entries."
HIDDEN=$(jq '[.[] | select(. == "user-invocable-only")] | length' "$DATA/overrides.json")
NAMED=$(jq '[.[] | select(. == "name-only")] | length' "$DATA/overrides.json")

# 6. The note that each session gets at its start. The text is the text of the tested arms.
write_session_note >"$DATA/session.txt"

# 7. The service for the daemon. The BM25 arm (R2) has no daemon.
if [ $DAEMON = 1 ]; then
  mkdir -p "$UNIT_DIR"
  cat >"$UNIT" <<EOF
[Unit]
Description=Kumodesu skill router daemon (skv-rs serve)

[Service]
Type=simple
EnvironmentFile=$ENV_FILE
ExecStart=$DATA/bin/skv-rs serve
Restart=on-failure
RestartSec=2
Nice=10
MemoryHigh=300M
MemoryMax=500M
StandardOutput=append:$STATE/daemon.log
StandardError=append:$STATE/daemon.log

[Install]
WantedBy=default.target
EOF
  "${SYSTEMCTL[@]}" daemon-reload
  "${SYSTEMCTL[@]}" enable --now kumodesu.service
fi
[ $OPT_TIMER = 0 ] || make_optimize_timer

# 8. A test prompt through the hook, as Claude Code sends it. The settings file is not
#    changed until this passes.
probe_hook $DAEMON

# 9. The settings file: backup, then add the three hook entries and the list changes.
#    The PostToolUse hook writes a usage row when the model loads a skill. The repeat
#    filter and "kumodesu usage" read these rows.
cp -p "$SETTINGS" "$BACKUP"
chmod 600 "$BACKUP"
BEFORE=$(sha256sum "$SETTINGS" | cut -d' ' -f1)
OFF_JSON=$(jq -cn --arg s "$PLUGINS_OFF" '$s | split(",") | map(select(length > 0))')
TARGET=$(readlink -f "$SETTINGS")
TMP=$(mktemp "$TARGET.kumodesu.XXXXXX")
jq --arg prompt "$HOOK hook-prompt" --arg session "$HOOK hook-session" --arg load "$HOOK log-load" \
  --slurpfile ov "$DATA/overrides.json" --argjson off "$OFF_JSON" '
  .hooks.SessionStart = ((.hooks.SessionStart // []) + [{hooks: [{type: "command", command: $session, timeout: 5}]}])
  | .hooks.UserPromptSubmit = ((.hooks.UserPromptSubmit // []) + [{hooks: [{type: "command", command: $prompt, timeout: 10}]}])
  | .hooks.PostToolUse = ((.hooks.PostToolUse // []) + [{matcher: "Skill|Read", hooks: [{type: "command", command: $load, timeout: 5}]}])
  | if ($ov[0] | length) > 0 then .skillOverrides = ($ov[0] + (.skillOverrides // {})) else . end
  | reduce $off[] as $k (.; .enabledPlugins[$k] = false)
' "$SETTINGS" >"$TMP"
jq -e '.hooks.UserPromptSubmit | length > 0' "$TMP" >/dev/null || {
  rm -f "$TMP"
  die "the new settings file is not valid."
}
chmod --reference="$TARGET" "$TMP"
mv "$TMP" "$TARGET"
AFTER=$(sha256sum "$SETTINGS" | cut -d' ' -f1)

jq -n --arg at "$STAMP" --arg repo "$REPO" --arg arm "$ARM" --arg list "$LIST" \
  --arg backup "$BACKUP" --arg before "$BEFORE" --arg after "$AFTER" --arg settings "$SETTINGS" \
  --arg hook "$HOOK" --arg unit "$UNIT" --arg env "$ENV_FILE" --argjson daemon $DAEMON \
  --slurpfile ov "$DATA/overrides.json" --argjson off "$OFF_JSON" --argjson timer $OPT_TIMER \
  --arg systemctl "${SYSTEMCTL[*]}" '
  {stage: "complete", at: $at, repo: $repo, arm: $arm, list: $list, daemon: ($daemon == 1),
   settings: $settings, backup: $backup, sha256_before: $before, sha256_after: $after,
   hook: $hook, unit: $unit, env: $env, systemctl: $systemctl,
   overrides: $ov[0], plugins_off: $off, optimize_timer: ($timer == 1)}' >"$MANIFEST"
INSTALLED_OK=1

say "complete. $COUNT skills in the index, $HIDDEN skills hidden from the native list, $NAMED skills in the list with the name only."
say "backup of the settings file: $BACKUP"
say "status: $DATA/bin/kumodesu status"
say "off (no uninstall): $DATA/bin/kumodesu off"
say "remove: $DATA/bin/kumodesu-uninstall"
