#!/usr/bin/env node
/**
 * Deterministic Skill Linter (H2 2026 hygiene: Uber + Claude Code + OpenAI rules).
 * Validates SKILL.md structure, line budgets, description-budget limits, side-effect
 * guards, global router caps, error-recovery tables, and secret/company-leak patterns.
 *
 * Usage: node scripts/lint-skills.mjs [--root /path/to/repo]
 */

import fs from "node:fs";
import path from "node:path";

const SKILL_MODULES = ["learning", "workflow", "architecture", "backlog"];
const STRICT_MODULES = new Set(["workflow", "architecture", "backlog"]);
const EXPLICIT_ONLY_SKILLS = new Set([
  "implement",
  "spec-driven",
  "arch-audit",
  "divide-and-conquer",
  "notion-next-task",
  "notion-review",
  "log-papercut",
]);

const MAX_SKILL_LINES = 500;
const TARGET_STRICT_LINES = 150;
const MAX_SINGLE_DESC_CHARS = 320;
const WARN_TOTAL_DESC_CHARS = 2800;
const MAX_TOTAL_DESC_CHARS = 4500;
const MAX_GLOBAL_CONFIG_LINES = 80;

const DUPLICATE_BOILERPLATE_HEADERS = [
  "## Shared model routing",
  "## Codex execution",
  "## Graphify default",
];

const LAZY_RECOVERY_PATTERN = /\b(just\s+try\s+again|simply\s+try\s+again|retry\s+again)\b/i;
const LEAK_PATTERNS = [
  { name: "company_domain", regex: /\b(betha|desenv\.betha\.com\.br)\b/i },
  { name: "token_prefix", regex: /\b(glpat-[A-Za-z0-9]{6,}|ntn_[A-Za-z0-9]{6,}|ghp_[A-Za-z0-9]{6,}|AKIA[0-9A-Z]{16})\b/ },
];

export function parseFrontmatter(markdown) {
  const match = markdown.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!match) {
    return null;
  }

  const fields = {};
  for (const rawLine of match[1].split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) {
      continue;
    }

    const separatorIndex = line.indexOf(":");
    if (separatorIndex <= 0) {
      continue;
    }

    const key = line.slice(0, separatorIndex).trim();
    let value = line.slice(separatorIndex + 1).trim();
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      value = value.slice(1, -1);
    }

    fields[key] = value;
  }

  return fields;
}

export function discoverSkills(repoRoot) {
  const skills = [];

  for (const moduleName of SKILL_MODULES) {
    const modulePath = path.join(repoRoot, moduleName);
    if (!fs.existsSync(modulePath)) {
      continue;
    }

    for (const entry of fs.readdirSync(modulePath, { withFileTypes: true })) {
      if (!entry.isDirectory()) {
        continue;
      }

      const skillFile = path.join(modulePath, entry.name, "SKILL.md");
      if (fs.existsSync(skillFile)) {
        skills.push({
          moduleName,
          dirName: entry.name,
          skillFile,
          relPath: path.relative(repoRoot, skillFile),
        });
      }
    }
  }

  return skills.sort((a, b) => a.relPath.localeCompare(b.relPath));
}

export function lintRepository(repoRoot) {
  const errors = [];
  const warnings = [];
  const skills = discoverSkills(repoRoot);
  let totalDescChars = 0;

  for (const skill of skills) {
    const content = fs.readFileSync(skill.skillFile, "utf8");
    const lines = content.split(/\r?\n/);
    const fm = parseFrontmatter(content);

    if (!fm) {
      errors.push(`${skill.relPath}: missing YAML frontmatter`);
      continue;
    }

    if (fm.name !== skill.dirName) {
      errors.push(`${skill.relPath}: frontmatter name "${fm.name ?? ""}" does not match folder "${skill.dirName}"`);
    }

    const desc = fm.description ?? "";
    if (!desc) {
      errors.push(`${skill.relPath}: missing frontmatter description`);
    }

    totalDescChars += desc.length;
    if (desc.length > MAX_SINGLE_DESC_CHARS) {
      errors.push(`${skill.relPath}: description is ${desc.length} chars (max ${MAX_SINGLE_DESC_CHARS})`);
    }

    if (lines.length > MAX_SKILL_LINES) {
      errors.push(`${skill.relPath}: ${lines.length} lines exceeds hard cap of ${MAX_SKILL_LINES}`);
    }

    if (STRICT_MODULES.has(skill.moduleName) && lines.length > TARGET_STRICT_LINES) {
      warnings.push(`${skill.relPath}: ${lines.length} lines exceeds lean target of ${TARGET_STRICT_LINES}`);
    }

    if (EXPLICIT_ONLY_SKILLS.has(skill.dirName) && fm["disable-model-invocation"] !== "true") {
      errors.push(`${skill.relPath}: explicit/side-effect skill must set "disable-model-invocation: true"`);
    }

    for (const header of DUPLICATE_BOILERPLATE_HEADERS) {
      if (content.includes(header)) {
        errors.push(`${skill.relPath}: duplicated global boilerplate header "${header}"`);
      }
    }

    if (STRICT_MODULES.has(skill.moduleName)) {
      if (!/^##\s+Error recovery\b/im.test(content)) {
        errors.push(`${skill.relPath}: missing "## Error recovery" table/section`);
      }

      if (LAZY_RECOVERY_PATTERN.test(content)) {
        errors.push(`${skill.relPath}: contains lazy recovery phrasing ("try again"); specify concrete action`);
      }
    }
  }

  if (totalDescChars > MAX_TOTAL_DESC_CHARS) {
    errors.push(`Total skill descriptions: ${totalDescChars} chars exceeds budget (${MAX_TOTAL_DESC_CHARS})`);
  } else if (totalDescChars > WARN_TOTAL_DESC_CHARS) {
    warnings.push(`Total skill descriptions: ${totalDescChars} chars (approaching 1% context budget)`);
  }

  for (const relConfig of ["configs/claude/CLAUDE.md", "configs/codex/AGENTS.md"]) {
    const absConfig = path.join(repoRoot, relConfig);
    if (!fs.existsSync(absConfig)) {
      continue;
    }

    const lineCount = fs.readFileSync(absConfig, "utf8").split(/\r?\n/).length;
    if (lineCount > MAX_GLOBAL_CONFIG_LINES) {
      errors.push(`${relConfig}: ${lineCount} lines exceeds global router cap (${MAX_GLOBAL_CONFIG_LINES})`);
    }
  }

  scanForLeaks(repoRoot, errors);

  return {
    ok: errors.length === 0,
    skillsChecked: skills.length,
    totalDescChars,
    errors,
    warnings,
  };
}

function scanForLeaks(repoRoot, errors) {
  const skipDirs = new Set([".git", "node_modules", ".venv", "__pycache__", ".pytest_cache"]);

  function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (skipDirs.has(entry.name)) {
        continue;
      }

      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(fullPath);
        continue;
      }

      const relPath = path.relative(repoRoot, fullPath);
      if (relPath === "scripts/lint-skills.mjs" || entry.name.startsWith("test-")) {
        continue;
      }

      if (!/\.(md|json|mjs|js|sh|toml|yaml|yml)$/i.test(entry.name)) {
        continue;
      }

      const text = fs.readFileSync(fullPath, "utf8");
      for (const pattern of LEAK_PATTERNS) {
        if (pattern.regex.test(text)) {
          errors.push(`${relPath}: matched forbidden leak pattern (${pattern.name})`);
        }
      }
    }
  }

  walk(repoRoot);
}

function main() {
  const rootFlagIndex = process.argv.indexOf("--root");
  const repoRoot =
    rootFlagIndex !== -1 && process.argv[rootFlagIndex + 1]
      ? path.resolve(process.argv[rootFlagIndex + 1])
      : path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");

  const report = lintRepository(repoRoot);

  console.log(`Checked ${report.skillsChecked} skills (total description budget: ${report.totalDescChars}/${MAX_TOTAL_DESC_CHARS} chars)`);

  for (const warning of report.warnings) {
    console.warn(`WARN  ${warning}`);
  }

  for (const error of report.errors) {
    console.error(`ERROR ${error}`);
  }

  if (!report.ok) {
    process.exit(1);
  }

  console.log("OK    All skill lint checks passed.");
}

const isDirectExecution = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);
if (isDirectExecution) {
  main();
}
