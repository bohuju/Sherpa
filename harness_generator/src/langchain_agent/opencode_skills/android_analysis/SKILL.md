---
name: android_analysis
description: Pre-plan analysis for Android fuzz targets using Android Jazzer MCP tools.
compatibility: opencode
metadata:
  stage: analysis
  owner: sherpa
  target_runtime: android
---

## What this skill does
Analyze the target repository for Android fuzz opportunities and gather MCP evidence for Android planning.

## When to use this skill
Use this skill in the `analysis` stage when the target repository is an Android Java library or application.

## Required inputs
- Repository source code
- MCP tools from Android_jazzer_mcp (device management)
- MCP tools from task-scoped PromeFuzz companion (if available, for code analysis)

## Required outputs
- `fuzz/target_analysis.json`
- `fuzz/analysis_context.md`

## Workflow
1. Query Android MCP tools first:
   - Call `android_list_devices` to discover available devices.
   - If devices found, call `android_device_info` for each to record capabilities.
2. If PromeFuzz MCP is available, query preprocessor and semantic tools for code analysis.
3. Identify Android-specific characteristics:
   - Look for `AndroidManifest.xml`, `build.gradle`, `.aidl` files.
   - Identify Java/Kotlin library APIs suitable for fuzzing.
   - Check for Android SDK dependencies.
4. Determine `target_runtime: "android"` if Android characteristics detected.
5. Record device capabilities (CPU ABI, SDK version) in analysis context.
6. Produce `fuzz/target_analysis.json` with:
   - `lang: "java"` (Android Jazzer only supports Java targets)
   - `target_runtime: "android"`
   - `device_capabilities` (from MCP device queries)
   - `android_min_sdk: 26`
   - `fuzzer_entry_strategy: "jazzer_android"`
   - List of candidate API functions for fuzzing.

## Constraints
- Android targets MUST use `FuzzedDataProvider` (not `byte[]`).
- Only Java targets are supported (not Kotlin directly - must compile to Java first).
- Target method signature: `public static void fuzzerTestOneInput(FuzzedDataProvider data)`.
- `android_init_options` defaults to `use_none` (plain Java fuzz without coverage instrumentation).
- If no Android devices are connected, note this in the analysis but do not fail.
- If MCP is unavailable, continue in degraded mode.

## Command policy
- Allowed: read-only commands (`find`, `grep`, `rg`, `cat`, `ls`, `head`, `tail`).
- Forbidden: build/execute commands.

## Acceptance checklist
- `fuzz/target_analysis.json` exists and contains `target_runtime: "android"`.
- At least one candidate API function is identified.
- Device availability status is recorded.

## Done contract
- Write `fuzz/target_analysis.json` into `./done`.
