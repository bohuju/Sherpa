---
name: android_build
description: Build Android fuzz target using javac + d8 dex compilation via MCP tools.
compatibility: opencode
metadata:
  stage: build
  owner: sherpa
  target_runtime: android
---

## What this skill does
Build the Android Jazzer fuzz target by calling MCP tools to compile Java source and convert to DEX format.

## When to use this skill
Use this skill in the `android_build` stage when `target_runtime` is `android`.

## Required inputs
- `fuzz/<TargetClass>.java` -- Java harness source
- `fuzz/android_build.json` -- Build configuration
- `fuzz/targets.json` -- Target definitions
- MCP tools from Android_jazzer_mcp

## Required outputs
- `fuzz/output/android/fuzz_target.jar` -- Compiled DEX-format JAR
- `fuzz/output/android/build_result.json` -- Build result metadata

## Workflow
1. Read `fuzz/android_build.json` to get compilation configuration.
2. Call MCP tool `android_jazzer_build` to ensure Jazzer artifacts are built (or cached).
3. Call MCP tool `android_target_compile` with:
   - `source_path`: path to harness Java files
   - `target_class`: from android_build.json
   - `api_jar`: from build cache (auto-detected)
   - `output_dir`: `fuzz/output/android`
4. Verify the output:
   - Check `fuzz_target.jar` exists
   - Verify it contains `classes.dex`
5. Write `fuzz/output/android/build_result.json` with compilation details.

## Constraints
- Do NOT run javac or d8 directly. Always use MCP tools.
- If MCP tools are unavailable, report error and do not attempt local compilation.
- If build fails, produce a clear error message and write it to `./done`.

## Command policy
- Allowed: MCP tool calls (`android_jazzer_build`, `android_target_compile`).
- Allowed: read-only commands to verify output.
- Forbidden: direct javac, d8, bazel, or any build command.

## Acceptance checklist
- `fuzz/output/android/fuzz_target.jar` exists.
- `fuzz/output/android/build_result.json` exists with `status: "success"`.
- `fuzz_target.jar` contains `classes.dex`.

## Done contract
- Write `fuzz/output/android/fuzz_target.jar` path into `./done`.
