"""Artifact deployer - pushes Jazzer artifacts to Android devices via adb."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from loguru import logger

from ..device.adb_wrapper import adb_shell, adb_push, adb_shell_su
from ..types import DeployResult


class ArtifactDeployer:
    """Deploys Jazzer artifacts to Android devices."""

    def __init__(self, device_work_dir: str = "/data/local/tmp/android_jazzer"):
        self.device_work_dir = device_work_dir

    def deploy(
        self,
        device_serial: str,
        binary_path: str,
        apk_path: str,
        target_jar_path: str,
        corpus_dir: Optional[str] = None,
    ) -> DeployResult:
        """Deploy all artifacts to a device.

        Args:
            device_serial: Device serial number.
            binary_path: Local path to jazzer_single_arch binary.
            apk_path: Local path to jazzer_standalone_android.apk.
            target_jar_path: Local path to fuzz_target.jar.
            corpus_dir: Optional local corpus directory to push.

        Returns:
            DeployResult with deployment status.
        """
        pushed_files = []

        # Step 1: Create device work directory
        logger.info(f"Creating directory on device: {self.device_work_dir}")
        try:
            adb_shell(
                device_serial,
                f"mkdir -p {self.device_work_dir}/corpus",
                timeout=10,
            )
        except Exception as e:
            return DeployResult(
                status="error",
                device_serial=device_serial,
                error=f"Failed to create directory: {e}",
            )

        # Step 2: Push jazzer binary
        logger.info("Pushing jazzer binary...")
        push_result = adb_push(
            device_serial,
            binary_path,
            f"{self.device_work_dir}/jazzer",
            timeout=120,
        )
        if push_result.returncode != 0:
            return DeployResult(
                status="error",
                device_serial=device_serial,
                error=f"Failed to push jazzer binary: {push_result.stderr}",
            )
        pushed_files.append("jazzer")

        # Step 3: Make jazzer executable
        logger.info("Setting jazzer permissions...")
        adb_shell(
            device_serial,
            f"chmod 755 {self.device_work_dir}/jazzer",
            timeout=10,
        )

        # Step 4: Push standalone APK
        logger.info("Pushing standalone APK...")
        push_result = adb_push(
            device_serial,
            apk_path,
            f"{self.device_work_dir}/jazzer_standalone_android.apk",
            timeout=120,
        )
        if push_result.returncode != 0:
            return DeployResult(
                status="error",
                device_serial=device_serial,
                error=f"Failed to push APK: {push_result.stderr}",
            )
        pushed_files.append("jazzer_standalone_android.apk")

        # Step 5: Push fuzz target JAR
        logger.info("Pushing fuzz target JAR...")
        push_result = adb_push(
            device_serial,
            target_jar_path,
            f"{self.device_work_dir}/fuzz_target.jar",
            timeout=60,
        )
        if push_result.returncode != 0:
            return DeployResult(
                status="error",
                device_serial=device_serial,
                error=f"Failed to push fuzz target: {push_result.stderr}",
            )
        pushed_files.append("fuzz_target.jar")

        # Step 6: Push corpus if provided
        corpus_files = 0
        if corpus_dir and os.path.isdir(corpus_dir):
            logger.info(f"Pushing corpus from {corpus_dir}...")
            push_result = adb_push(
                device_serial,
                corpus_dir,
                f"{self.device_work_dir}/corpus",
                timeout=120,
            )
            if push_result.returncode == 0:
                # Count corpus files
                ls_result = adb_shell(
                    device_serial,
                    f"ls {self.device_work_dir}/corpus | wc -l",
                    timeout=10,
                )
                try:
                    corpus_files = int(ls_result.stdout.strip())
                except ValueError:
                    corpus_files = 0

        # Step 7: Verify deployment
        ls_result = adb_shell(
            device_serial,
            f"ls -l {self.device_work_dir}",
            timeout=10,
        )
        logger.info(f"Device directory contents:\n{ls_result.stdout}")

        logger.success(
            f"Deployed {len(pushed_files)} files to {device_serial}:{self.device_work_dir}"
        )

        return DeployResult(
            status="success",
            device_serial=device_serial,
            device_work_dir=self.device_work_dir,
            pushed_files=pushed_files,
            corpus_files=corpus_files,
        )

    def cleanup(self, device_serial: str) -> DeployResult:
        """Remove deployed artifacts from a device.

        Args:
            device_serial: Device serial number.

        Returns:
            DeployResult with cleanup status.
        """
        logger.info(f"Cleaning up device {device_serial}...")
        adb_shell(
            device_serial,
            f"rm -rf {self.device_work_dir}",
            timeout=30,
        )
        return DeployResult(
            status="success",
            device_serial=device_serial,
            device_work_dir=self.device_work_dir,
        )
