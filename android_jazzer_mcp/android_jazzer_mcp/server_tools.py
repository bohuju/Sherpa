"""
Server tools - MCP tool definitions for Android Jazzer.

Provides 9 tools for device management, building, deploying, running,
and collecting results from Android Jazzer fuzzing.
"""

from __future__ import annotations

import os
from typing import Any, Optional

from loguru import logger


# Module-level shared state
_device_pool = None
_build_cache: dict[str, str] = {}


def _get_device_pool():
    """Lazy-initialize the device pool."""
    global _device_pool
    if _device_pool is None:
        from .device.device_pool import DevicePool
        _device_pool = DevicePool()
        _device_pool.scan()
    return _device_pool


def _get_config():
    """Get the current configuration."""
    from .config import get_config
    return get_config()


def register_tools(mcp):
    """Register all Android Jazzer MCP tools."""

    # ===================== Device Management Tools =====================

    @mcp.tool()
    async def android_list_devices() -> dict[str, Any]:
        """List all Android devices connected via USB.

        Scans for devices using `adb devices -l` and returns detailed
        information about each device including model, SDK version, and CPU ABI.

        Returns:
            Dictionary with list of devices and count.
        """
        pool = _get_device_pool()
        pool.refresh()
        devices = pool.list_devices()

        return {
            "status": "success",
            "devices": [d.to_dict() for d in devices],
            "count": len(devices),
        }

    @mcp.tool()
    async def android_device_health(device_serial: str) -> dict[str, Any]:
        """Check the health of a specific Android device.

        Args:
            device_serial: Device serial number (from android_list_devices).

        Returns:
            Dictionary with health status and device details.
        """
        pool = _get_device_pool()
        healthy = pool.health_check(device_serial)

        result: dict[str, Any] = {
            "status": "success",
            "healthy": healthy,
            "serial": device_serial,
        }

        if healthy:
            from .device.adb_wrapper import adb_shell
            storage = adb_shell(
                device_serial,
                "df -h /data | tail -1 | awk '{print $4}'",
                timeout=10,
            )
            result["details"] = "device responsive"
            result["storage_free"] = storage.stdout.strip()
        else:
            result["details"] = "device not responsive"

        return result

    @mcp.tool()
    async def android_device_info(device_serial: str) -> dict[str, Any]:
        """Get detailed information about an Android device.

        Queries device properties via getprop including model,
        Android version, CPU ABI, and build fingerprint.

        Args:
            device_serial: Device serial number.

        Returns:
            Dictionary with detailed device information.
        """
        pool = _get_device_pool()
        device = pool.get_device(device_serial)

        if device is None:
            # Try scanning first
            pool.scan()
            device = pool.get_device(device_serial)

        if device is None:
            return {
                "status": "error",
                "error": f"Device not found: {device_serial}",
            }

        return {
            "status": "success",
            **device.to_dict(),
        }

    # ===================== Build Tools =====================

    @mcp.tool()
    async def android_jazzer_build(force_rebuild: bool = False) -> dict[str, Any]:
        """Build Android Jazzer artifacts using Bazel.

        Builds `jazzer_single_arch` binary and `jazzer_standalone_android.apk`
        using the Bazel build system. Results are cached - set force_rebuild
        to rebuild even if artifacts exist.

        Args:
            force_rebuild: Force rebuild even if artifacts exist (default False).

        Returns:
            Dictionary with paths to built artifacts.
        """
        cfg = _get_config()
        from .builder.jazzer_builder import JazzerBuilder

        builder = JazzerBuilder(
            jazzer_repo=cfg.jazzer_repo,
            bazel_path=cfg.bazel_path,
            android_ndk_home=cfg.android_ndk_home,
        )

        result = builder.build(force_rebuild=force_rebuild)

        # Cache paths for subsequent calls
        if result.status == "success":
            _build_cache["binary_path"] = result.binary_path
            _build_cache["apk_path"] = result.apk_path
            _build_cache["api_jar_path"] = result.api_jar_path

        return result.to_dict()

    @mcp.tool()
    async def android_target_compile(
        source_path: str,
        target_class: str,
        api_jar: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compile a Java fuzz target and convert to DEX format.

        Compiles Java source files using javac, then converts to DEX
        format using d8 for deployment to Android devices.

        Args:
            source_path: Path to Java source file or directory.
            target_class: Fully qualified target class name (e.g., com.example.SimpleFuzzer).
            api_jar: Path to libapi.jar (auto-detected if not provided).
            output_dir: Output directory for fuzz_target.jar (default: ./output/android).

        Returns:
            Dictionary with compilation status and output JAR path.
        """
        cfg = _get_config()

        # Auto-detect api_jar from build cache
        if api_jar is None:
            api_jar = _build_cache.get("api_jar_path", "")
            if not api_jar:
                return {
                    "status": "error",
                    "error": "api_jar not provided and not found in build cache. Run android_jazzer_build first.",
                }

        from .builder.target_compiler import TargetCompiler

        compiler = TargetCompiler(
            android_home=cfg.android_home,
            build_tools_version=cfg.build_tools_version,
            min_api=cfg.min_api,
        )

        result = compiler.compile(
            source_path=source_path,
            target_class=target_class,
            api_jar=api_jar,
            output_dir=output_dir,
        )

        return result.to_dict()

    # ===================== Deploy Tool =====================

    @mcp.tool()
    async def android_deploy(
        device_serial: str,
        binary_path: Optional[str] = None,
        apk_path: Optional[str] = None,
        target_jar_path: Optional[str] = None,
        corpus_dir: Optional[str] = None,
    ) -> dict[str, Any]:
        """Deploy Jazzer artifacts to an Android device.

        Pushes the jazzer binary, standalone APK, and fuzz target JAR
        to the device via adb. Optionally pushes a seed corpus directory.

        Args:
            device_serial: Device serial number.
            binary_path: Path to jazzer_single_arch (auto-detected from build cache).
            apk_path: Path to jazzer_standalone_android.apk (auto-detected from build cache).
            target_jar_path: Path to fuzz_target.jar.
            corpus_dir: Optional path to seed corpus directory.

        Returns:
            Dictionary with deployment status and pushed files list.
        """
        cfg = _get_config()

        # Auto-detect paths from build cache
        if binary_path is None:
            binary_path = _build_cache.get("binary_path", "")
        if apk_path is None:
            apk_path = _build_cache.get("apk_path", "")

        if not binary_path or not apk_path:
            return {
                "status": "error",
                "error": "binary_path or apk_path not provided and not found in build cache. Run android_jazzer_build first.",
            }

        if not target_jar_path:
            return {
                "status": "error",
                "error": "target_jar_path is required.",
            }

        from .deployer.artifact_deployer import ArtifactDeployer

        deployer = ArtifactDeployer(device_work_dir=cfg.device_work_dir)
        result = deployer.deploy(
            device_serial=device_serial,
            binary_path=binary_path,
            apk_path=apk_path,
            target_jar_path=target_jar_path,
            corpus_dir=corpus_dir,
        )

        return result.to_dict()

    # ===================== Run Tool =====================

    @mcp.tool()
    async def android_fuzz_run(
        device_serial: str,
        target_class: str,
        runs: int = 100000,
        max_total_time: Optional[int] = None,
        android_init_options: Optional[str] = None,
        extra_args: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Execute Jazzer fuzz on an Android device.

        Runs the fuzz target on the device via adb shell. The device must
        already have Jazzer artifacts deployed (use android_deploy first).

        Args:
            device_serial: Device serial number.
            target_class: Fully qualified target class name.
            runs: Maximum number of fuzz runs (default 100000).
            max_total_time: Maximum total time in seconds (alternative to runs).
            android_init_options: ART init options (default: use_none).
            extra_args: Additional libFuzzer arguments.

        Returns:
            Dictionary with fuzz execution results including crash info.
        """
        cfg = _get_config()

        if android_init_options is None:
            android_init_options = cfg.default_init_options

        from .runner.fuzz_runner import FuzzRunner

        runner = FuzzRunner(device_work_dir=cfg.device_work_dir)
        result = runner.run(
            device_serial=device_serial,
            target_class=target_class,
            runs=runs,
            max_total_time=max_total_time,
            android_init_options=android_init_options,
            extra_args=extra_args,
        )

        return result.to_dict()

    # ===================== Collect Tools =====================

    @mcp.tool()
    async def android_pull_crashes(
        device_serial: str,
        output_dir: str,
    ) -> dict[str, Any]:
        """Pull crash artifacts from an Android device.

        Retrieves crash files and Java reproducers from the device
        via adb pull. Files are saved to the specified output directory.

        Args:
            device_serial: Device serial number.
            output_dir: Local directory to store crash files.

        Returns:
            Dictionary with lists of pulled crash artifacts and reproducers.
        """
        cfg = _get_config()

        from .runner.crash_collector import CrashCollector

        collector = CrashCollector(device_work_dir=cfg.device_work_dir)
        return collector.collect(
            device_serial=device_serial,
            output_dir=output_dir,
        )

    @mcp.tool()
    async def android_cleanup_device(device_serial: str) -> dict[str, Any]:
        """Clean up Jazzer artifacts from an Android device.

        Removes all Jazzer-related files from the device's work directory.
        Call this after fuzzing is complete to free device storage.

        Args:
            device_serial: Device serial number.

        Returns:
            Dictionary with cleanup status.
        """
        cfg = _get_config()

        from .deployer.artifact_deployer import ArtifactDeployer

        deployer = ArtifactDeployer(device_work_dir=cfg.device_work_dir)
        result = deployer.cleanup(device_serial)

        # Also release device from pool
        pool = _get_device_pool()
        pool.release(device_serial)

        return result.to_dict()
