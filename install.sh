#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/zenoyang-ai/ai-pm-skills.git"
FORCE=0
DEST="${SKILLS_DEST:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) FORCE=1; shift ;;
    --dest) DEST="$2"; shift 2 ;;
    *) shift ;;
  esac
done

if [[ -z "$DEST" ]]; then
  if [[ -n "${CODEX_HOME:-}" ]]; then
    DEST="$CODEX_HOME/skills"
  elif [[ -d "$HOME/.claude" ]]; then
    DEST="$HOME/.claude/skills"
  elif [[ -d "$HOME/.codex" ]]; then
    DEST="$HOME/.codex/skills"
  else
    DEST="$HOME/.agents/skills"
  fi
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

git clone --depth 1 "$REPO_URL" "$TMP_DIR/repo" >/dev/null 2>&1
mkdir -p "$DEST"

for skill_dir in "$TMP_DIR/repo/skills"/*; do
  [[ -d "$skill_dir" ]] || continue
  name="$(basename "$skill_dir")"
  target="$DEST/$name"
  if [[ -e "$target" && "$FORCE" -ne 1 ]]; then
    echo "[skip] $name already exists at $target (use --force to overwrite)"
  else
    rm -rf "$target"
    cp -R "$skill_dir" "$target"
    echo "[installed] $name -> $target"
  fi
done

echo "Done. Installed skills into: $DEST"
