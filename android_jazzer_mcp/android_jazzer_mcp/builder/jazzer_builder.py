"""Jazzer builder for Android - wraps Bazel build commands."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from loguru import logger

from ..types import BuildResult


class JazzerBuilder:
    """Builds Android Jazzer artifacts using Bazel."""

    def __init__(self, jazzer_repo: str, bazel_path: str, android_ndk_home: str):
        self.jazzer_repo = jazzer_repo
        self.bazel_path = bazel_path
        self.android_ndk_home = android_ndk_home

    def build(self, force_rebuild: bool = False) -> BuildResult:
        """Build jazzer_single_arch and jazzer_standalone_android.apk.

        Args:
            force_rebuild: If True, run clean build.

        Returns:
            BuildResult with paths to built artifacts.
        """
        start_time = time.time()

        # Determine output paths
        output_base = self._get_output_base()
        if output_base is None:
            return BuildResult(
                status="error",
                error="Failed to determine Bazel output base. Is Bazel installed?",
            )

        binary_path = os.path.join(
            output_base, "android-k8-opt", "bin", "launcher", "jazzer_single_arch"
        )
        apk_path = os.path.join(
            output_base,
            "android-k8-opt",
            "bin",
            "src",
            "main",
            "java",
            "com",
            "code_intelligence",
            "jazzer",
            "android",
            "jazzer_standalone_android.apk",
        )
        api_jar_path = os.path.join(
            output_base,
            "android-k8-opt",
            "bin",
            "src",
            "main",
            "java",
            "com",
            "code_intelligence",
            "jazzer",
            "api",
            "libapi.jar",
        )

        # Check if artifacts already exist
        if not force_rebuild and os.path.isfile(binary_path) and os.path.isfile(apk_path):
            logger.info("Jazzer artifacts already built, skipping build")
            return BuildResult(
                status="success",
                binary_path=binary_path,
                apk_path=apk_path,
                api_jar_path=api_jar_path if os.path.isfile(api_jar_path) else "",
                build_time_seconds=0,
            )

        # Run Bazel build
        logger.info("Building Android Jazzer artifacts...")
        try:
            cmd = [
                self.bazel_path,
                "build",
                f"--repo_env=CC=/usr/bin/gcc",
                f"--linkopt=-L{self.android_ndk_home}/toolchains/llvm/prebuilt/linux-x86_64/aarch64-linux-android/lib64",
                "--platforms=//:android_arm64",
                "--config=android_arm",
                "//launcher/android:jazzer_android",
            ]

            logger.info(f"Build command: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                cwd=self.jazzer_repo,
                capture_output=True,
                text=True,
                timeout=600,  # 10 minute timeout for build
            )

            if result.returncode != 0:
                return BuildResult(
                    status="error",
                    error=f"Bazel build failed:\n{result.stderr[-2000:]}",
                )

        except subprocess.TimeoutExpired:
            return BuildResult(
                status="error",
                error="Bazel build timed out after 600s",
            )
        except FileNotFoundError:
            return BuildResult(
                status="error",
                error=f"Bazel not found at: {self.bazel_path}",
            )

        build_time = time.time() - start_time

        # Verify artifacts
        if not os.path.isfile(binary_path):
            return BuildResult(status="error", error=f"Binary not found: {binary_path}")
        if not os.path.isfile(apk_path):
            return BuildResult(status="error", error=f"APK not found: {apk_path}")

        logger.success(
            f"Build completed in {build_time:.1f}s: "
            f"binary={binary_path}, apk={apk_path}"
        )

        return BuildResult(
            status="success",
            binary_path=binary_path,
            apk_path=apk_path,
            api_jar_path=api_jar_path if os.path.isfile(api_jar_path) else "",
            build_time_seconds=build_time,
        )

    def _get_output_base(self) -> str | None:
        """Get Bazel output base path.

        Returns:
            Output base path, or None on failure.
        """
        try:
            result = subprocess.run(
                [self.bazel_path, "info", "output_path"],
                cwd=self.jazzer_repo,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception as e:
            logger.error(f"Failed to get Bazel output path: {e}")
        return None
