#!/usr/bin/env bash
# Modular symlink installer for multi-agent skills (Claude Code, Codex, Antigravity/Gemini)
# and optional global configs (CLAUDE.md, AGENTS.md, Claude subagents) with automatic backups.
#
# Usage:
#   ./install.sh                       # install all skill modules (default: --all)
#   ./install.sh --learning --workflow # install selected module(s) only
#   ./install.sh --with-configs        # also install global CLAUDE.md, AGENTS.md, and agents/*.md (with .bak backup)
#   ./install.sh --dry-run             # preview all actions without modifying disk
#   ./install.sh --uninstall           # remove symlinks created by this repo
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
AGENTS_DIR="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
CLAUDE_DIR="${CLAUDE_HOME:-$HOME/.claude}"
CODEX_DIR="${CODEX_HOME:-$HOME/.codex}"
AGENT_TARGET_DIRS=(
  "${GEMINI_SKILLS_DIR:-$HOME/.gemini/config/skills}"
  "${CLAUDE_SKILLS_DIR:-$CLAUDE_DIR/skills}"
  "${CODEX_SKILLS_DIR:-$CODEX_DIR/skills}"
)

DRY_RUN=false
UNINSTALL=false
WITH_CONFIGS=false
SELECTED_MODULES=()

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Skill modules (default: --all when no module flag is given):
  --all           Install all modules (learning, workflow, architecture, backlog)
  --learning      Install learning/* skills
  --workflow      Install workflow/* skills
  --architecture  Install architecture/* skills
  --backlog       Install backlog/* skills

Extra options:
  --with-configs  Install global CLAUDE.md, AGENTS.md, and Claude agents/*.md (backs up existing files to *.bak.<timestamp>)
  --dry-run       Simulate and print planned changes without modifying any file
  --uninstall     Remove symlinks managed by this repository (respects module flags and --dry-run)
  -h, --help      Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --all) SELECTED_MODULES=(learning workflow architecture backlog) ;;
    --learning) SELECTED_MODULES+=(learning) ;;
    --workflow) SELECTED_MODULES+=(workflow) ;;
    --architecture) SELECTED_MODULES+=(architecture) ;;
    --backlog) SELECTED_MODULES+=(backlog) ;;
    --with-configs) WITH_CONFIGS=true ;;
    --dry-run) DRY_RUN=true ;;
    --uninstall) UNINSTALL=true ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

if [ "${#SELECTED_MODULES[@]}" -eq 0 ]; then
  SELECTED_MODULES=(learning workflow architecture backlog)
fi

run_cmd() {
  if [ "$DRY_RUN" = true ]; then
    echo "[dry-run] $*"
    return 0
  fi
  "$@"
}

link_file_with_backup() {
  local src="$1"
  local dst="$2"
  local parent
  parent="$(dirname "$dst")"

  if [ -e "$dst" ] && [ ! -L "$dst" ]; then
    local backup="${dst}.bak.$(date +%Y%m%d%H%M%S)"
    run_cmd mv "$dst" "$backup"
    echo "backed up: $dst -> $backup"
  fi

  run_cmd mkdir -p "$parent"
  run_cmd ln -sfn "$src" "$dst"
  echo "linked: $dst -> $src"
}

remove_managed_link() {
  local target="$1"
  if [ -L "$target" ]; then
    run_cmd rm "$target"
    echo "removed: $target"
  fi
}

collect_skills() {
  local mod
  for mod in "${SELECTED_MODULES[@]}"; do
    local mod_dir="$ROOT/$mod"
    [ -d "$mod_dir" ] || continue
    for skill_dir in "$mod_dir"/*; do
      [ -f "$skill_dir/SKILL.md" ] || continue
      echo "$mod:$(basename "$skill_dir"):$skill_dir"
    done
  done
}

mapfile -t SKILL_ENTRIES < <(collect_skills)

if [ "$UNINSTALL" = true ]; then
  for entry in "${SKILL_ENTRIES[@]}"; do
    IFS=":" read -r _mod name _src <<< "$entry"
    remove_managed_link "$AGENTS_DIR/$name"
    for dir in "${AGENT_TARGET_DIRS[@]}"; do
      remove_managed_link "$dir/$name"
    done
  done

  if [ "$WITH_CONFIGS" = true ]; then
    remove_managed_link "$CLAUDE_DIR/CLAUDE.md"
    remove_managed_link "$CODEX_DIR/AGENTS.md"
    for agent_file in "$ROOT"/configs/claude/agents/*.md; do
      [ -f "$agent_file" ] || continue
      remove_managed_link "$CLAUDE_DIR/agents/$(basename "$agent_file")"
    done
  fi

  echo "ok: uninstall complete (${#SKILL_ENTRIES[@]} skills processed)"
  exit 0
fi

run_cmd mkdir -p "$AGENTS_DIR"

for entry in "${SKILL_ENTRIES[@]}"; do
  IFS=":" read -r _mod name src <<< "$entry"
  run_cmd ln -sfn "$src" "$AGENTS_DIR/$name"
  echo "linked: $AGENTS_DIR/$name -> $src"

  for target_dir in "${AGENT_TARGET_DIRS[@]}"; do
    parent_dir="$(dirname "$target_dir")"
    if [ -d "$parent_dir" ]; then
      run_cmd mkdir -p "$target_dir"
      run_cmd ln -sfn "$AGENTS_DIR/$name" "$target_dir/$name"
      echo "linked: $target_dir/$name -> $AGENTS_DIR/$name"
    fi
  done
done

if [ "$WITH_CONFIGS" = true ]; then
  if [ -d "$CLAUDE_DIR" ]; then
    link_file_with_backup "$ROOT/configs/claude/CLAUDE.md" "$CLAUDE_DIR/CLAUDE.md"
    for agent_file in "$ROOT"/configs/claude/agents/*.md; do
      [ -f "$agent_file" ] || continue
      link_file_with_backup "$agent_file" "$CLAUDE_DIR/agents/$(basename "$agent_file")"
    done
  else
    echo "skipped Claude configs: $CLAUDE_DIR not found"
  fi

  if [ -d "$CODEX_DIR" ]; then
    link_file_with_backup "$ROOT/configs/codex/AGENTS.md" "$CODEX_DIR/AGENTS.md"
  else
    echo "skipped Codex configs: $CODEX_DIR not found"
  fi
fi

echo "ok: installed ${#SKILL_ENTRIES[@]} skills from modules: ${SELECTED_MODULES[*]}"
