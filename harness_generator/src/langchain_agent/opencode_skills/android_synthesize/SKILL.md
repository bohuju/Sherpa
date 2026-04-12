---
name: android_synthesize
description: Generate Android Jazzer fuzz harness using FuzzedDataProvider convention.
compatibility: opencode
metadata:
  stage: synthesize
  owner: sherpa
  target_runtime: android
---

## What this skill does
Generate a complete fuzz scaffold for Android Jazzer targets, including Java harness with FuzzedDataProvider, build configuration, and strategy files.

## When to use this skill
Use this skill in the `synthesize` stage when `target_runtime` is `android`.

## Required inputs
- `fuzz/targets.json` (with `target_runtime: "android"`)
- `fuzz/execution_plan.json` (with `fuzzer_entry_strategy: "jazzer_android"`)
- `fuzz/PLAN.md`
- MCP evidence from PromeFuzz (if available)

## Required outputs
- `fuzz/<TargetClass>.java` -- Android Jazzer harness
- `fuzz/android_build.json` -- Compilation configuration (NOT build.py)
- `fuzz/repo_understanding.json` -- Must include `fuzzer_entry_strategy: "jazzer_android"`
- `fuzz/harness_index.json` -- Harness file index

## Workflow
1. Read `fuzz/targets.json` and `fuzz/execution_plan.json`.
2. For each target, generate a Java harness class with:
   - Package declaration matching target.
   - Import `com.code_intelligence.jazzer.api.FuzzedDataProvider`.
   - Method: `public static void fuzzerTestOneInput(FuzzedDataProvider data)`.
   - Fuzz logic that exercises the target API using data from FuzzedDataProvider.
3. Generate `fuzz/android_build.json` with:
   ```json
   {
     "build_type": "android_jazzer",
     "source_files": ["<TargetClass>.java"],
     "target_classes": ["com.example.<TargetClass>"],
     "min_api": 26,
     "java_source_level": "8",
     "java_target_level": "8"
   }
   ```
4. Generate `fuzz/repo_understanding.json` with `fuzzer_entry_strategy: "jazzer_android"`.
5. Generate `fuzz/harness_index.json`.

## Harness template

```java
package <package>;

import com.code_intelligence.jazzer.api.FuzzedDataProvider;

public class <TargetClass> {
    public static void fuzzerTestOneInput(FuzzedDataProvider data) {
        // Consume data and call target API
        byte[] bytes = data.consumeRemainingAsBytes();
        // ... fuzz logic ...
    }
}
```

## Constraints
- **MANDATORY**: Use `FuzzedDataProvider`, NOT `byte[]` as method parameter.
  Android Jazzer rejects `byte[]` targets with:
  `ERROR: Android fuzz targets must use com.code_intelligence.jazzer.api.FuzzedDataProvider`
- **MANDATORY**: Method signature is `public static void fuzzerTestOneInput(FuzzedDataProvider data)`.
- **FORBIDDEN**: Do NOT generate `fuzz/build.py` (Android uses javac + d8, not cmake/make).
- **FORBIDDEN**: Do NOT generate `LLVMFuzzerTestOneInput` or C-style entry points.
- **FORBIDDEN**: Do NOT generate Dockerfile or container build instructions.
- Java source level: 8, target level: 8.
- Use `FuzzedDataProvider` methods: `consumeRemainingAsBytes()`, `consumeBoolean()`, `consumeInt()`, `consumeString()` etc.
- For crash signaling, use `throw new RuntimeException(...)` or Jazzer's `FuzzedDataProvider` API.
- Harness should handle exceptions from the target library gracefully (catch and continue).

## Command policy
- Allowed: read-only commands, file creation/editing.
- Forbidden: build/execute commands.

## Acceptance checklist
- `fuzz/<TargetClass>.java` exists and uses `FuzzedDataProvider` (not `byte[]`).
- `fuzz/android_build.json` exists (NOT `build.py`).
- `fuzz/repo_understanding.json` includes `fuzzer_entry_strategy: "jazzer_android"`.
- No `fuzz/build.py` file exists.
- No `LLVMFuzzerTestOneInput` references in any file.

## Done contract
- Write `fuzz/<TargetClass>.java` path into `./done`.
