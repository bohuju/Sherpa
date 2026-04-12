---
name: android_run
description: Deploy and run Android Jazzer fuzz on a physical device via MCP tools.
compatibility: opencode
metadata:
  stage: run
  owner: sherpa
  target_runtime: android
---

## What this skill does
Deploy Jazzer artifacts to an Android device and execute fuzzing via MCP tools.

## When to use this skill
Use this skill in the `android_run` stage after `android_build` succeeds.

## Required inputs
- `fuzz/output/android/fuzz_target.jar` -- Compiled DEX-format fuzz target
- `fuzz/targets.json` -- Target class names
- `fuzz/execution_plan.json` -- Run parameters
- MCP tools from Android_jazzer_mcp

## Required outputs
- `fuzz/output/android/run_result.json` -- Run result with metrics
- Crash artifacts (if any) in `fuzz/output/android/crashes/`

## Workflow
1. Read `fuzz/targets.json` and `fuzz/execution_plan.json` for run parameters.
2. Call MCP tool `android_list_devices` to find available devices.
3. Call MCP tool `android_device_health` to verify device is responsive.
4. Call MCP tool `android_deploy` with:
   - `device_serial`: from available devices
   - `target_jar_path`: `fuzz/output/android/fuzz_target.jar`
   - Binary and APK paths auto-detected from build cache.
5. Call MCP tool `android_fuzz_run` with:
   - `device_serial`: selected device
   - `target_class`: from targets.json
   - `runs`: from execution_plan.json (default 100000)
   - `android_init_options`: from execution_plan.json (default "use_none")
6. Parse run output:
   - Check for crashes in output.
   - If crashes detected, call `android_pull_crashes` to retrieve artifacts.
7. Write `fuzz/output/android/run_result.json` with results.

## Constraints
- Do NOT run adb commands directly. Always use MCP tools.
- If no devices are available, report error and wait.
- If device becomes unresponsive during run, report error.
- `use_none` mode will produce warning "no interesting inputs found" - this is expected.
- If MCP tools are unavailable, report error immediately.

## Expected output patterns

Successful run:
```
#100000 DONE   corp: 1/1b lim: 994 exec/s: 0 rss: 105Mb
Done 100000 runs in 0 second(s)
```

Crash detected:
```
== Java Exception: java.lang.RuntimeException: ...
DEDUP_TOKEN: ...
== libFuzzer crashing input ==
```

## Command policy
- Allowed: MCP tool calls (`android_list_devices`, `android_device_health`, `android_deploy`, `android_fuzz_run`, `android_pull_crashes`).
- Allowed: read-only commands to verify output.
- Forbidden: direct adb commands.

## Acceptance checklist
- `fuzz/output/android/run_result.json` exists with run metrics.
- If crashes detected, crash artifacts are present in output directory.
- Run count is recorded.

## Done contract
- Write `fuzz/output/android/run_result.json` path into `./done`.
