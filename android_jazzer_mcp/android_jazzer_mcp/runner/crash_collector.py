"""Crash collector - pulls crash artifacts from Android devices."""

from __future__ import annotations

import os
from pathlib import Path

from loguru import logger

from ..device.adb_wrapper import adb_shell, adb_pull
from ..types import FuzzRunResult


class CrashCollector:
    """Collects crash artifacts from Android devices."""

    def __init__(self, device_work_dir: str = "/data/local/tmp/android_jazzer"):
        self.device_work_dir = device_work_dir

    def collect(
        self,
        device_serial: str,
        output_dir: str,
    ) -> dict:
        """Pull crash files and Java reproducers from a device.

        Args:
            device_serial: Device serial number.
            output_dir: Local directory to store crash files.

        Returns:
            Dict with crash_artifacts and java_reproducers paths.
        """
        os.makedirs(output_dir, exist_ok=True)

        crash_artifacts = []
        java_reproducers = []

        # List crash files on device
        ls_result = adb_shell(
            device_serial,
            f"ls {self.device_work_dir}/crash-* 2>/dev/null",
            timeout=30,
        )
        for line in ls_result.stdout.strip().splitlines():
            remote_path = line.strip()
            if remote_path:
                local_path = os.path.join(output_dir, os.path.basename(remote_path))
                pull_result = adb_pull(device_serial, remote_path, local_path, timeout=60)
                if pull_result.returncode == 0:
                    crash_artifacts.append(local_path)
                    logger.info(f"Pulled crash artifact: {local_path}")

        # List Java reproducers on device
        ls_result = adb_shell(
            device_serial,
            f"ls {self.device_work_dir}/Crash_*.java 2>/dev/null",
            timeout=30,
        )
        for line in ls_result.stdout.strip().splitlines():
            remote_path = line.strip()
            if remote_path:
                local_path = os.path.join(output_dir, os.path.basename(remote_path))
                pull_result = adb_pull(device_serial, remote_path, local_path, timeout=60)
                if pull_result.returncode == 0:
                    java_reproducers.append(local_path)
                    logger.info(f"Pulled Java reproducer: {local_path}")

        # Pull corpus if it exists
        corpus_dir = os.path.join(output_dir, "corpus")
        adb_pull(
            device_serial,
            f"{self.device_work_dir}/corpus",
            corpus_dir,
            timeout=120,
        )

        logger.info(
            f"Collected {len(crash_artifacts)} crash artifacts, "
            f"{len(java_reproducers)} reproducers from {device_serial}"
        )

        return {
            "status": "success",
            "crash_artifacts": crash_artifacts,
            "java_reproducers": java_reproducers,
            "crash_count": len(crash_artifacts),
            "corpus_dir": corpus_dir if os.path.isdir(corpus_dir) else "",
        }
