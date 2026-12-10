#!/usr/bin/env node
/**
 * Deterministic GitLab + Worktree pre-hydration helper (zero external dependencies).
 * Collects identity, MR metadata, unresolved discussions, failing CI job excerpts,
 * and linked worktree lists in a single compact JSON output so LLM turns stay lean.
 *
 * Usage:
 *   node gitlab-preflight.mjs identity
 *   node gitlab-preflight.mjs mr --repo group/project --iid 42 [--with-ci]
 *   node gitlab-preflight.mjs batch [--worktree-helper /abs/path/to/worktree.js] < candidates.json
 */

import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { parseArgs } from "node:util";

const BOT_USERNAME_PATTERN = /^(project|group)_[0-9]+_bot/;
const DEFAULT_TIMEOUT_MS = 30_000;
const MAX_BUFFER_BYTES = 16 * 1024 * 1024;
const MAX_CI_TRACE_LINES = 40;
const ERROR_LINE_PATTERN = /(error|fail|failed|exception|assertion|traceback|panic|exit code|fatal)/i;

export function redactSensitiveText(text) {
  if (typeof text !== "string") {
    return "";
  }

  let cleaned = text.replace(/:\/\/([^/\s:@]+):([^/\s@]+)@/g, "://***@");
  cleaned = cleaned.replace(/Bearer\s+[A-Za-z0-9._~+/=-]+/gi, "Bearer ***");
  cleaned = cleaned.replace(/\b(glpat-|ntn_|ghp_|github_pat_|xox[baprs]-|AKIA)[A-Za-z0-9._-]+/g, "$1***");

  return cleaned;
}

export function isBotUsername(username) {
  if (typeof username !== "string") {
    return false;
  }

  return BOT_USERNAME_PATTERN.test(username.trim());
}

export function parseMrUrl(mrUrl) {
  if (typeof mrUrl !== "string") {
    return null;
  }

  const trimmed = mrUrl.trim();
  const match = trimmed.match(/^https?:\/\/[^/]+\/(.+?)\/-\/merge_requests\/([0-9]+)/);
  if (!match) {
    return null;
  }

  return {
    repo: match[1],
    iid: Number(match[2]),
  };
}

export function extractFailingLines(traceText, maxLines = MAX_CI_TRACE_LINES) {
  if (typeof traceText !== "string" || traceText.trim() === "") {
    return [];
  }

  const sanitized = redactSensitiveText(traceText).replace(/\r\n/g, "\n");
  const allLines = sanitized.split("\n").map((line) => line.trimEnd()).filter((line) => line.length > 0);
  const matchingLines = allLines.filter((line) => ERROR_LINE_PATTERN.test(line));
  const tailLines = allLines.slice(-20);

  const merged = [];
  const seen = new Set();

  for (const line of [...matchingLines.slice(-25), ...tailLines]) {
    if (seen.has(line)) {
      continue;
    }

    seen.add(line);
    merged.push(line);

    if (merged.length >= maxLines) {
      break;
    }
  }

  return merged;
}

export function summarizeMrPayload(rawMr) {
  if (!rawMr || typeof rawMr !== "object") {
    return null;
  }

  const headPipeline = rawMr.head_pipeline || null;
  const diffRefs = rawMr.diff_refs || {};

  return {
    iid: rawMr.iid ?? null,
    state: rawMr.state ?? null,
    draft: Boolean(rawMr.draft || rawMr.work_in_progress),
    sha: rawMr.sha ?? null,
    sha7: typeof rawMr.sha === "string" ? rawMr.sha.slice(0, 7) : null,
    source_branch: rawMr.source_branch ?? null,
    target_branch: rawMr.target_branch ?? null,
    base_sha: diffRefs.base_sha ?? null,
    base7: typeof diffRefs.base_sha === "string" ? diffRefs.base_sha.slice(0, 7) : null,
    detailed_merge_status: rawMr.detailed_merge_status ?? null,
    web_url: rawMr.web_url ?? null,
    head_pipeline: headPipeline
      ? {
          id: headPipeline.id ?? null,
          status: headPipeline.status ?? null,
          web_url: headPipeline.web_url ?? null,
        }
      : null,
  };
}

function runCommand(binary, args, options = {}) {
  const result = spawnSync(binary, args, {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    timeout: options.timeoutMs ?? DEFAULT_TIMEOUT_MS,
    maxBuffer: MAX_BUFFER_BYTES,
    env: { ...process.env, LC_ALL: "C" },
  });

  if (result.error) {
    return {
      ok: false,
      code: result.error.code === "ENOENT" ? 3 : 6,
      stdout: "",
      stderr: redactSensitiveText(result.error.message),
      missingBinary: result.error.code === "ENOENT",
    };
  }

  return {
    ok: result.status === 0,
    code: result.status ?? 6,
    stdout: result.stdout ?? "",
    stderr: redactSensitiveText(result.stderr ?? "").trim(),
    missingBinary: false,
  };
}

function parseJsonSafe(rawText) {
  try {
    return { ok: true, value: JSON.parse(rawText) };
  } catch (error) {
    return { ok: false, error: redactSensitiveText(error.message) };
  }
}

function checkIdentity() {
  const response = runCommand("glab", ["api", "user"]);
  if (response.missingBinary) {
    return { command: "identity", ok: false, error_code: "GLAB_NOT_AVAILABLE", message: "glab CLI not found on PATH" };
  }

  if (!response.ok) {
    return { command: "identity", ok: false, error_code: "GLAB_AUTH_ERROR", message: response.stderr || "glab api user failed" };
  }

  const parsed = parseJsonSafe(response.stdout);
  if (!parsed.ok || typeof parsed.value?.username !== "string") {
    return { command: "identity", ok: false, error_code: "GLAB_PARSE_ERROR", message: "Unexpected glab api user payload" };
  }

  const username = parsed.value.username.trim();
  const isBot = isBotUsername(username);

  if (isBot) {
    return {
      command: "identity",
      ok: false,
      error_code: "BOT_TOKEN_DETECTED",
      username,
      isBot: true,
      message: "Authenticated GitLab identity is a project/group bot token; personal token required",
    };
  }

  return { command: "identity", ok: true, username, isBot: false };
}

function fetchFailedCiJobs(repo, iid) {
  const ciResult = runCommand("glab", [
    "ci",
    "get",
    "--repo",
    repo,
    "--merge-request",
    String(iid),
    "--status",
    "failed",
    "--with-job-details",
    "-F",
    "json",
  ]);

  if (!ciResult.ok) {
    return { ok: false, error: ciResult.stderr || "glab ci get failed", jobs: [] };
  }

  const parsed = parseJsonSafe(ciResult.stdout);
  if (!parsed.ok) {
    return { ok: false, error: parsed.error, jobs: [] };
  }

  const rawJobs = Array.isArray(parsed.value?.jobs)
    ? parsed.value.jobs
    : Array.isArray(parsed.value)
      ? parsed.value
      : [];

  const failedJobs = rawJobs
    .filter((job) => job && (job.status === "failed" || !job.status))
    .slice(0, 5)
    .map((job) => {
      const trace = job.id
        ? runCommand("glab", ["ci", "trace", String(job.id), "--repo", repo])
        : { ok: false, stdout: "" };

      return {
        id: job.id ?? null,
        name: job.name ?? null,
        stage: job.stage ?? null,
        web_url: job.web_url ?? null,
        failing_lines: trace.ok ? extractFailingLines(trace.stdout) : [],
      };
    });

  return { ok: true, jobs: failedJobs };
}

function fetchMrDetails(repo, iid, withCi = true) {
  const mrResult = runCommand("glab", ["mr", "view", String(iid), "--repo", repo, "-F", "json"]);
  if (mrResult.missingBinary) {
    return { ok: false, error_code: "GLAB_NOT_AVAILABLE", message: "glab CLI not found on PATH" };
  }

  if (!mrResult.ok) {
    return { ok: false, error_code: "MR_FETCH_FAILED", message: mrResult.stderr || "glab mr view failed" };
  }

  const parsed = parseJsonSafe(mrResult.stdout);
  if (!parsed.ok) {
    return { ok: false, error_code: "MR_PARSE_ERROR", message: parsed.error };
  }

  const mr = summarizeMrPayload(parsed.value);
  const discussionsResult = runCommand("glab", ["mr", "view", String(iid), "--repo", repo, "--unresolved"]);
  const unresolvedExcerpt = discussionsResult.ok
    ? redactSensitiveText(discussionsResult.stdout).split("\n").slice(0, 60).join("\n").trim()
    : "";

  const failedCi =
    withCi && mr?.head_pipeline?.status === "failed"
      ? fetchFailedCiJobs(repo, iid)
      : { ok: true, jobs: [] };

  return {
    ok: true,
    repo,
    mr,
    unresolved_discussions_excerpt: unresolvedExcerpt,
    failed_ci_jobs: failedCi.jobs,
    ci_fetch_error: failedCi.ok ? null : failedCi.error,
  };
}

function listWorktrees(localClone, helperPath) {
  if (!localClone || !fs.existsSync(helperPath)) {
    return { ok: false, error: !localClone ? "missing localClone" : `worktree helper not found: ${helperPath}`, worktrees: [] };
  }

  const result = runCommand("node", [helperPath, "list", "--repository", localClone]);
  if (!result.ok) {
    return { ok: false, error: result.stderr || result.stdout || "worktree list failed", worktrees: [] };
  }

  const parsed = parseJsonSafe(result.stdout);
  if (!parsed.ok) {
    return { ok: false, error: parsed.error, worktrees: [] };
  }

  return { ok: true, worktrees: parsed.value.worktrees ?? [] };
}

function resolveCandidateTarget(item) {
  if (item.repo && item.iid) {
    return { repo: item.repo, iid: Number(item.iid) };
  }

  const fromUrl = parseMrUrl(item.mrUrl);
  if (fromUrl) {
    return { repo: item.repo || fromUrl.repo, iid: fromUrl.iid };
  }

  return null;
}

function runBatch(helperPath) {
  const rawStdin = fs.readFileSync(0, "utf8").trim();
  const parsedInput = parseJsonSafe(rawStdin || "[]");

  if (!parsedInput.ok || !Array.isArray(parsedInput.value)) {
    return {
      exitCode: 2,
      payload: { command: "batch", ok: false, error_code: "INVALID_INPUT", message: "Expected JSON array on stdin" },
    };
  }

  const identity = checkIdentity();
  if (!identity.ok) {
    return {
      exitCode: identity.error_code === "GLAB_NOT_AVAILABLE" ? 3 : 5,
      payload: { command: "batch", ok: false, identity, items: [], worktrees_by_clone: {} },
    };
  }

  const worktreesByClone = {};
  const uniqueClones = [...new Set(parsedInput.value.map((item) => item?.localClone).filter(Boolean))];
  for (const clonePath of uniqueClones) {
    worktreesByClone[clonePath] = listWorktrees(clonePath, helperPath);
  }

  const items = parsedInput.value.map((item) => {
    const target = resolveCandidateTarget(item || {});
    if (!target) {
      return {
        cardId: item?.cardId ?? null,
        ok: false,
        error_code: "MISSING_MR_TARGET",
        message: "Provide mrUrl or both repo and iid",
      };
    }

    const details = fetchMrDetails(target.repo, target.iid, true);
    return {
      cardId: item?.cardId ?? null,
      branch: item?.branch ?? null,
      localClone: item?.localClone ?? null,
      ...details,
    };
  });

  return {
    exitCode: 0,
    payload: {
      command: "batch",
      ok: true,
      identity,
      worktrees_by_clone: worktreesByClone,
      items,
    },
  };
}

function main() {
  const subcommand = process.argv[2];
  const restArgs = process.argv.slice(3);

  if (subcommand === "identity") {
    const result = checkIdentity();
    process.stdout.write(`${JSON.stringify(result)}\n`);
    process.exit(result.ok ? 0 : result.error_code === "GLAB_NOT_AVAILABLE" ? 3 : 5);
  }

  if (subcommand === "mr") {
    const { values } = parseArgs({
      args: restArgs,
      options: {
        repo: { type: "string" },
        iid: { type: "string" },
        "with-ci": { type: "boolean", default: true },
      },
      strict: true,
    });

    if (!values.repo || !values.iid) {
      process.stderr.write("Usage: gitlab-preflight.mjs mr --repo <group/project> --iid <number> [--with-ci]\n");
      process.exit(2);
    }

    const result = fetchMrDetails(values.repo, Number(values.iid), Boolean(values["with-ci"]));
    process.stdout.write(`${JSON.stringify({ command: "mr", ...result })}\n`);
    process.exit(result.ok ? 0 : 6);
  }

  if (subcommand === "batch") {
    const defaultHelper = path.join(os.homedir(), ".agents", "skills", "notion-backlog", "scripts", "dist", "worktree.js");
    const { values } = parseArgs({
      args: restArgs,
      options: {
        "worktree-helper": { type: "string", default: defaultHelper },
      },
      strict: true,
    });

    const { exitCode, payload } = runBatch(values["worktree-helper"]);
    process.stdout.write(`${JSON.stringify(payload)}\n`);
    process.exit(exitCode);
  }

  process.stderr.write("Usage: gitlab-preflight.mjs <identity|mr|batch> [options]\n");
  process.exit(2);
}

const isDirectExecution = process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);
if (isDirectExecution) {
  main();
}
