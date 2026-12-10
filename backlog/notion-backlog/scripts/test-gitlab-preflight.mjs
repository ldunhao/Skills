import assert from "node:assert/strict";
import test from "node:test";
import {
  extractFailingLines,
  isBotUsername,
  parseMrUrl,
  redactSensitiveText,
  summarizeMrPayload,
} from "./gitlab-preflight.mjs";

test("redactSensitiveText masks credentials, bearer tokens, and known prefixes", () => {
  const raw = "fatal: https://alice:supersecret@gitlab.example.com/repo.git Bearer abc.def-123 glpat-999999 ntn_secret123";
  const cleaned = redactSensitiveText(raw);

  assert.equal(cleaned.includes("supersecret"), false);
  assert.equal(cleaned.includes("abc.def-123"), false);
  assert.equal(cleaned.includes("999999"), false);
  assert.equal(cleaned.includes("secret123"), false);
  assert.match(cleaned, /:\/\/\*\*\*@gitlab\.example\.com/);
  assert.match(cleaned, /Bearer \*\*\*/);
  assert.match(cleaned, /glpat-\*\*\*/);
});

test("isBotUsername detects GitLab project and group bot tokens only", () => {
  assert.equal(isBotUsername("project_1234_bot_abc"), true);
  assert.equal(isBotUsername("group_42_bot"), true);
  assert.equal(isBotUsername("ldunhao"), false);
  assert.equal(isBotUsername("robot_user"), false);
});

test("parseMrUrl extracts nested group/subgroup/project path and iid", () => {
  const parsed = parseMrUrl("https://gitlab.example.com/org/team/service/-/merge_requests/128");

  assert.deepEqual(parsed, { repo: "org/team/service", iid: 128 });
  assert.equal(parseMrUrl("https://gitlab.example.com/org/team/service"), null);
});

test("extractFailingLines keeps error lines and tail within cap while redacting secrets", () => {
  const noise = Array.from({ length: 60 }, (_, index) => `info step ${index}`).join("\n");
  const trace = `${noise}\nERROR: token glpat-secret123 rejected\nAssertionError: expected 200 got 500\nexit code 1`;
  const lines = extractFailingLines(trace, 10);

  assert.equal(lines.length <= 10, true);
  assert.equal(lines.some((line) => line.includes("glpat-***")), true);
  assert.equal(lines.some((line) => line.includes("AssertionError")), true);
  assert.equal(lines.some((line) => line.includes("secret123")), false);
});

test("summarizeMrPayload returns compact fields with 7-char prefixes", () => {
  const summary = summarizeMrPayload({
    iid: 55,
    state: "opened",
    draft: true,
    sha: "abcdef1234567890",
    source_branch: "feature-PROJ-123-demo-112233",
    target_branch: "main",
    diff_refs: { base_sha: "9876543210fedcba" },
    detailed_merge_status: "mergeable",
    web_url: "https://gitlab.example.com/org/app/-/merge_requests/55",
    head_pipeline: { id: 900, status: "failed", web_url: "https://gitlab.example.com/p/900" },
  });

  assert.equal(summary.sha7, "abcdef1");
  assert.equal(summary.base7, "9876543");
  assert.equal(summary.head_pipeline.status, "failed");
});
