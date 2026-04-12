---
name: android_crash_triage
description: Triage and classify crashes from Android Jazzer fuzz runs.
compatibility: opencode
metadata:
  stage: crash-triage
  owner: sherpa
  target_runtime: android
---

## What this skill does
Analyze crash artifacts from Android Jazzer fuzz runs and classify each crash.

## When to use this skill
Use this skill in the `android_crash_triage` stage after `android_run` reports crashes.

## Required inputs
- `fuzz/output/android/run_result.json` -- Run result with crash info
- Crash artifacts in `fuzz/output/android/crashes/` (crash files + Java reproducers)
- `fuzz/targets.json` -- Target definitions
- MCP tools from Android_jazzer_mcp (if crash files need to be re-pulled)

## Required outputs
- `fuzz/output/android/crash_report.json` -- Classified crash report

## Workflow
1. Read `fuzz/output/android/run_result.json` to understand what happened.
2. Read crash artifacts from `fuzz/output/android/crashes/`:
   - Binary crash files (e.g., `crash-d56397f128815f6bf2992cb8bb109b905daa56a1`).
   - Java reproducer files (e.g., `Crash_d56397f128815f6bf2992cb8bb109b905daa56a1.java`).
3. Analyze each crash:
   - Read the Java reproducer to understand the crash path.
   - Determine if the crash is in the harness code or the target library.
   - Classify as one of: `harness_bug`, `upstream_bug`, `inconclusive`.
4. Produce `fuzz/output/android/crash_report.json`:
   ```json
   {
     "crashes": [
       {
         "artifact": "crash-...",
         "reproducer": "Crash_....java",
         "exception_type": "java.lang.RuntimeException",
         "stack_trace": "...",
         "classification": "harness_bug|upstream_bug|inconclusive",
         "dedup_token": "...",
         "summary": "..."
       }
     ],
     "total_crashes": 1,
     "unique_crashes": 1,
     "recommendation": "rebuild|stop|report"
   }
   ```

## Crash classification rules

- **harness_bug**: The crash occurs in harness-generated code (the fuzzer harness itself), not in the target library. Fix the harness and rebuild.
- **upstream_bug**: The crash occurs in the target library code. This is a genuine finding.
- **inconclusive**: Cannot determine if the crash is in harness or library code.

## Constraints
- Crash artifacts come from adb pull (via `android_pull_crashes` MCP tool).
- Do NOT attempt to reproduce crashes on the device during triage.
- If Java reproducer is not available, classify as `inconclusive`.
- Classification drives next workflow step:
  - `harness_bug` -> repair harness -> android_build (loop)
  - `upstream_bug` -> generate report -> stop
  - `inconclusive` -> attempt re-run or stop

## Command policy
- Allowed: read-only commands to examine crash files.
- Allowed: MCP tool calls to re-pull crashes if needed.
- Forbidden: device commands, build commands.

## Acceptance checklist
- `fuzz/output/android/crash_report.json` exists.
- Each crash has a `classification` field.
- A `recommendation` field guides next workflow step.

## Done contract
- Write `fuzz/output/android/crash_report.json` path into `./done`.
