#!/usr/bin/env bash
# Remove Kumodesu from the Claude Code setup of this user. One command, no sudo.
#
#   scripts/uninstall.sh [--force-restore] [--purge]
#
# The script restores ~/.claude/settings.json from the backup of the install, byte for byte.
# If the settings file changed after the install, the script keeps those changes: it removes
# only the Kumodesu entries. --force-restore puts the backup back also in that case.
# The logs and the backups stay in ~/.local/state/kumodesu. --purge removes them too.
set -euo pipefail

FORCE=0
PURGE=0
PARTIAL=0
while [ $# -gt 0 ]; do
  case $1 in
    --force-restore)
      FORCE=1
      shift
      ;;
    --purge)
      PURGE=1
      shift
      ;;
    --partial)
      PARTIAL=1
      shift
      ;;
    -h | --help)
      sed -n '2,9p' "${BASH_SOURCE[0]}"
      exit 0
      ;;
    *)
      echo "uninstall: unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

DATA="$HOME/.local/share/kumodesu"
CONF="$HOME/.config/kumodesu"
STATE="$HOME/.local/state/kumodesu"
UNIT="$HOME/.config/systemd/user/kumodesu.service"
SETTINGS="$HOME/.claude/settings.json"
MANIFEST="$STATE/manifest.json"
read -r -a SYSTEMCTL <<<"${KUMODESU_SYSTEMCTL:-systemctl --user}"

say() { printf 'uninstall: %s\n' "$*"; }

main() {
  if [ ! -e "$MANIFEST" ] && [ ! -e "$DATA/.kumodesu-install" ]; then
    say "Kumodesu is not installed. No change."
    exit 0
  fi
  local stage hook
  stage=$(jq -r '.stage // "partial"' "$MANIFEST" 2>/dev/null || echo partial)
  hook="$DATA/bin/kumodesu-hook"

  # 1. The settings file. A partial install did not change it.
  if [ "$stage" = complete ] && [ $PARTIAL = 0 ]; then
    local backup before after now target tmp
    backup=$(jq -r '.backup' "$MANIFEST")
    before=$(jq -r '.sha256_before' "$MANIFEST")
    after=$(jq -r '.sha256_after' "$MANIFEST")
    now=$(sha256sum "$SETTINGS" | cut -d' ' -f1)
    target=$(readlink -f "$SETTINGS")
    if [ "$now" = "$before" ]; then
      say "the settings file is already the file from before the install."
    elif [ "$now" = "$after" ] || [ $FORCE = 1 ]; then
      [ -f "$backup" ] || {
        say "the backup $backup does not exist. No change to the settings file." >&2
        exit 1
      }
      [ "$(sha256sum "$backup" | cut -d' ' -f1)" = "$before" ] || {
        say "the backup $backup is not the file from before the install." >&2
        exit 1
      }
      [ "$now" = "$after" ] || cp -p "$SETTINGS" "$STATE/backup/settings.json.before-uninstall.$(date +%Y%m%d-%H%M%S)"
      tmp=$(mktemp "$target.kumodesu.XXXXXX")
      cat "$backup" >"$tmp"
      chmod --reference="$target" "$tmp"
      mv "$tmp" "$target"
      [ "$(sha256sum "$SETTINGS" | cut -d' ' -f1)" = "$before" ] || {
        say "the restored settings file is not equal to the backup." >&2
        exit 1
      }
      say "settings file restored from $backup, byte for byte (sha256 $before)."
    else
      # The file changed after the install. Remove only the entries of Kumodesu.
      cp -p "$SETTINGS" "$STATE/backup/settings.json.before-uninstall.$(date +%Y%m%d-%H%M%S)"
      tmp=$(mktemp "$target.kumodesu.XXXXXX")
      jq --arg hook "$hook" --slurpfile m "$MANIFEST" --slurpfile old "$backup" '
        def strip: map(.hooks |= map(select((.command // "") | startswith($hook) | not))) | map(select((.hooks | length) > 0));
        (if .hooks.SessionStart then .hooks.SessionStart |= strip else . end)
        | (if .hooks.UserPromptSubmit then .hooks.UserPromptSubmit |= strip else . end)
        | (if .hooks.PostToolUse then .hooks.PostToolUse |= strip else . end)
        | (if .hooks.PostToolUse == [] and (($old[0].hooks // {}) | has("PostToolUse") | not) then del(.hooks.PostToolUse) else . end)
        | reduce ($m[0].overrides // {} | to_entries[]) as $e (.;
            if .skillOverrides[$e.key] == $e.value then
              (if ($old[0].skillOverrides // {}) | has($e.key) then .skillOverrides[$e.key] = $old[0].skillOverrides[$e.key]
               else del(.skillOverrides[$e.key]) end)
            else . end)
        | (if (.skillOverrides // {} | length) == 0 and (($old[0] | has("skillOverrides")) | not) then del(.skillOverrides) else . end)
        | reduce ($m[0].plugins_off // [])[] as $k (.;
            if .enabledPlugins[$k] == false and ($old[0].enabledPlugins // {} | has($k)) then .enabledPlugins[$k] = $old[0].enabledPlugins[$k] else . end)
      ' "$SETTINGS" >"$tmp"
      jq -e 'type == "object"' "$tmp" >/dev/null
      chmod --reference="$target" "$tmp"
      mv "$tmp" "$target"
      say "the settings file changed after the install. The Kumodesu entries are removed and your other changes stay."
      say "the settings file from before the install is $backup."
    fi
  fi

  # 2. The service.
  if [ -e "$UNIT" ]; then
    "${SYSTEMCTL[@]}" disable --now kumodesu.service || true
    rm -f "$UNIT"
    "${SYSTEMCTL[@]}" daemon-reload || true
    say "service removed."
  fi
  local opt="$HOME/.config/systemd/user/kumodesu-optimize"
  if [ -e "$opt.timer" ] || [ -e "$opt.service" ]; then
    "${SYSTEMCTL[@]}" disable --now kumodesu-optimize.timer || true
    rm -f "$opt.timer" "$opt.service"
    "${SYSTEMCTL[@]}" daemon-reload || true
    say "timer for the optimizer removed."
  fi
  local sock
  sock=$(sed -n 's/^SKV_SOCK="\(.*\)"$/\1/p' "${KUMODESU_ENV:-$CONF/env}" 2>/dev/null || true)
  if [ -n "$sock" ] && [ -S "$sock" ]; then rm -f "$sock"; fi

  # 3. The files. The marker file shows that the installer made the folder.
  if [ -e "$DATA/.kumodesu-install" ]; then
    rm -rf "$DATA"
    say "removed $DATA."
  fi
  rm -f "$CONF/env" "$CONF/env.prev" "$CONF/off"
  rmdir "$CONF" 2>/dev/null || true
  rm -f "$MANIFEST" "$STATE/probe.out"
  if [ $PURGE = 1 ]; then
    rm -rf "$STATE"
    say "removed $STATE."
  else
    say "the logs and the backups stay in $STATE."
  fi
  say "complete."
}

main
