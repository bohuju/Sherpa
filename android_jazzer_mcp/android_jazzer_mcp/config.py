"""Configuration management for Android Jazzer MCP."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from loguru import logger


class AndroidJazzerConfig:
    """Configuration for the Android Jazzer MCP server."""

    def __init__(self):
        self.android_home = os.environ.get("ANDROID_HOME", "")
        self.android_ndk_home = os.environ.get(
            "ANDROID_NDK_HOME",
            os.path.join(self.android_home, "ndk", "22.1.7171670") if self.android_home else "",
        )
        self.bazel_path = os.environ.get("SHERPA_ANDROID_BAZEL_PATH", "bazel-6.4.0")
        self.jazzer_repo = os.environ.get(
            "SHERPA_ANDROID_JAZZER_REPO",
            str(Path(__file__).parent.parent.parent / "android-jazzer-fixes"),
        )
        self.build_tools_version = os.environ.get("SHERPA_ANDROID_BUILD_TOOLS_VERSION", "30.0.3")
        self.min_api = int(os.environ.get("SHERPA_ANDROID_MIN_API", "26"))
        self.device_work_dir = os.environ.get(
            "SHERPA_ANDROID_DEVICE_WORK_DIR", "/data/local/tmp/android_jazzer"
        )
        self.default_init_options = os.environ.get(
            "SHERPA_ANDROID_DEFAULT_INIT_OPTIONS", "use_none"
        )
        self.default_runs = int(os.environ.get("SHERPA_ANDROID_DEFAULT_RUNS", "100000"))
        self.mcp_enabled = os.environ.get("SHERPA_ANDROID_JAZZER_MCP_ENABLED", "0") == "1"

    @property
    def build_tools_path(self) -> str:
        return os.path.join(self.android_home, "build-tools", self.build_tools_version)

    @property
    def d8_path(self) -> str:
        return os.path.join(self.build_tools_path, "d8")

    def validate(self) -> list[str]:
        """Validate configuration and return list of issues."""
        issues = []

        if not self.android_home:
            issues.append("ANDROID_HOME is not set")
        elif not os.path.isdir(self.android_home):
            issues.append(f"ANDROID_HOME does not exist: {self.android_home}")

        if not self.android_ndk_home:
            issues.append("ANDROID_NDK_HOME is not set")
        elif not os.path.isdir(self.android_ndk_home):
            issues.append(f"ANDROID_NDK_HOME does not exist: {self.android_ndk_home}")

        if not os.path.isdir(self.jazzer_repo):
            issues.append(f"Jazzer repo does not exist: {self.jazzer_repo}")

        if self.android_home and not os.path.isfile(self.d8_path):
            issues.append(f"d8 not found at: {self.d8_path}")

        return issues

    def log_config(self):
        """Log current configuration."""
        logger.info(f"Android Home: {self.android_home}")
        logger.info(f"Android NDK Home: {self.android_ndk_home}")
        logger.info(f"Bazel Path: {self.bazel_path}")
        logger.info(f"Jazzer Repo: {self.jazzer_repo}")
        logger.info(f"Build Tools Version: {self.build_tools_version}")
        logger.info(f"Min API: {self.min_api}")
        logger.info(f"Device Work Dir: {self.device_work_dir}")
        logger.info(f"Default Init Options: {self.default_init_options}")
        logger.info(f"Default Runs: {self.default_runs}")


_config: Optional[AndroidJazzerConfig] = None


def get_config() -> AndroidJazzerConfig:
    """Get or create the global configuration."""
    global _config
    if _config is None:
        _config = AndroidJazzerConfig()
    return _config
