#!/usr/bin/env bash
# One real Claude Code session through the installed Kumodesu hook entries.
#
#   scripts/test-session.sh WORK_DIR [--model haiku] [--settings FILE] [--env FILE]
#
# The test copies only the Kumodesu hook entries from the settings file into a new project
# folder. Then it starts one session there (claude -p, project settings only) with a prompt
# that needs the docx skill. PASS: the hook log has the prompt, and the model loads the
# SKILL.md file of docx. The session uses the Claude plan of the user (one short session).
# Defaults: the settings file and the configuration of the installed Kumodesu of $HOME.
set -uo pipefail

WORK=${1:?give a work folder}
shift
MODEL=haiku
SETTINGS="$HOME/.claude/settings.json"
ENV_FILE="$HOME/.config/kumodesu/env"
while [ $# -gt 0 ]; do
  case $1 in
    --model)
      MODEL=$2
      shift 2
      ;;
    --settings)
      SETTINGS=$2
      shift 2
      ;;
    --env)
      ENV_FILE=$2
      shift 2
      ;;
    *)
      echo "test-session: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done
CLAUDE=${CLAUDE_REAL:-$(command -v claude)}
PROJ="$WORK/project-$MODEL"
mkdir -p "$PROJ/.claude"
PROJ=$(cd "$PROJ" && pwd)

# Only the hook entries whose command is the Kumodesu hook.
jq '{hooks: (.hooks | with_entries(.value |= map(select(any(.hooks[]; (.command // "") | test("kumodesu-hook")))))
     | with_entries(select((.value | length) > 0)))}' "$SETTINGS" >"$PROJ/.claude/settings.json"
N=$(jq '[.hooks[][]] | length' "$PROJ/.claude/settings.json")
[ "$N" -ge 2 ] || {
  echo "FAIL  no Kumodesu hook entries in $SETTINGS"
  exit 1
}
# shellcheck source=/dev/null
LOG=$(. "$ENV_FILE" && echo "$SKV_LOG")
LINES_BEFORE=$(wc -l <"$LOG" 2>/dev/null || echo 0)

PROMPT='Turn these meeting notes into a Word document with headings and a table. Notes: Alice will send the budget on Friday. Bob will book the room. Do not make the file. Only say which skill or instruction file you loaded for this work, and give its path.'
OUT="$PROJ/session.jsonl"
(cd "$PROJ" && printf '%s' "$PROMPT" | KUMODESU_ENV="$ENV_FILE" timeout 240 "$CLAUDE" -p --model "$MODEL" \
  --setting-sources project --strict-mcp-config --output-format stream-json --verbose \
  --max-turns 4 --no-session-persistence --allowedTools Read Skill >"$OUT" 2>"$OUT.err")
RC=$?

SID=$(jq -r 'select(.type == "system" and .subtype == "init") | .session_id' "$OUT" | head -1)
LOADS=$(jq -r 'select(.type == "assistant") | .message.content[]? | select(.type == "tool_use")
  | (.input.file_path // .input.skill // "")' "$OUT" | tr '\n' ' ')
HINT=$(tail -n +"$((LINES_BEFORE + 1))" "$LOG" | jq -c --arg s "$SID" 'select(.session == $s) | {hints: [.hints[][0]], gray, ms, via}' | head -1)
FAILS=0
report() { # report EXIT_CODE NAME DETAIL
  if [ "$1" -eq 0 ]; then printf 'PASS  %s  %s\n' "$2" "$3"; else
    printf 'FAIL  %s  %s\n' "$2" "$3"
    FAILS=$((FAILS + 1))
  fi
}
[ $RC -eq 0 ]
report $? "session ($MODEL): exit code 0" "exit $RC"
[ -n "$HINT" ]
report $? "session ($MODEL): Claude Code started the hook for the prompt" "${HINT:-no log line for session $SID}"
printf '%s' "$HINT" | grep -q docx
report $? "session ($MODEL): the hook named docx" ""
printf '%s' "$LOADS" | grep -Eq 'docx/SKILL\.md|(^| )(anthropic-skills:)?docx( |$)'
report $? "session ($MODEL): the model loaded the docx skill" "loads: ${LOADS:-none}"
# The load log: the PostToolUse hook entry records the load, and "usage" counts it as a load
# after a hint. An install from before docs/13-eval-fixes.md has no such entry: kumodesu apply
# adds it.
if jq -e '.hooks.PostToolUse' "$PROJ/.claude/settings.json" >/dev/null; then
  # shellcheck source=/dev/null
  USAGE=$(. "$ENV_FILE" && "$SKV_BIN" usage --db "$SKV_DB" 2>/dev/null | grep -P '^docx\t' || true)
  printf '%s' "$USAGE" | awk -F'\t' '{ exit !($4 >= 1 && $5 >= 1) }' && [ -n "$USAGE" ]
  report $? "session ($MODEL): the load log has the docx load after the hint" "usage: ${USAGE:-no row}"
else
  echo "NOTE  no PostToolUse entry in $SETTINGS: the load log condition did not run (kumodesu apply adds the entry)"
fi
jq -r 'select(.type == "result") | "tokens: input \(.usage.input_tokens // 0), cache read \(.usage.cache_read_input_tokens // 0), output \(.usage.output_tokens // 0), turns \(.num_turns)"' "$OUT"
exit "$FAILS"
