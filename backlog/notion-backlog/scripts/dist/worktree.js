#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { parseArgs } from "node:util";

const GIT_TIMEOUT_MILLISECONDS = 600_000;
const GIT_MAX_BUFFER_BYTES = 64 * 1024 * 1024;
const LOCK_TIMEOUT_MILLISECONDS = 60_000;
const LOCK_POLL_INTERVAL_MILLISECONDS = 50;
const EMPTY_LOCK_STALE_MILLISECONDS = 5_000;
const EXCLUDE_MAX_BYTES = 1024 * 1024;
const MAX_BRANCH_LENGTH = 100;
const STDERR_INSPECT_TAIL_BYTES = 64 * 1024;

const STRIPPED_GIT_ENV_KEYS = [
  "GIT_DIR",
  "GIT_WORK_TREE",
  "GIT_INDEX_FILE",
  "GIT_COMMON_DIR",
  "GIT_PREFIX",
];

const ERROR_EXIT_CODES = {
  INVALID_BRANCH_NAME: 2,
  NOT_A_REPOSITORY: 3,
  BARE_REPOSITORY: 3,
  GIT_NOT_AVAILABLE: 3,
  DEFAULT_REFERENCE_UNAVAILABLE: 3,
  BASE_BRANCH_NOT_FOUND: 3,
  WORKTREE_NOT_FOUND: 3,
  BRANCH_ALREADY_EXISTS: 4,
  WORKTREE_PATH_EXISTS: 4,
  PATH_ESCAPES_REPOSITORY: 5,
  UNSAFE_EXCLUDE_FILE: 5,
  REUSE_MISMATCH: 5,
  CONFIRMATION_MISMATCH: 5,
  WORKTREE_DIRTY: 5,
  BRANCH_NOT_MERGED: 5,
  GIT_FAILURE: 6,
  FILESYSTEM_FAILURE: 6,
  LOCK_TIMEOUT: 6,
};

const USAGE_SYNOPSIS = [
  "Usage:",
  "  node dist/worktree.js create --repository PATH --branch NAME [--base BRANCH] [--reuse] [--dry-run] [--no-fetch]",
  "  node dist/worktree.js list --repository PATH",
  "  node dist/worktree.js remove --repository PATH --branch NAME --confirm NAME [--delete-branch]",
].join("\n");

const WAIT_BUFFER = new Int32Array(new SharedArrayBuffer(4));

export class WorktreeError extends Error {
  constructor(code, message, extras = {}) {
    super(message);
    this.name = "WorktreeError";
    this.code = code;
    this.extras = extras;
  }
}

export function toLocalBranchReference(branchName) {
  return `refs/heads/${branchName}`;
}

export function toOriginReference(branchName) {
  return `refs/remotes/origin/${branchName}`;
}

export function redactSensitiveText(text) {
  if (typeof text !== "string") {
    return "";
  }

  let redacted = text.replace(/:\/\/([^/\s:@]+):([^/\s@]+)@/g, "://***@");
  redacted = redacted.replace(/(\bhttps?:\/\/[^\s?#]+)\?[^\s#]*/gi, "$1?***");
  redacted = redacted.replace(/(\bhttps?:\/\/[^\s#]+)#[^\s]*/gi, "$1#***");
  redacted = redacted.replace(/Bearer\s+[A-Za-z0-9._~+/=-]+/gi, "Bearer ***");
  redacted = redacted.replace(
    /\b(glpat-|ntn_|ghp_|github_pat_|xox[a-zA-Z]-|AKIA)[A-Za-z0-9._-]+/g,
    "$1***",
  );

  return redacted;
}

export function escapeControlCharacters(text) {
  if (typeof text !== "string") {
    return "";
  }

  let escaped = "";

  for (let index = 0; index < text.length; index += 1) {
    const codePoint = text.charCodeAt(index);

    if (codePoint === 0x0a) {
      escaped += "\\n";
      continue;
    }

    if (codePoint === 0x0d) {
      escaped += "\\r";
      continue;
    }

    if (codePoint === 0x09) {
      escaped += "\\t";
      continue;
    }

    const isControl =
      codePoint < 0x20 ||
      codePoint === 0x7f ||
      (codePoint >= 0x80 && codePoint <= 0x9f);

    if (isControl) {
      escaped += `\\x${codePoint.toString(16).padStart(2, "0")}`;
      continue;
    }

    escaped += text[index];
  }

  return escaped;
}

export function sanitizeOutputMessage(text) {
  return escapeControlCharacters(redactSensitiveText(text));
}

function isAdviceLine(line) {
  const lowered = line.toLowerCase();

  if (lowered.includes("safe.directory")) {
    return true;
  }

  if (lowered.includes("--force")) {
    return true;
  }

  if (lowered.includes("to override")) {
    return true;
  }

  if (lowered.includes("to add an exception")) {
    return true;
  }

  return /(^|[\s'"])-f($|[\s'"])/.test(lowered);
}

function summarizeGitOutput(rawOutput, fallbackMessage) {
  const redacted = redactSensitiveText(rawOutput);
  const filteredLines = redacted
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line.length > 0 && !isAdviceLine(line));

  if (filteredLines.length === 0) {
    return fallbackMessage;
  }

  return filteredLines.slice(0, 6).join(" | ").slice(0, 500);
}

function isSymbolicLinkRefusal(error) {
  if (!error || typeof error !== "object") {
    return false;
  }

  return error.code === "ELOOP" || error.code === "EMLINK";
}

function sleepSynchronously(milliseconds) {
  Atomics.wait(WAIT_BUFFER, 0, 0, milliseconds);
}

function isSafePathComponent(name) {
  if (typeof name !== "string" || name.length === 0 || name.length > MAX_BRANCH_LENGTH) {
    return false;
  }

  if (name === "." || name.startsWith("-") || name.includes("..")) {
    return false;
  }

  return /^[A-Za-z0-9._-]+$/.test(name);
}

export function validateCreateBranchName(branchName) {
  if (!isSafePathComponent(branchName)) {
    throw new WorktreeError("INVALID_BRANCH_NAME", `Invalid branch name: ${JSON.stringify(branchName)}`);
  }

  if (branchName.endsWith(".") || branchName.endsWith(".lock")) {
    throw new WorktreeError("INVALID_BRANCH_NAME", `Invalid branch name: ${JSON.stringify(branchName)}`);
  }

  if (branchName.startsWith("hotfix-")) {
    const isValidHotfix = /^hotfix-[A-Z][A-Z0-9]+-[0-9]+$/.test(branchName);
    if (!isValidHotfix) {
      throw new WorktreeError("INVALID_BRANCH_NAME", `Hotfix branch must match hotfix-<KEY>: ${JSON.stringify(branchName)}`);
    }

    return;
  }

  const hasFeaturePrefix = branchName.startsWith("feature-") && branchName.length > "feature-".length;
  const hasFixPrefix = branchName.startsWith("fix-") && branchName.length > "fix-".length;

  if (!hasFeaturePrefix && !hasFixPrefix) {
    throw new WorktreeError("INVALID_BRANCH_NAME", `Branch must start with feature-, fix-, or hotfix-: ${JSON.stringify(branchName)}`);
  }

  const withoutJiraKeys = branchName.replace(/[A-Z][A-Z0-9]+-[0-9]+/g, "");
  if (withoutJiraKeys !== withoutJiraKeys.toLowerCase()) {
    throw new WorktreeError("INVALID_BRANCH_NAME", `Uppercase characters are only allowed inside issue keys: ${JSON.stringify(branchName)}`);
  }
}

export function validateRemoveBranchName(branchName) {
  if (!isSafePathComponent(branchName)) {
    throw new WorktreeError("INVALID_BRANCH_NAME", `Invalid branch name for remove: ${JSON.stringify(branchName)}`);
  }
}

function buildSanitizedGitEnvironment() {
  const sanitized = { ...process.env };

  for (const key of STRIPPED_GIT_ENV_KEYS) {
    delete sanitized[key];
  }

  sanitized.GIT_TERMINAL_PROMPT = "0";
  sanitized.LC_ALL = "C";
  sanitized.GIT_OPTIONAL_LOCKS = "0";

  return sanitized;
}

class GitProcess {
  constructor(executeProcess = spawnSync, platform = process.platform) {
    this.executeProcess = executeProcess;
    this.platform = platform;
  }

  run(workingDirectory, args) {
    if (this.platform === "win32") {
      throw new WorktreeError("GIT_NOT_AVAILABLE", "Windows is not supported by worktree.js");
    }

    const fullArgs = [
      "-c",
      "core.fsmonitor=false",
      "-c",
      "core.hooksPath=/dev/null",
      "-c",
      "protocol.ext.allow=never",
      ...args,
    ];

    const result = this.executeProcess("git", fullArgs, {
      cwd: workingDirectory,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
      timeout: GIT_TIMEOUT_MILLISECONDS,
      maxBuffer: GIT_MAX_BUFFER_BYTES,
      env: buildSanitizedGitEnvironment(),
    });

    if (result.error) {
      if (result.error.code === "ENOENT") {
        throw new WorktreeError("GIT_NOT_AVAILABLE", "git executable not found on PATH");
      }

      throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(result.error.message, "git execution failed"));
    }

    return {
      status: result.status ?? 1,
      stdout: result.stdout ?? "",
      stderr: result.stderr ?? "",
    };
  }
}

function parsePorcelainWorktrees(stdout) {
  const blocks = stdout.split(/\r?\n\r?\n/);
  const records = [];

  for (const block of blocks) {
    const lines = block.split(/\r?\n/).filter((line) => line.length > 0);
    if (lines.length === 0) {
      continue;
    }

    let worktreePath = null;
    let head = null;
    let branch = null;
    let detached = false;
    let bare = false;

    for (const line of lines) {
      if (line.startsWith("worktree ")) {
        worktreePath = line.slice("worktree ".length);
        continue;
      }

      if (line.startsWith("HEAD ")) {
        head = line.slice("HEAD ".length).trim();
        continue;
      }

      if (line.startsWith("branch ")) {
        const ref = line.slice("branch ".length).trim();
        branch = ref.startsWith("refs/heads/") ? ref.slice("refs/heads/".length) : ref;
        continue;
      }

      if (line === "detached") {
        detached = true;
        continue;
      }

      if (line === "bare") {
        bare = true;
      }
    }

    if (worktreePath) {
      records.push({ path: worktreePath, head, branch, detached, bare });
    }
  }

  return records;
}

function resolveRealPathIfExists(targetPath) {
  try {
    return fs.realpathSync(targetPath);
  } catch {
    return path.resolve(targetPath);
  }
}

function resolveRepository(gitProcess, repositoryInput) {
  if (typeof repositoryInput !== "string" || repositoryInput.trim() === "") {
    throw new WorktreeError("NOT_A_REPOSITORY", "Repository path must not be empty");
  }

  const resolvedInput = path.resolve(repositoryInput);
  if (!fs.existsSync(resolvedInput)) {
    throw new WorktreeError("NOT_A_REPOSITORY", `Path does not exist: ${resolvedInput}`);
  }

  let inputStat;
  try {
    inputStat = fs.statSync(resolvedInput);
  } catch (error) {
    throw new WorktreeError("FILESYSTEM_FAILURE", `Cannot inspect path: ${error.message}`);
  }

  if (!inputStat.isDirectory()) {
    throw new WorktreeError("NOT_A_REPOSITORY", `Path is not a directory: ${resolvedInput}`);
  }

  const probe = gitProcess.run(resolvedInput, ["rev-parse", "--is-bare-repository", "--git-common-dir"]);
  if (probe.status !== 0) {
    throw new WorktreeError("NOT_A_REPOSITORY", summarizeGitOutput(probe.stderr, "Not a git repository"));
  }

  const probeLines = probe.stdout.trim().split(/\r?\n/);
  const isBare = probeLines[0]?.trim() === "true";
  const rawCommonDir = probeLines[1]?.trim();

  if (isBare) {
    throw new WorktreeError("BARE_REPOSITORY", "Bare repositories are not supported");
  }

  const gitCommonDir = resolveRealPathIfExists(path.resolve(resolvedInput, rawCommonDir));
  const listResult = gitProcess.run(resolvedInput, ["worktree", "list", "--porcelain"]);

  if (listResult.status !== 0) {
    throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(listResult.stderr, "Failed to list worktrees"));
  }

  const entries = parsePorcelainWorktrees(listResult.stdout);
  if (entries.length === 0) {
    throw new WorktreeError("NOT_A_REPOSITORY", "Could not determine main repository worktree");
  }

  if (entries[0].bare) {
    throw new WorktreeError("BARE_REPOSITORY", "Bare repositories are not supported");
  }

  const mainRoot = resolveRealPathIfExists(entries[0].path);
  if (mainRoot === gitCommonDir) {
    throw new WorktreeError("NOT_A_REPOSITORY", "Submodules and separate-git-dir roots are not supported");
  }

  return { mainRoot, gitCommonDir };
}

function isManagedWorktreePath(mainRoot, candidatePath) {
  const managedRoot = path.join(mainRoot, ".worktrees");
  const normalizedCandidate = resolveRealPathIfExists(candidatePath);
  const normalizedMain = resolveRealPathIfExists(mainRoot);

  if (normalizedCandidate === normalizedMain) {
    return false;
  }

  const parentDir = path.dirname(normalizedCandidate);
  const normalizedManagedRoot = resolveRealPathIfExists(managedRoot);

  return parentDir === normalizedManagedRoot;
}

function checkWorktreeDirty(gitProcess, worktreePath) {
  if (!fs.existsSync(worktreePath)) {
    return false;
  }

  try {
    const statusResult = gitProcess.run(worktreePath, ["status", "--porcelain"]);
    if (statusResult.status !== 0) {
      return true;
    }

    return statusResult.stdout.replace(/\n$/, "").length > 0;
  } catch (error) {
    if (error instanceof WorktreeError && error.code === "GIT_NOT_AVAILABLE") {
      throw error;
    }

    return true;
  }
}

function listRegisteredWorktrees(gitProcess, repository) {
  const result = gitProcess.run(repository.mainRoot, ["worktree", "list", "--porcelain"]);
  if (result.status !== 0) {
    throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(result.stderr, "Failed to list worktrees"));
  }

  const parsed = parsePorcelainWorktrees(result.stdout);

  return parsed.map((entry) => {
    const existsOnDisk = fs.existsSync(entry.path);
    const canonicalPath = existsOnDisk ? resolveRealPathIfExists(entry.path) : path.resolve(entry.path);
    const managed = isManagedWorktreePath(repository.mainRoot, canonicalPath);
    const dirty = existsOnDisk ? checkWorktreeDirty(gitProcess, canonicalPath) : false;

    return {
      path: canonicalPath,
      branch: entry.branch,
      head: entry.head,
      detached: entry.detached,
      dirty,
      managed,
      missing: !existsOnDisk,
    };
  });
}

function validateWorktreeTargetPath(mainRoot, branchName) {
  const worktreesDir = path.join(mainRoot, ".worktrees");
  const expectedTarget = path.join(worktreesDir, branchName);

  try {
    const worktreesStat = fs.lstatSync(worktreesDir);
    if (worktreesStat.isSymbolicLink() || !worktreesStat.isDirectory()) {
      throw new WorktreeError("PATH_ESCAPES_REPOSITORY", ".worktrees must be a regular directory, not a symlink");
    }

    const realWorktreesDir = fs.realpathSync(worktreesDir);
    if (realWorktreesDir !== worktreesDir) {
      throw new WorktreeError("PATH_ESCAPES_REPOSITORY", ".worktrees resolves outside repository root");
    }
  } catch (error) {
    if (error instanceof WorktreeError) {
      throw error;
    }

    if (error.code !== "ENOENT") {
      throw new WorktreeError("FILESYSTEM_FAILURE", `Cannot inspect .worktrees directory: ${error.message}`);
    }
  }

  try {
    const targetStat = fs.lstatSync(expectedTarget);
    if (targetStat.isSymbolicLink()) {
      throw new WorktreeError("PATH_ESCAPES_REPOSITORY", "Target worktree path must not be a symlink");
    }

    const realTarget = fs.realpathSync(expectedTarget);
    if (path.dirname(realTarget) !== worktreesDir) {
      throw new WorktreeError("PATH_ESCAPES_REPOSITORY", "Target worktree path escapes .worktrees");
    }
  } catch (error) {
    if (error instanceof WorktreeError) {
      throw error;
    }

    if (error.code !== "ENOENT") {
      throw new WorktreeError("FILESYSTEM_FAILURE", `Cannot inspect target worktree path: ${error.message}`);
    }
  }

  return expectedTarget;
}

function referenceExists(gitProcess, repository, fullRef) {
  const result = gitProcess.run(repository.mainRoot, ["show-ref", "--verify", "--quiet", fullRef]);
  if (result.status === 0) {
    return true;
  }

  if (result.status === 1) {
    return false;
  }

  throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(result.stderr, `Failed to verify reference ${fullRef}`));
}

function hasOriginUrl(gitProcess, repository) {
  const result = gitProcess.run(repository.mainRoot, ["config", "--get", "remote.origin.url"]);
  if (result.status === 0) {
    return result.stdout.trim().length > 0;
  }

  if (result.status === 1) {
    return false;
  }

  throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(result.stderr, "Failed to read remote.origin.url"));
}

function isValidGitBranchRef(gitProcess, repository, branchName) {
  if (!branchName || branchName.startsWith("-")) {
    return false;
  }

  const check = gitProcess.run(repository.mainRoot, ["check-ref-format", "--branch", branchName]);
  return check.status === 0;
}

function resolveBase(gitProcess, repository, baseOption) {
  if (baseOption !== undefined) {
    const localRef = toLocalBranchReference(baseOption);
    if (!baseOption || baseOption.startsWith("-") || !referenceExists(gitProcess, repository, localRef)) {
      throw new WorktreeError("BASE_BRANCH_NOT_FOUND", `Local base branch not found: ${JSON.stringify(baseOption)}`);
    }

    return {
      isRemoteDefault: false,
      label: baseOption,
      startRef: localRef,
      remoteBranch: null,
    };
  }

  const symbolic = gitProcess.run(repository.mainRoot, ["symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"]);
  let defaultBranch = null;

  if (symbolic.status === 0) {
    const ref = symbolic.stdout.trim();
    if (ref.startsWith("refs/remotes/origin/")) {
      defaultBranch = ref.slice("refs/remotes/origin/".length);
    }
  }

  if (!defaultBranch) {
    if (!hasOriginUrl(gitProcess, repository)) {
      throw new WorktreeError("DEFAULT_REFERENCE_UNAVAILABLE", "remote.origin.url is not configured");
    }

    const lsRemote = gitProcess.run(repository.mainRoot, ["ls-remote", "--symref", "origin", "HEAD"]);
    if (lsRemote.status !== 0) {
      throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(lsRemote.stderr, "Failed to query origin HEAD"));
    }

    const refLine = lsRemote.stdout.split(/\r?\n/).find((line) => line.startsWith("ref: "));
    if (refLine) {
      const match = refLine.match(/^ref:\s+refs\/heads\/([^\t\s]+)/);
      if (match) {
        defaultBranch = match[1];
      }
    }
  }

  if (!defaultBranch || !isValidGitBranchRef(gitProcess, repository, defaultBranch)) {
    throw new WorktreeError("DEFAULT_REFERENCE_UNAVAILABLE", "Unable to determine valid origin default branch");
  }

  return {
    isRemoteDefault: true,
    label: `origin/${defaultBranch}`,
    startRef: toOriginReference(defaultBranch),
    remoteBranch: defaultBranch,
  };
}

function shouldRetryFetchError(stderr) {
  const tail = stderr.length > STDERR_INSPECT_TAIL_BYTES ? stderr.slice(-STDERR_INSPECT_TAIL_BYTES) : stderr;

  for (const line of tail.split(/\r?\n/)) {
    const lowered = line.toLowerCase();
    if (lowered.includes("cannot lock ref")) {
      return true;
    }

    if (lowered.includes("unable to create") && lowered.includes(".lock")) {
      return true;
    }
  }

  return false;
}

function fetchOriginBranch(gitProcess, repository, branchName) {
  for (let attempt = 1; attempt <= 2; attempt += 1) {
    const result = gitProcess.run(repository.mainRoot, ["fetch", "--", "origin", branchName]);
    if (result.status === 0) {
      return;
    }

    if (attempt === 1 && shouldRetryFetchError(result.stderr)) {
      sleepSynchronously(200);
      continue;
    }

    throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(result.stderr, `git fetch origin ${branchName} failed`));
  }
}

function parseLockContent(raw) {
  const trimmed = raw.trim();
  const match = trimmed.match(/^([0-9]+)\s+([0-9]+)$/);
  if (!match) {
    return null;
  }

  return { pid: Number(match[1]), timestamp: Number(match[2]) };
}

function isPidAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) {
    return false;
  }

  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    if (error.code === "ESRCH") {
      return false;
    }

    return true;
  }
}

function isLockStale(lockPath) {
  let stat;
  let content;

  try {
    stat = fs.lstatSync(lockPath);
    content = fs.readFileSync(lockPath, "utf8");
  } catch {
    return { stale: false, stat: null, content: null };
  }

  const parsed = parseLockContent(content);
  if (!parsed) {
    const ageMs = Date.now() - stat.mtimeMs;
    return { stale: ageMs > EMPTY_LOCK_STALE_MILLISECONDS, stat, content, pid: null };
  }

  return { stale: !isPidAlive(parsed.pid), stat, content, pid: parsed.pid };
}

function tryCreateExclusiveLock(lockPath) {
  let fd;

  try {
    fd = fs.openSync(lockPath, fs.constants.O_CREAT | fs.constants.O_EXCL | fs.constants.O_WRONLY, 0o600);
  } catch (error) {
    if (error.code === "EEXIST") {
      return null;
    }

    throw new WorktreeError("FILESYSTEM_FAILURE", `Cannot create lock ${lockPath}: ${error.message}`);
  }

  try {
    const payload = `${process.pid} ${Date.now()}\n`;
    fs.writeFileSync(fd, payload, "utf8");
    const fdStat = fs.fstatSync(fd);
    fs.closeSync(fd);
    fd = null;

    const pathStat = fs.lstatSync(lockPath);
    if (fdStat.dev !== pathStat.dev || fdStat.ino !== pathStat.ino) {
      return null;
    }

    return { dev: fdStat.dev, ino: fdStat.ino };
  } catch {
    if (fd !== null) {
      try {
        fs.closeSync(fd);
      } catch {}
    }

    return null;
  }
}

function releaseLockQuietly(lockPath, identity) {
  if (!identity) {
    return;
  }

  try {
    const current = fs.lstatSync(lockPath);
    if (current.dev === identity.dev && current.ino === identity.ino) {
      fs.unlinkSync(lockPath);
    }
  } catch {}
}

function tryReclaimStaleLock(lockPath) {
  const reclaimPath = `${lockPath}.reclaim`;
  const reclaimState = isLockStale(reclaimPath);

  if (reclaimState.stale && reclaimState.stat) {
    try {
      const current = fs.lstatSync(reclaimPath);
      if (current.dev === reclaimState.stat.dev && current.ino === reclaimState.stat.ino) {
        fs.unlinkSync(reclaimPath);
      }
    } catch {}
  }

  const reclaimIdentity = tryCreateExclusiveLock(reclaimPath);
  if (!reclaimIdentity) {
    return;
  }

  try {
    const check = isLockStale(lockPath);
    if (!check.stale || !check.stat) {
      return;
    }

    const recheckStat = fs.lstatSync(lockPath);
    const recheckContent = fs.readFileSync(lockPath, "utf8");
    if (
      recheckStat.dev === check.stat.dev &&
      recheckStat.ino === check.stat.ino &&
      recheckContent === check.content
    ) {
      fs.unlinkSync(lockPath);
    }
  } catch {} finally {
    releaseLockQuietly(reclaimPath, reclaimIdentity);
  }
}

function runWithRepositoryLock(gitCommonDir, action) {
  const lockPath = path.join(gitCommonDir, "worktree-helper.lock");
  const deadline = performance.now() + LOCK_TIMEOUT_MILLISECONDS;
  let lockIdentity = null;

  while (true) {
    if (performance.now() >= deadline) {
      const info = isLockStale(lockPath);
      const ownerLabel = info.pid ? `PID ${info.pid}` : "unknown owner";
      throw new WorktreeError("LOCK_TIMEOUT", `Timed out acquiring repository lock ${lockPath} (${ownerLabel})`);
    }

    lockIdentity = tryCreateExclusiveLock(lockPath);
    if (lockIdentity) {
      break;
    }

    const status = isLockStale(lockPath);
    if (status.stale) {
      tryReclaimStaleLock(lockPath);
      continue;
    }

    sleepSynchronously(LOCK_POLL_INTERVAL_MILLISECONDS);
  }

  try {
    return action();
  } finally {
    releaseLockQuietly(lockPath, lockIdentity);
  }
}

function ensureLocalExcludes(gitCommonDir) {
  const infoDir = path.join(gitCommonDir, "info");
  const excludeFile = path.join(infoDir, "exclude");

  try {
    const infoStat = fs.lstatSync(infoDir);
    if (infoStat.isSymbolicLink() || !infoStat.isDirectory()) {
      throw new WorktreeError("UNSAFE_EXCLUDE_FILE", "git info directory is unsafe or a symlink");
    }
  } catch (error) {
    if (error instanceof WorktreeError) {
      throw error;
    }

    if (error.code === "ENOENT") {
      fs.mkdirSync(infoDir, { recursive: true });
    } else {
      throw new WorktreeError("UNSAFE_EXCLUDE_FILE", `Cannot inspect git info directory: ${error.message}`);
    }
  }

  let existingBytes = Buffer.alloc(0);
  let fileExists = false;

  try {
    const fd = fs.openSync(excludeFile, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
    try {
      const stat = fs.fstatSync(fd);
      if (!stat.isFile()) {
        throw new WorktreeError("UNSAFE_EXCLUDE_FILE", "info/exclude is not a regular file");
      }

      if (stat.size > EXCLUDE_MAX_BYTES) {
        throw new WorktreeError("UNSAFE_EXCLUDE_FILE", "info/exclude exceeds 1 MiB limit");
      }

      existingBytes = fs.readFileSync(fd);
      fileExists = true;
    } finally {
      fs.closeSync(fd);
    }
  } catch (error) {
    if (error instanceof WorktreeError) {
      throw error;
    }

    if (isSymbolicLinkRefusal(error)) {
      throw new WorktreeError("UNSAFE_EXCLUDE_FILE", "info/exclude must not be a symlink");
    }

    if (error.code !== "ENOENT") {
      throw new WorktreeError("UNSAFE_EXCLUDE_FILE", `Cannot read info/exclude: ${error.message}`);
    }
  }

  const requiredLines = [".worktrees/", "graphify-out/"];
  const existingLines = new Set(
    existingBytes
      .toString("latin1")
      .split(/\r?\n/)
      .map((line) => line.trim()),
  );

  const missingLines = requiredLines.filter((line) => !existingLines.has(line));
  if (missingLines.length === 0) {
    return;
  }

  const needsLeadingNewline = existingBytes.length > 0 && existingBytes[existingBytes.length - 1] !== 0x0a;
  const appendText = `${needsLeadingNewline ? "\n" : ""}${missingLines.join("\n")}\n`;
  const flags =
    (fileExists ? fs.constants.O_WRONLY | fs.constants.O_APPEND : fs.constants.O_CREAT | fs.constants.O_EXCL | fs.constants.O_WRONLY) |
    (fs.constants.O_NOFOLLOW || 0);

  try {
    const fd = fs.openSync(excludeFile, flags, 0o644);
    try {
      const stat = fs.fstatSync(fd);
      if (!stat.isFile()) {
        throw new WorktreeError("UNSAFE_EXCLUDE_FILE", "info/exclude is not a regular file");
      }

      fs.writeFileSync(fd, Buffer.from(appendText, "utf8"));
    } finally {
      fs.closeSync(fd);
    }
  } catch (error) {
    if (error instanceof WorktreeError) {
      throw error;
    }

    if (isSymbolicLinkRefusal(error)) {
      throw new WorktreeError("UNSAFE_EXCLUDE_FILE", "info/exclude must not be a symlink");
    }

    throw new WorktreeError("UNSAFE_EXCLUDE_FILE", `Cannot update info/exclude: ${error.message}`);
  }
}

function classifyExistingState(gitProcess, repository, branchName, targetPath, reuseRequested) {
  const localRef = toLocalBranchReference(branchName);
  const branchExists = referenceExists(gitProcess, repository, localRef);
  const pathExists = fs.existsSync(targetPath);

  if (!branchExists && !pathExists) {
    return "fresh";
  }

  if (reuseRequested) {
    const registered = listRegisteredWorktrees(gitProcess, repository);
    const matching = registered.find((record) => record.path === targetPath);

    if (matching && !matching.missing && matching.branch === branchName) {
      return "reused";
    }

    throw new WorktreeError(
      "REUSE_MISMATCH",
      `Cannot reuse ${branchName}: existing branch or path does not match a live registered worktree at ${targetPath}`,
    );
  }

  if (branchExists) {
    throw new WorktreeError("BRANCH_ALREADY_EXISTS", `Branch already exists: ${branchName}`);
  }

  throw new WorktreeError("WORKTREE_PATH_EXISTS", `Worktree path already exists: ${targetPath}`);
}

function executeCreate(gitProcess, options) {
  const branchName = options.branch;
  validateCreateBranchName(branchName);

  const repository = resolveRepository(gitProcess, options.repository);
  if (!isValidGitBranchRef(gitProcess, repository, branchName)) {
    throw new WorktreeError("INVALID_BRANCH_NAME", `git check-ref-format rejected branch: ${JSON.stringify(branchName)}`);
  }

  const base = resolveBase(gitProcess, repository, options.base);
  const targetPath = validateWorktreeTargetPath(repository.mainRoot, branchName);
  const initialState = classifyExistingState(gitProcess, repository, branchName, targetPath, Boolean(options.reuse));

  if (initialState === "reused" && !options["dry-run"]) {
    return {
      command: "create",
      result: "reused",
      repository: repository.mainRoot,
      branch: branchName,
      base: base.label,
      worktree: targetPath,
    };
  }

  if (base.isRemoteDefault && initialState === "fresh") {
    if (!options["no-fetch"] && !options["dry-run"]) {
      fetchOriginBranch(gitProcess, repository, base.remoteBranch);
    }

    if (!referenceExists(gitProcess, repository, base.startRef)) {
      throw new WorktreeError("DEFAULT_REFERENCE_UNAVAILABLE", `Remote start reference not found locally: ${base.label}`);
    }
  }

  if (options["dry-run"]) {
    return {
      command: "create",
      result: "dry-run",
      repository: repository.mainRoot,
      branch: branchName,
      base: base.label,
      worktree: targetPath,
    };
  }

  return runWithRepositoryLock(repository.gitCommonDir, () => {
    const lockedState = classifyExistingState(gitProcess, repository, branchName, targetPath, Boolean(options.reuse));
    if (lockedState === "reused") {
      return {
        command: "create",
        result: "reused",
        repository: repository.mainRoot,
        branch: branchName,
        base: base.label,
        worktree: targetPath,
      };
    }

    ensureLocalExcludes(repository.gitCommonDir);
    fs.mkdirSync(path.join(repository.mainRoot, ".worktrees"), { recursive: true });

    const addResult = gitProcess.run(repository.mainRoot, [
      "-c",
      "branch.autoSetupMerge=true",
      "worktree",
      "add",
      "-b",
      branchName,
      "--",
      targetPath,
      base.startRef,
    ]);

    if (addResult.status !== 0) {
      const lowered = addResult.stderr.toLowerCase();
      const isAlreadyExists =
        lowered.includes("already exists") ||
        lowered.includes("already checked out") ||
        lowered.includes("is already used by worktree");

      if (isAlreadyExists) {
        throw new WorktreeError("BRANCH_ALREADY_EXISTS", summarizeGitOutput(addResult.stderr, `Branch ${branchName} already exists`));
      }

      const originalMessage = summarizeGitOutput(addResult.stderr, "git worktree add failed");
      const branchNowExists = referenceExists(gitProcess, repository, toLocalBranchReference(branchName));
      const inUse = listRegisteredWorktrees(gitProcess, repository).some((record) => record.branch === branchName);

      if (branchNowExists && !inUse) {
        const comp = gitProcess.run(repository.mainRoot, ["branch", "-d", "--", branchName]);
        if (comp.status !== 0) {
          const compMsg = summarizeGitOutput(comp.stderr, "git branch -d failed");
          throw new WorktreeError(
            "GIT_FAILURE",
            `${originalMessage} The branch ${branchName} created by this run was left behind: ${compMsg}.`,
          );
        }
      }

      throw new WorktreeError("GIT_FAILURE", originalMessage);
    }

    return {
      command: "create",
      result: "created",
      repository: repository.mainRoot,
      branch: branchName,
      base: base.label,
      worktree: targetPath,
    };
  });
}

function executeList(gitProcess, options) {
  const repository = resolveRepository(gitProcess, options.repository);
  const worktrees = listRegisteredWorktrees(gitProcess, repository);

  return {
    command: "list",
    repository: repository.mainRoot,
    worktrees,
  };
}

function executeRemove(gitProcess, options) {
  if (options.confirm !== options.branch) {
    throw new WorktreeError("CONFIRMATION_MISMATCH", "--confirm must match --branch exactly");
  }

  const branchName = options.branch;
  validateRemoveBranchName(branchName);

  const repository = resolveRepository(gitProcess, options.repository);

  return runWithRepositoryLock(repository.gitCommonDir, () => {
    const targetPath = validateWorktreeTargetPath(repository.mainRoot, branchName);
    const registered = listRegisteredWorktrees(gitProcess, repository);
    const matching = registered.find((record) => record.path === targetPath && record.managed);

    if (!matching) {
      throw new WorktreeError("WORKTREE_NOT_FOUND", `Managed worktree not found for branch ${branchName}`);
    }

    if (!matching.missing && matching.dirty) {
      throw new WorktreeError("WORKTREE_DIRTY", `Worktree has uncommitted or untracked files: ${targetPath}`);
    }

    const removeResult = gitProcess.run(repository.mainRoot, ["worktree", "remove", "--", targetPath]);
    if (removeResult.status !== 0) {
      const lowered = removeResult.stderr.toLowerCase();
      if (lowered.includes("modified or untracked files") || lowered.includes("contains modified")) {
        throw new WorktreeError("WORKTREE_DIRTY", `Worktree has modified or untracked files: ${targetPath}`);
      }

      throw new WorktreeError("GIT_FAILURE", summarizeGitOutput(removeResult.stderr, "git worktree remove failed"));
    }

    let branchDeleted = false;

    if (options["delete-branch"]) {
      const deleteResult = gitProcess.run(repository.mainRoot, ["branch", "-d", "--", branchName]);
      if (deleteResult.status !== 0) {
        const lowered = deleteResult.stderr.toLowerCase();
        if (lowered.includes("not fully merged")) {
          throw new WorktreeError(
            "BRANCH_NOT_MERGED",
            `Branch ${branchName} is not fully merged`,
            { worktree_removed: true },
          );
        }

        throw new WorktreeError(
          "GIT_FAILURE",
          summarizeGitOutput(deleteResult.stderr, `git branch -d ${branchName} failed`),
          { worktree_removed: true },
        );
      }

      branchDeleted = true;
    }

    return {
      command: "remove",
      result: "removed",
      repository: repository.mainRoot,
      branch: branchName,
      worktree: targetPath,
      worktree_removed: true,
      branch_deleted: branchDeleted,
    };
  });
}

function rejectDuplicateOptions(rawArgs) {
  const seen = new Set();

  for (const token of rawArgs) {
    if (!token.startsWith("--") || token === "--") {
      continue;
    }

    const name = token.includes("=") ? token.slice(2, token.indexOf("=")) : token.slice(2);
    if (seen.has(name)) {
      throw new TypeError(`Duplicate option: --${name}`);
    }

    seen.add(name);
  }
}

function parseCommandOptions(command, rawArgs) {
  rejectDuplicateOptions(rawArgs);

  const optionSpecs = {
    create: {
      repository: { type: "string" },
      branch: { type: "string" },
      base: { type: "string" },
      reuse: { type: "boolean", default: false },
      "dry-run": { type: "boolean", default: false },
      "no-fetch": { type: "boolean", default: false },
    },
    list: {
      repository: { type: "string" },
    },
    remove: {
      repository: { type: "string" },
      branch: { type: "string" },
      confirm: { type: "string" },
      "delete-branch": { type: "boolean", default: false },
    },
  };

  const spec = optionSpecs[command];
  const parsed = parseArgs({
    args: rawArgs,
    options: spec,
    strict: true,
    allowPositionals: false,
  });

  if (parsed.values.repository === undefined) {
    throw new TypeError("Missing required option: --repository");
  }

  if ((command === "create" || command === "remove") && parsed.values.branch === undefined) {
    throw new TypeError("Missing required option: --branch");
  }

  if (command === "remove" && parsed.values.confirm === undefined) {
    throw new TypeError("Missing required option: --confirm");
  }

  return parsed.values;
}

function main() {
  const command = process.argv[2];
  const restArgs = process.argv.slice(3);

  if (!["create", "list", "remove"].includes(command)) {
    process.stderr.write(`${USAGE_SYNOPSIS}\n`);
    process.exit(2);
  }

  let options;
  try {
    options = parseCommandOptions(command, restArgs);
  } catch (error) {
    process.stderr.write(`${sanitizeOutputMessage(error.message)}\n${USAGE_SYNOPSIS}\n`);
    process.exit(2);
  }

  const gitProcess = new GitProcess();

  try {
    let payload;
    if (command === "create") {
      payload = executeCreate(gitProcess, options);
    } else if (command === "list") {
      payload = executeList(gitProcess, options);
    } else {
      payload = executeRemove(gitProcess, options);
    }

    process.stdout.write(`${JSON.stringify(payload)}\n`);
    process.exit(0);
  } catch (error) {
    if (error instanceof WorktreeError) {
      const sanitized = sanitizeOutputMessage(error.message);
      const exitCode = ERROR_EXIT_CODES[error.code] ?? 6;
      const body = {
        command,
        result: "error",
        error_code: error.code,
        message: sanitized,
        ...error.extras,
      };
      process.stdout.write(`${JSON.stringify(body)}\n`);
      process.stderr.write(`${sanitized}\n`);
      process.exit(exitCode);
    }

    const fixedMessage = "Unexpected git or filesystem failure";
    const body = {
      command,
      result: "error",
      error_code: "GIT_FAILURE",
      message: fixedMessage,
    };
    process.stdout.write(`${JSON.stringify(body)}\n`);
    process.stderr.write(`${sanitizeOutputMessage(`${error?.name || "Error"}: ${error?.message || String(error)}`)}\n`);
    process.exit(6);
  }
}

const isDirectExecution =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);

if (isDirectExecution) {
  main();
}
