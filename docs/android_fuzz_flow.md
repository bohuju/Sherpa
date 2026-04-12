# Android Jazzer MCP Fuzz 工作流设计文档

本文档描述 Android Jazzer fuzz 工作流集成到 Sherpa 的完整设计。覆盖 MCP 服务规格、工作流阶段、OpenCode Skills、配置项和验证方案。

## 1. 架构总览

### 1.1 背景

Sherpa 目前通过 K8s Job + OpenCode CLI + PromeFuzz MCP 对 C/C++ 和 Java（桌面端）仓库执行 fuzz。Android 设备无法透传 USB 到 K8s Pod，因此 Android fuzz 采用 **MCP 服务直连** 模式：

- `Android_jazzer_mcp` 在连接 Android 设备的物理机上运行
- OpenCode 通过 MCP 协议调用工具完成设备管理、构建、部署和执行
- 复用现有 `workflow_graph.py` 的阶段调度，在 `synthesize` 后按 `target_runtime` 分支到 Android 专用节点

### 1.2 架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                     Sherpa 控制面（K8s）                         │
│                                                                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────────────┐  │
│  │ FastAPI  │  │ Postgres │  │ K8s Jobs (C/C++, Java fuzz)  │  │
│  │ 后端     │  │          │  │ + OpenCode + PromeFuzz MCP   │  │
│  └────┬─────┘  └──────────┘  └──────────────────────────────┘  │
│       │                                                         │
│       │ Android fuzz 任务走相同 K8s Job                         │
│       │ 但注入 Android_jazzer_mcp 而非 PromeFuzz                │
└───────┼─────────────────────────────────────────────────────────┘
        │
        │ MCP 协议（HTTP streamable-http 或 stdio）
        │
┌───────▼─────────────────────────────────────────────────────────┐
│              Android_jazzer_mcp（物理机 / K8s Worker Pod）       │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  FastMCP Server ("AndroidJazzer")                       │    │
│  │  ├── 设备管理：list_devices, device_health, device_info  │    │
│  │  ├── 构建：jazzer_build, target_compile                  │    │
│  │  ├── 部署：deploy                                        │    │
│  │  ├── 运行：fuzz_run                                      │    │
│  │  └── 收集：pull_crashes, cleanup_device                  │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                 │
│  ┌──────┐  ┌──────┐  ┌──────┐  ┌──────┐                       │
│  │Device│  │Device│  │Device│  │Device│    ← USB / adb         │
│  │  1   │  │  2   │  │  3   │  │  N   │                       │
│  └──────┘  └──────┘  └──────┘  └──────┘                       │
└─────────────────────────────────────────────────────────────────┘
```

### 1.3 与现有架构的关系

| 维度 | C/C++/Java fuzz | Android fuzz |
|------|-----------------|--------------|
| MCP 服务 | PromeFuzz（AST、RAG、语义分析） | Android_jazzer_mcp（设备、构建、运行） |
| 构建方式 | cmake/make 在 Docker 容器内 | javac + d8 dex 化，bazel 构建 jazzer |
| 运行方式 | Docker 容器内本地执行 | adb push 到设备，adb shell 远程执行 |
| AI 阶段 | 复用 analysis/plan/synthesize | 复用相同阶段，使用 Android 专用 Skill |
| 执行阶段 | build -> run -> crash-triage | android_build -> android_deploy -> android_run -> android_crash_triage |

## 2. MCP 工具详细规格

### 2.1 设备管理工具

#### `android_list_devices`

扫描所有通过 USB 连接的 Android 设备。

**参数**：无

**返回**：
```json
{
  "status": "success",
  "devices": [
    {
      "serial": "ZX1G428VY7",
      "model": "Pixel 4",
      "sdk_version": 29,
      "cpu_abi": "arm64-v8a",
      "status": "idle"
    }
  ],
  "count": 1
}
```

**实现**：执行 `adb devices -l`，解析输出。对每个设备查询 `getprop` 获取详细信息。

---

#### `android_device_health`

检查指定设备的连通性和可用性。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `device_serial` | string | 是 | 设备序列号 |

**返回**：
```json
{
  "status": "success",
  "healthy": true,
  "serial": "ZX1G428VY7",
  "details": "device responsive",
  "storage_free_mb": 12345
}
```

**实现**：执行 `adb -s <serial> shell echo ok` 验证连通性，可选检查存储空间。

---

#### `android_device_info`

获取设备的详细属性信息。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `device_serial` | string | 是 | 设备序列号 |

**返回**：
```json
{
  "status": "success",
  "serial": "ZX1G428VY7",
  "model": "Pixel 4",
  "device": "flame",
  "sdk_version": 29,
  "android_version": "10",
  "cpu_abi": "arm64-v8a",
  "build_fingerprint": "google/flame/flame:10/QQ3A.200805.001/6578210:user/release-keys",
  "root_access": true
}
```

**实现**：执行多个 `adb -s <serial> shell getprop` 命令。

### 2.2 构建工具

#### `android_jazzer_build`

使用 Bazel 构建 Android Jazzer 产物（`jazzer_single_arch` 二进制 + `jazzer_standalone_android.apk`）。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `force_rebuild` | bool | 否 | 强制重新构建（默认 false） |

**返回**：
```json
{
  "status": "success",
  "binary_path": "/path/to/jazzer_single_arch",
  "apk_path": "/path/to/jazzer_standalone_android.apk",
  "api_jar_path": "/path/to/libapi.jar",
  "build_time_seconds": 120
}
```

**实现**：
```bash
cd $SHERPA_ANDROID_JAZZER_REPO
bazel-6.4.0 build \
  --repo_env=CC=/usr/bin/gcc \
  --linkopt=-L$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/aarch64-linux-android/lib64 \
  --platforms=//:android_arm64 \
  --config=android_arm \
  //launcher/android:jazzer_android
```

产物路径：
```
$(bazel info output_path)/android-k8-opt/bin/launcher/jazzer_single_arch
$(bazel info output_path)/android-k8-opt/bin/src/main/java/com/code_intelligence/jazzer/android/jazzer_standalone_android.apk
```

---

#### `android_target_compile`

编译 Java fuzz target 并 dex 化为可部署的 JAR。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `source_path` | string | 是 | Java 源文件或目录路径 |
| `target_class` | string | 是 | 目标类全名（如 com.example.SimpleFuzzer） |
| `output_dir` | string | 否 | 输出目录（默认 ./output/android） |

**返回**：
```json
{
  "status": "success",
  "jar_path": "/path/to/fuzz_target.jar",
  "classes": ["com/example/SimpleFuzzer.class"],
  "has_classes_dex": true
}
```

**实现**：
```bash
# 编译
javac -source 8 -target 8 -cp $API_JAR -d $CLASSES_DIR $SOURCE_FILES

# dex 化
$ANDROID_HOME/build-tools/30.0.3/d8 \
  --min-api 26 \
  --classpath $API_JAR \
  --output $OUTPUT_DIR/fuzz_target.jar \
  $CLASSES_DIR/**/*.class
```

### 2.3 部署工具

#### `android_deploy`

将 jazzer 二进制、standalone APK 和 fuzz target JAR 推送到设备。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `device_serial` | string | 是 | 设备序列号 |
| `binary_path` | string | 是 | jazzer_single_arch 路径 |
| `apk_path` | string | 是 | jazzer_standalone_android.apk 路径 |
| `target_jar_path` | string | 是 | fuzz_target.jar 路径 |
| `corpus_dir` | string | 否 | seed corpus 目录路径（可选） |

**返回**：
```json
{
  "status": "success",
  "device_serial": "ZX1G428VY7",
  "device_work_dir": "/data/local/tmp/android_jazzer",
  "pushed_files": ["jazzer", "jazzer_standalone_android.apk", "fuzz_target.jar"],
  "corpus_files": 3
}
```

**实现**：
```bash
adb -s <serial> shell 'mkdir -p /data/local/tmp/android_jazzer/corpus'
adb -s <serial> push $BINARY_PATH /data/local/tmp/android_jazzer/jazzer
adb -s <serial> push $APK_PATH /data/local/tmp/android_jazzer/jazzer_standalone_android.apk
adb -s <serial> push $TARGET_JAR /data/local/tmp/android_jazzer/fuzz_target.jar
adb -s <serial> shell chmod 755 /data/local/tmp/android_jazzer/jazzer
```

### 2.4 运行工具

#### `android_fuzz_run`

在设备上执行 Android Jazzer fuzz。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `device_serial` | string | 是 | 设备序列号 |
| `target_class` | string | 是 | 目标类全名 |
| `runs` | int | 否 | 最大运行次数（默认 100000） |
| `max_total_time` | int | 否 | 最大运行时间（秒），与 runs 二选一 |
| `android_init_options` | string | 否 | ART 初始化选项（默认 use_none） |
| `corpus_subdir` | bool | 否 | 是否使用 corpus 子目录（默认 true） |
| `extra_args` | list[str] | 否 | 额外 libFuzzer 参数 |

**返回**：
```json
{
  "status": "success",
  "exit_code": 0,
  "output": "Done 100000 runs in 0 second(s)",
  "run_count": 100000,
  "corpus_size": 1,
  "exec_per_sec": 0,
  "crashes_detected": false,
  "crash_count": 0,
  "timeout_occurred": false
}
```

**实现**：
```bash
adb -s <serial> shell 'cd /data/local/tmp/android_jazzer && \
  LD_LIBRARY_PATH=/data/local/tmp/android_jazzer:/apex/com.android.runtime/lib64:/system/lib64 \
  ./jazzer \
  --agent_path=/data/local/tmp/android_jazzer/jazzer_standalone_android.apk \
  --cp=/data/local/tmp/android_jazzer/fuzz_target.jar \
  --target_class=<target_class> \
  --android_init_options=<options> \
  -runs=<runs> \
  corpus'
```

### 2.5 收集工具

#### `android_pull_crashes`

从设备拉取崩溃文件和 Java reproducer。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `device_serial` | string | 是 | 设备序列号 |
| `output_dir` | string | 是 | 本地输出目录 |

**返回**：
```json
{
  "status": "success",
  "crash_artifacts": ["/path/to/crash-d56397f128815f6bf2992cb8bb109b905daa56a1"],
  "java_reproducers": ["/path/to/Crash_d56397f128815f6bf2992cb8bb109b905daa56a1.java"],
  "crash_count": 1
}
```

---

#### `android_cleanup_device`

清理设备上的临时文件。

**参数**：
| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `device_serial` | string | 是 | 设备序列号 |

**返回**：
```json
{
  "status": "success",
  "cleaned_path": "/data/local/tmp/android_jazzer"
}
```

## 3. Android 工作流阶段

### 3.1 阶段流程图

```
init ──> analysis ──> plan ──> synthesize ──┬──> build ──> run ──> ... (现有 C/C++/Java)
                                            │
                                            └──> android_build ──> android_deploy ──> android_run ──┬──> android_crash_triage
                                                                                                │
                                                                                                └──> improve_harness (循环)
```

路由决策点：`synthesize` 阶段完成后，检查 `fuzz/execution_plan.json` 或 `fuzz/targets.json` 中的 `target_runtime` 字段：
- `"docker"` 或未设置 → 走现有 `build` -> `run` 流程
- `"android"` → 走 `android_build` -> `android_deploy` -> `android_run` 流程

### 3.2 AI 阶段（复用 OpenCode）

#### analysis（分析）

与现有 analysis 阶段相同，但增加 Android 识别逻辑：
- 检测目标仓库是否包含 Android 特征（AndroidManifest.xml, build.gradle, .apk 相关文件）
- 如果是 Android 项目，设置 `target_runtime=android` hint

#### plan（规划）

与现有 plan 阶段相同，Android Skill 增加以下约束：
- `target_type` 必须为 `java`（Android Jazzer 只支持 Java fuzz target）
- `target_runtime` 必须设为 `android`
- harness 模板必须使用 `FuzzedDataProvider`（不能用 `byte[]`）
- `execution_plan.json` 需包含 `android_min_sdk: 26` 和 `android_init_options: use_none`

#### synthesize（生成）

使用 `android_synthesize` Skill，关键差异：
- 生成 `FuzzedDataProvider` 风格的 harness（不是 `LLVMFuzzerTestOneInput`）
- 不生成 `fuzz/build.py`，改为生成 `fuzz/android_build.json` 编译配置
- harness 方法签名：`public static void fuzzerTestOneInput(FuzzedDataProvider data)`
- 需要导入 `com.code_intelligence.jazzer.api.FuzzedDataProvider`

#### harness 模板

```java
package com.example;

import com.code_intelligence.jazzer.api.FuzzedDataProvider;
import com.code_intelligence.jazzer.api.CrashException;

public class {{TargetClass}} {
    public static void fuzzerTestOneInput(FuzzedDataProvider data) {
        // TODO: 实现 fuzz 逻辑
        byte[] bytes = data.consumeRemainingAsBytes();
        // 调用目标库函数...
    }
}
```

### 3.3 执行阶段（调用 MCP 工具）

#### android_build

1. 调用 `android_jazzer_build` MCP 工具构建 Jazzer 产物（如果尚未构建）
2. 调用 `android_target_compile` MCP 工具编译并 dex 化 fuzz target
3. 验证产物：`fuzz_target.jar` 必须包含 `classes.dex`

#### android_deploy

1. 调用 `android_list_devices` 找到可用设备
2. 调用 `android_device_health` 确认设备可用
3. 调用 `android_deploy` 推送所有产物到设备

#### android_run

1. 调用 `android_fuzz_run` MCP 工具执行 fuzz
2. 解析输出：提取 exec/s、corpus size、crash 信息
3. 如果检测到 crash，调用 `android_pull_crashes` 拉取崩溃文件
4. 根据结果路由：
   - 有 crash → `android_crash_triage`
   - coverage 不足 → `improve_harness` -> `android_build`（循环）
   - 成功完成 → 结束

#### android_crash_triage

1. 分析拉取的 crash 文件和 Java reproducer
2. 分类 crash：`harness_bug` / `upstream_bug` / `inconclusive`
3. 如果是 `harness_bug` → 修复 harness 后回到 `android_build`
4. 如果是 `upstream_bug` → 生成报告并结束

## 4. OpenCode Skills 设计

### 4.1 Skill 文件位置

所有 Android skill 位于 `harness_generator/src/langchain_agent/opencode_skills/` 下：

```
opencode_skills/
  android_analysis/SKILL.md
  android_plan/SKILL.md
  android_synthesize/SKILL.md
  android_build/SKILL.md
  android_run/SKILL.md
  android_crash_triage/SKILL.md
```

### 4.2 各 Skill 关键约束

#### android_analysis/SKILL.md

```yaml
---
name: android_analysis
description: Pre-plan analysis for Android fuzz targets
compatibility: opencode
---
```

核心差异点：
- 识别 Android 项目特征
- 输出 `target_runtime: android` 标记
- 提供设备信息（通过 MCP 工具 `android_list_devices`）

#### android_plan/SKILL.md

核心约束：
- `targets.json` 中每个 target 必须有 `target_runtime: "android"`
- `execution_plan.json` 必须包含 `fuzzer_entry_strategy: "jazzer_android"`
- 不允许 `byte[]` 参数，只能用 `FuzzedDataProvider`

#### android_synthesize/SKILL.md

**最关键的 Skill**，核心合约：

必产物：
- `fuzz/<TargetClass>.java` -- 使用 FuzzedDataProvider 的 harness
- `fuzz/android_build.json` -- 编译配置（不是 build.py）
- `fuzz/repo_understanding.json` -- 包含 `fuzzer_entry_strategy: "jazzer_android"`

禁止项：
- 不生成 `fuzz/build.py`（Android 不用 cmake/make）
- 不生成 `LLVMFuzzerTestOneInput` C 风格入口
- 不使用 `byte[]` 参数

#### android_build/SKILL.md

核心合约：
- 调用 MCP 工具 `android_jazzer_build` 构建 Jazzer
- 调用 MCP 工具 `android_target_compile` 编译 harness
- 验证产物包含 `classes.dex`

#### android_run/SKILL.md

核心合约：
- 调用 MCP 工具 `android_deploy` 部署到设备
- 调用 MCP 工具 `android_fuzz_run` 执行 fuzz
- 解析 libFuzzer 风格输出
- 检测 crash 时调用 `android_pull_crashes`

#### android_crash_triage/SKILL.md

核心合约：
- 读取本地拉取的 crash 文件和 Java reproducer
- 分类 crash 类型
- 输出 `crash_report.json`

## 5. 配置项

### 5.1 环境变量

#### MCP 服务配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `SHERPA_ANDROID_JAZZER_MCP_ENABLED` | 启用 Android Jazzer MCP | `0` |
| `SHERPA_ANDROID_JAZZER_MCP_URL` | MCP 服务 URL | `http://localhost:8002/mcp` |
| `SHERPA_ANDROID_JAZZER_MCP_TRANSPORT` | MCP 传输模式 | `stdio` |
| `SHERPA_ANDROID_JAZZER_MCP_PORT` | HTTP 模式端口 | `8002` |

#### Android SDK/NDK 配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `ANDROID_HOME` | Android SDK 路径 | - |
| `ANDROID_NDK_HOME` | Android NDK 路径 | `$ANDROID_HOME/ndk/22.1.7171670` |
| `SHERPA_ANDROID_BAZEL_PATH` | Bazel 可执行文件路径 | `bazel-6.4.0` |
| `SHERPA_ANDROID_JAZZER_REPO` | android-jazzer-fixes 仓库路径 | `./android-jazzer-fixes` |
| `SHERPA_ANDROID_BUILD_TOOLS_VERSION` | Android build-tools 版本 | `30.0.3` |
| `SHERPA_ANDROID_MIN_API` | 最低 API 级别 | `26` |

#### 运行时配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `SHERPA_ANDROID_DEVICE_WORK_DIR` | 设备上工作目录 | `/data/local/tmp/android_jazzer` |
| `SHERPA_ANDROID_DEFAULT_INIT_OPTIONS` | 默认 ART 初始化选项 | `use_none` |
| `SHERPA_ANDROID_DEFAULT_RUNS` | 默认 fuzz 运行次数 | `100000` |

### 5.2 MCP 注入到 OpenCode

在 `k8s_job_worker.py` 的 `_merge_opencode_mcp_servers()` 中注入：

```python
android_jazzer_url = os.environ.get("SHERPA_ANDROID_JAZZER_MCP_URL", "").strip()
if android_jazzer_url:
    servers["android_jazzer"] = {
        "type": "remote",
        "url": android_jazzer_url,
        "enabled": True,
    }
```

OpenCode 运行时通过 `SHERPA_OPENCODE_MCP_SERVERS_JSON` 发现 `android_jazzer` MCP 服务，AI agent 可在 build/run 阶段调用 Android 工具。

## 6. 已知约束与注意事项

### 6.1 FuzzedDataProvider 约束

Android fuzz target **必须**使用 `FuzzedDataProvider`，不能使用 `byte[]`。如果使用 `byte[]`，Jazzer 会报错：
```
ERROR: Android fuzz targets must use com.code_intelligence.jazzer.api.FuzzedDataProvider
```

### 6.2 设备要求

- 设备必须已 root
- 设备必须通过 USB 连接（adb over TCP 未测试，可能不稳定）
- 设备架构必须是 `arm64-v8a`（当前仅在此架构测试过）
- `use_none` 模式没有完整 coverage instrumentation

### 6.3 构建依赖

- Bazel 6.4.0（仓库 `.bazelversion` 指向未发布 commit，必须用本地 Bazel）
- Android NDK 22.1.7171670
- Android SDK build-tools 30.0.3, platforms;android-30
- GCC（bazel 构建时需要 `--repo_env=CC=/usr/bin/gcc`）

### 6.4 预期 warning

`use_none` 模式下，以下 warning 是正常预期：
```
WARNING: no interesting inputs were found so far. Is the code instrumented for coverage?
```
这是因为 `use_none` 模式没有完整 coverage instrumentation。

## 7. 文件清单

### 7.1 新建文件

| 文件 | 说明 |
|------|------|
| `android_jazzer_mcp/pyproject.toml` | MCP 服务包定义 |
| `android_jazzer_mcp/run_mcp.sh` | 启动脚本 |
| `android_jazzer_mcp/android_jazzer_mcp/__init__.py` | 包初始化 |
| `android_jazzer_mcp/android_jazzer_mcp/server.py` | FastMCP 服务入口 |
| `android_jazzer_mcp/android_jazzer_mcp/server_tools.py` | MCP 工具定义（9个工具） |
| `android_jazzer_mcp/android_jazzer_mcp/config.py` | 配置加载 |
| `android_jazzer_mcp/android_jazzer_mcp/types.py` | 数据类型定义 |
| `android_jazzer_mcp/android_jazzer_mcp/device/adb_wrapper.py` | adb 命令封装 |
| `android_jazzer_mcp/android_jazzer_mcp/device/device_pool.py` | 设备池管理 |
| `android_jazzer_mcp/android_jazzer_mcp/builder/jazzer_builder.py` | Jazzer 构建 |
| `android_jazzer_mcp/android_jazzer_mcp/builder/target_compiler.py` | Target 编译 + dex 化 |
| `android_jazzer_mcp/android_jazzer_mcp/deployer/artifact_deployer.py` | 产物部署 |
| `android_jazzer_mcp/android_jazzer_mcp/runner/fuzz_runner.py` | Fuzz 执行 |
| `android_jazzer_mcp/android_jazzer_mcp/runner/crash_collector.py` | 崩溃收集 |
| `opencode_skills/android_analysis/SKILL.md` | Android 分析 Skill |
| `opencode_skills/android_plan/SKILL.md` | Android 规划 Skill |
| `opencode_skills/android_synthesize/SKILL.md` | Android harness 生成 Skill |
| `opencode_skills/android_build/SKILL.md` | Android 构建执行 Skill |
| `opencode_skills/android_run/SKILL.md` | Android 运行执行 Skill |
| `opencode_skills/android_crash_triage/SKILL.md` | Android 崩溃分类 Skill |

### 7.2 修改文件

| 文件 | 修改内容 |
|------|---------|
| `harness_generator/src/langchain_agent/workflow_graph.py` | 新增 Android 节点和路由 |
| `harness_generator/src/langchain_agent/k8s_job_worker.py` | MCP 注入 Android_jazzer_mcp |
| `harness_generator/src/langchain_agent/persistent_config.py` | OpenCode 配置中注入 MCP |
| `harness_generator/src/langchain_agent/prompts/opencode_prompts.md` | 新增 Android prompt 模板 |
| `.env.example` | 新增 Android 配置环境变量 |
| `k8s/base/configmap.yaml` | 新增 Android 配置项 |

## 8. 验证方案

### 8.1 MCP 服务独立验证

```bash
cd android_jazzer_mcp
pip install -e .

# 启动 MCP 服务
android-jazzer-mcp start --transport stdio --skip-build

# 测试工具调用（通过 MCP 客户端）
# android_list_devices -> 应返回已连接设备列表
# android_device_health -> 应返回设备健康状态
```

### 8.2 构建验证

```bash
# android_jazzer_build -> 应产出 jazzer_single_arch + jazzer_standalone_android.apk
# android_target_compile -> 对 SimpleFuzzer.java 产出包含 classes.dex 的 fuzz_target.jar
```

### 8.3 端到端验证

使用 `run_output_summary.md` 中的 SimpleFuzzer 验证：

```java
package com.example;
import com.code_intelligence.jazzer.api.FuzzedDataProvider;
public class SimpleFuzzer {
  public static void fuzzerTestOneInput(FuzzedDataProvider data) {
    byte[] bytes = data.consumeRemainingAsBytes();
    if (bytes.length >= 3 && bytes[0] == 'J' && bytes[1] == 'A' && bytes[2] == 'Z') {
      throw new RuntimeException("android_jazzer_minimal_crash");
    }
  }
}
```

预期结果：
- `android_deploy` 成功推送所有文件
- `android_fuzz_run` 完成 100000 次 run
- 使用 `JAZ` seed 触发 crash，`android_pull_crashes` 拉取 crash 文件和 Java reproducer
