---
name: log-papercut
description: Log agent friction, broken flags, or wasted token loops to ~/.agents/papercuts.jsonl. Explicit /log-papercut or $log-papercut only.
argument-hint: "<short description of the friction or failure>"
disable-model-invocation: true
---

# Log Papercut

Capture concrete workflow friction (inspired by Uber's continuous skill-improvement flywheel) in `~/.agents/papercuts.jsonl` without bloating chat context.

## When to run

- An agent hit a broken CLI flag, missing preflight check, silent error, infinite retry loop, wrong skill trigger, or wasted turns due to unclear instructions.
- Never log secrets, tokens, customer data, or raw `.env` contents.

## Steps

1. Inspect the current failure or user note and extract:
   - `skill`: skill or agent name involved (or `"global"`).
   - `category`: one of `wrong_trigger | token_waste | broken_command | stale_doc | loop | missing_guardrail | other`.
   - `symptom`: 1–2 sentences describing what went wrong (redacting any credentials or URLs with tokens).
   - `suggested_fix`: concrete change to a skill, script, hook, or eval case.
   - `turns_wasted`: approximate integer count of wasted turns (optional).
2. Append one JSON line to `~/.agents/papercuts.jsonl` (creating `~/.agents/` if absent):

```bash
mkdir -p ~/.agents
node -e '
const fs = require("node:fs");
const entry = {
  timestamp: new Date().toISOString(),
  skill: process.argv[1],
  category: process.argv[2],
  symptom: process.argv[3],
  suggested_fix: process.argv[4],
  turns_wasted: Number(process.argv[5] || 0)
};
fs.appendFileSync(process.env.HOME + "/.agents/papercuts.jsonl", JSON.stringify(entry) + "\n");
' "<skill>" "<category>" "<symptom>" "<suggested_fix>" "<turns_wasted>"
```

3. Reply in 2 lines confirming the logged entry and whether an eval case should be added under `evals/`.

## Error recovery

| Failure condition | Recovery action |
| --- | --- |
| `node` unavailable on PATH | Fall back to `python3 -c` with `json.dumps` appending to `~/.agents/papercuts.jsonl`. |
| `~/.agents/` not writable (sandbox) | Print the single JSON line cleanly in chat so the user can append it outside the sandbox. |
