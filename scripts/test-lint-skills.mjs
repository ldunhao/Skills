import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { lintRepository, parseFrontmatter } from "./lint-skills.mjs";

test("parseFrontmatter extracts yaml keys cleanly", () => {
  const fm = parseFrontmatter("---\nname: demo\ndescription: Short text.\ndisable-model-invocation: true\n---\n# Body");

  assert.deepEqual(fm, {
    name: "demo",
    description: "Short text.",
    "disable-model-invocation": "true",
  });
});

test("lintRepository flags missing error recovery, duplicate boilerplate, and missing disable-model-invocation", () => {
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "skill-lint-"));
  const skillDir = path.join(tempDir, "workflow", "implement");
  fs.mkdirSync(skillDir, { recursive: true });
  fs.writeFileSync(
    path.join(skillDir, "SKILL.md"),
    "---\nname: implement\ndescription: Test skill.\n---\n## Shared model routing\nBody without error recovery.\n",
  );

  const report = lintRepository(tempDir);

  assert.equal(report.ok, false);
  assert.equal(report.errors.some((msg) => msg.includes("disable-model-invocation")), true);
  assert.equal(report.errors.some((msg) => msg.includes("duplicated global boilerplate")), true);
  assert.equal(report.errors.some((msg) => msg.includes("Error recovery")), true);

  fs.rmSync(tempDir, { recursive: true, force: true });
});

test("lintRepository passes on the actual Skills repository", () => {
  const repoRoot = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
  const report = lintRepository(repoRoot);

  assert.equal(report.ok, true, `Expected lint to pass, got errors: ${report.errors.join("; ")}`);
  assert.equal(report.skillsChecked >= 11, true);
});
