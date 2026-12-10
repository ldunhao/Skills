import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  escapeControlCharacters,
  redactSensitiveText,
  validateCreateBranchName,
} from "./dist/worktree.js";

const HELPER_PATH = path.resolve(path.dirname(new URL(import.meta.url).pathname), "dist", "worktree.js");

function runGit(cwd, args) {
  const result = spawnSync("git", args, { cwd, encoding: "utf8" });
  assert.equal(result.status, 0, `git ${args.join(" ")} failed: ${result.stderr}`);
  return result.stdout.trim();
}

function runHelper(args) {
  const result = spawnSync(process.execPath, [HELPER_PATH, ...args], { encoding: "utf8" });
  const stdout = (result.stdout || "").trim();
  const json = stdout ? JSON.parse(stdout) : null;
  return { status: result.status, json, stdout, stderr: result.stderr || "" };
}

function createTempGitWorkspace() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "wt-test-"));
  const originDir = path.join(root, "origin.git");
  const cloneDir = path.join(root, "repo");

  fs.mkdirSync(originDir, { recursive: true });
  runGit(originDir, ["init", "--bare", "-b", "main"]);
  runGit(root, ["clone", originDir, cloneDir]);
  runGit(cloneDir, ["config", "user.name", "Test User"]);
  runGit(cloneDir, ["config", "user.email", "test@example.com"]);
  fs.writeFileSync(path.join(cloneDir, "README.md"), "hello\n");
  runGit(cloneDir, ["add", "README.md"]);
  runGit(cloneDir, ["commit", "-m", "initial"]);
  runGit(cloneDir, ["push", "-u", "origin", "main"]);
  runGit(cloneDir, ["remote", "set-head", "origin", "main"]);

  return { root, originDir, cloneDir };
}

test("branch name validation enforces create contract rules", () => {
  validateCreateBranchName("feature-PROJ-123-add-filter-a1b2c3");
  validateCreateBranchName("fix-null-check-d4e5f6");
  validateCreateBranchName("hotfix-PROJ-99");

  assert.throws(() => validateCreateBranchName("feature-"), { code: "INVALID_BRANCH_NAME" });
  assert.throws(() => validateCreateBranchName("fix-"), { code: "INVALID_BRANCH_NAME" });
  assert.throws(() => validateCreateBranchName("hotfix-PROJ-99-extra"), { code: "INVALID_BRANCH_NAME" });
  assert.throws(() => validateCreateBranchName("feature-UpperCase-a1b2c3"), { code: "INVALID_BRANCH_NAME" });
  assert.throws(() => validateCreateBranchName("feature/slash"), { code: "INVALID_BRANCH_NAME" });
  assert.throws(() => validateCreateBranchName("other-branch"), { code: "INVALID_BRANCH_NAME" });
});

test("redaction and control character escaping sanitize output safely", () => {
  const cleaned = escapeControlCharacters(
    redactSensitiveText("https://user:pass@host/repo?token=abc#frag\nBearer tok123 glpat-secret123\x00"),
  );

  assert.equal(cleaned.includes("pass"), false);
  assert.equal(cleaned.includes("token=abc"), false);
  assert.equal(cleaned.includes("tok123"), false);
  assert.equal(cleaned.includes("secret123"), false);
  assert.equal(cleaned.includes("\\n"), true);
  assert.equal(cleaned.includes("\\x00"), true);
});

test("create, dry-run, reuse, list, stacked base, dirty refusal, and remove end-to-end", () => {
  const { root, cloneDir } = createTempGitWorkspace();

  try {
    const branch = "feature-PROJ-123-demo-a1b2c3";

    const dryRun = runHelper(["create", "--repository", cloneDir, "--branch", branch, "--dry-run"]);
    assert.equal(dryRun.status, 0);
    assert.equal(dryRun.json.result, "dry-run");
    assert.equal(dryRun.json.base, "origin/main");
    assert.equal(fs.existsSync(dryRun.json.worktree), false);

    const created = runHelper(["create", "--repository", cloneDir, "--branch", branch]);
    assert.equal(created.status, 0);
    assert.equal(created.json.result, "created");
    assert.equal(fs.existsSync(created.json.worktree), true);

    const excludeContent = fs.readFileSync(path.join(cloneDir, ".git", "info", "exclude"), "utf8");
    assert.equal(excludeContent.includes(".worktrees/"), true);
    assert.equal(excludeContent.includes("graphify-out/"), true);

    const duplicate = runHelper(["create", "--repository", cloneDir, "--branch", branch]);
    assert.equal(duplicate.status, 4);
    assert.equal(duplicate.json.error_code, "BRANCH_ALREADY_EXISTS");

    const reused = runHelper(["create", "--repository", cloneDir, "--branch", branch, "--reuse"]);
    assert.equal(reused.status, 0);
    assert.equal(reused.json.result, "reused");

    const listed = runHelper(["list", "--repository", cloneDir]);
    assert.equal(listed.status, 0);
    assert.equal("result" in listed.json, false);
    const managedEntry = listed.json.worktrees.find((item) => item.branch === branch);
    assert.equal(managedEntry.managed, true);
    assert.equal(managedEntry.dirty, false);
    assert.equal(managedEntry.missing, false);

    const stackedBranch = "feature-PROJ-124-child-d4e5f6";
    const stacked = runHelper(["create", "--repository", cloneDir, "--branch", stackedBranch, "--base", branch]);
    assert.equal(stacked.status, 0);
    assert.equal(stacked.json.base, branch);

    const removeStacked = runHelper([
      "remove",
      "--repository",
      cloneDir,
      "--branch",
      stackedBranch,
      "--confirm",
      stackedBranch,
      "--delete-branch",
    ]);
    assert.equal(removeStacked.status, 0);
    assert.equal(removeStacked.json.worktree_removed, true);
    assert.equal(removeStacked.json.branch_deleted, true);

    fs.writeFileSync(path.join(created.json.worktree, "dirty.txt"), "uncommitted\n");
    const dirtyRemove = runHelper(["remove", "--repository", cloneDir, "--branch", branch, "--confirm", branch]);
    assert.equal(dirtyRemove.status, 5);
    assert.equal(dirtyRemove.json.error_code, "WORKTREE_DIRTY");

    fs.unlinkSync(path.join(created.json.worktree, "dirty.txt"));
    const mismatchConfirm = runHelper(["remove", "--repository", cloneDir, "--branch", branch, "--confirm", "wrong"]);
    assert.equal(mismatchConfirm.status, 5);
    assert.equal(mismatchConfirm.json.error_code, "CONFIRMATION_MISMATCH");

    const cleanRemove = runHelper([
      "remove",
      "--repository",
      cloneDir,
      "--branch",
      branch,
      "--confirm",
      branch,
      "--delete-branch",
    ]);
    assert.equal(cleanRemove.status, 0);
    assert.equal(cleanRemove.json.result, "removed");
    assert.equal(cleanRemove.json.branch_deleted, true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("stale PID lock is reclaimed automatically during create", () => {
  const { root, cloneDir } = createTempGitWorkspace();

  try {
    const lockPath = path.join(cloneDir, ".git", "worktree-helper.lock");
    fs.writeFileSync(lockPath, "99999999 1700000000000\n", "utf8");

    const branch = "fix-PROJ-55-lock-reclaim-123456";
    const created = runHelper(["create", "--repository", cloneDir, "--branch", branch]);
    assert.equal(created.status, 0);
    assert.equal(created.json.result, "created");
    assert.equal(fs.existsSync(lockPath), false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("empty required option values return contract errors instead of usage errors", () => {
  const { root, cloneDir } = createTempGitWorkspace();

  try {
    const emptyRepo = runHelper(["list", "--repository="]);
    assert.equal(emptyRepo.status, 3);
    assert.equal(emptyRepo.json.error_code, "NOT_A_REPOSITORY");

    const emptyBranch = runHelper(["create", "--repository", cloneDir, "--branch="]);
    assert.equal(emptyBranch.status, 2);
    assert.equal(emptyBranch.json.error_code, "INVALID_BRANCH_NAME");

    const emptyBase = runHelper(["create", "--repository", cloneDir, "--branch", "fix-ok-123456", "--base="]);
    assert.equal(emptyBase.status, 3);
    assert.equal(emptyBase.json.error_code, "BASE_BRANCH_NOT_FOUND");
    assert.equal(emptyBase.json.message.includes('""'), true);

    const helpUsage = runHelper(["list", "--help"]);
    assert.equal(helpUsage.status, 2);
    assert.equal(helpUsage.stdout, "");
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
