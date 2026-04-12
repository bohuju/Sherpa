---
name: android_plan
description: Produce Android fuzz target selection and execution plan using Jazzer.
compatibility: opencode
metadata:
  stage: plan
  owner: sherpa
  target_runtime: android
---

## What this skill does
Generate planning artifacts for Android fuzz targets that will use Android Jazzer.

## When to use this skill
Use this skill in the `plan` stage when `target_runtime` is `android`.

## Required inputs
- `fuzz/target_analysis.json` (from android_analysis stage)
- MCP tools from Android_jazzer_mcp and PromeFuzz (if available)
- Repository source/build metadata

## Required outputs
- `fuzz/PLAN.md`
- `fuzz/targets.json`
- `fuzz/execution_plan.json`

## Workflow
1. Read `fuzz/target_analysis.json` to understand the Android target context.
2. Query MCP evidence for code structure (PromeFuzz preprocessor/semantic tools if available).
3. Select runtime-viable public entrypoints for fuzzing.
4. Produce `fuzz/targets.json` with Android-specific fields:
   - `lang: "java"` (mandatory for Android)
   - `target_runtime: "android"`
   - `target_type`: appropriate Java fuzzing type
   - `seed_profile`: seed generation strategy
   - `fuzzer_entry_strategy: "jazzer_android"`
5. Produce `fuzz/execution_plan.json` with:
   - `fuzzer_entry_strategy: "jazzer_android"`
   - `android_min_sdk: 26`
   - `android_init_options: "use_none"`
   - `target_device_requirements`: CPU ABI, SDK version constraints
6. Write implementation guidance in `fuzz/PLAN.md`.

## Constraints
- Each target in `fuzz/targets.json` MUST have `target_runtime: "android"`.
- `lang` MUST be `"java"`.
- Forbidden: `byte[]` parameter targets. Only `FuzzedDataProvider` is supported.
- Forbidden: `name = LLVMFuzzerTestOneInput` (use Jazzer convention instead).
- Forbidden: `api` pointing to harness paths (must be API identifiers).
- Harness naming: `<TargetClass>` (e.g., `SimpleFuzzer`, not `LLVMFuzzerTestOneInput`).
- `execution_plan.json` must include `fuzzer_entry_strategy: "jazzer_android"`.
- When MCP is unavailable, continue in degraded mode and note missing evidence.

## Command policy
- Allowed: read-only commands (`find`, `grep`, `rg`, `cat`, `ls`, `head`, `tail`).
- Forbidden: build/execute commands.

## Acceptance checklist
- `fuzz/PLAN.md` exists and references concrete Android targets.
- `fuzz/targets.json` is valid, non-empty, all items have `target_runtime: "android"`.
- `fuzz/execution_plan.json` includes `fuzzer_entry_strategy: "jazzer_android"`.

## Done contract
- Write `fuzz/PLAN.md` into `./done`.
