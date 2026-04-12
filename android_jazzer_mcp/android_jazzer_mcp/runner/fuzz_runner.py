"""Fuzz runner - executes Jazzer on Android devices."""

from __future__ import annotations

import re
import subprocess
from typing import Optional

from loguru import logger

from ..device.adb_wrapper import adb_shell
from ..types import FuzzRunResult


class FuzzRunner:
    """Runs Jazzer fuzz on Android devices via adb."""

    def __init__(self, device_work_dir: str = "/data/local/tmp/android_jazzer"):
        self.device_work_dir = device_work_dir

    def run(
        self,
        device_serial: str,
        target_class: str,
        runs: int = 100000,
        max_total_time: Optional[int] = None,
        android_init_options: str = "use_none",
        use_corpus: bool = True,
        extra_args: Optional[list[str]] = None,
    ) -> FuzzRunResult:
        """Execute Jazzer fuzz on a device.

        Args:
            device_serial: Device serial number.
            target_class: Fully qualified target class name.
            runs: Maximum number of fuzz runs.
            max_total_time: Maximum total time in seconds (alternative to runs).
            android_init_options: ART init options (use_none, use_platform_libs).
            use_corpus: Whether to use corpus directory.
            extra_args: Additional libFuzzer arguments.

        Returns:
            FuzzRunResult with execution output and parsed metrics.
        """
        # Build the fuzz command
        fuzz_cmd = (
            f"cd {self.device_work_dir} && "
            f"LD_LIBRARY_PATH={self.device_work_dir}:/apex/com.android.runtime/lib64:/system/lib64 "
            f"./jazzer "
            f"--agent_path={self.device_work_dir}/jazzer_standalone_android.apk "
            f"--cp={self.device_work_dir}/fuzz_target.jar "
            f"--target_class={target_class} "
            f"--android_init_options={android_init_options}"
        )

        # Add runs or time limit
        if max_total_time:
            fuzz_cmd += f" -max_total_time={max_total_time}"
        else:
            fuzz_cmd += f" -runs={runs}"

        # Add extra args
        if extra_args:
            fuzz_cmd += " " + " ".join(extra_args)

        # Add corpus directory
        if use_corpus:
            fuzz_cmd += " corpus"

        logger.info(f"Starting fuzz on {device_serial}: {target_class}")
        logger.debug(f"Fuzz command: {fuzz_cmd}")

        # Execute with extended timeout
        timeout = (max_total_time or runs) + 300  # Extra buffer
        try:
            result = adb_shell(device_serial, fuzz_cmd, timeout=timeout)
            return self._parse_output(result, timeout_seconds=timeout)
        except subprocess.TimeoutExpired:
            logger.warning(f"Fuzz timed out after {timeout}s on {device_serial}")
            return FuzzRunResult(
                exit_code=-1,
                timeout_occurred=True,
                error=f"Fuzz timed out after {timeout}s",
            )
        except Exception as e:
            logger.error(f"Fuzz execution failed: {e}")
            return FuzzRunResult(
                exit_code=-1,
                error=str(e),
            )

    def _parse_output(
        self, result: subprocess.CompletedProcess, timeout_seconds: int = 0
    ) -> FuzzRunResult:
        """Parse Jazzer/libFuzzer output.

        Args:
            result: CompletedProcess from adb shell.
            timeout_seconds: Timeout value used.

        Returns:
            FuzzRunResult with parsed metrics.
        """
        output = result.stdout + result.stderr
        fuzz_result = FuzzRunResult(
            exit_code=result.returncode,
            output=output,
        )

        # Parse run count: "#100000 DONE"
        run_match = re.search(r"#(\d+)\s+DONE", output)
        if run_match:
            fuzz_result.run_count = int(run_match.group(1))

        # Parse corpus size: "corp: 1/1b"
        corp_match = re.search(r"corp:\s+(\d+)/", output)
        if corp_match:
            fuzz_result.corpus_size = int(corp_match.group(1))

        # Parse exec/s
        exec_match = re.search(r"exec/s:\s+(\d+)", output)
        if exec_match:
            fuzz_result.exec_per_sec = int(exec_match.group(1))

        # Detect crashes
        if "Java Exception" in output or "libFuzzer crashing input" in output:
            fuzz_result.crashes_detected = True

            # Count crash occurrences
            fuzz_result.crash_count = output.count("== Java Exception:")

            # Extract crash artifact paths
            for match in re.finditer(r"Test unit written to \./([^\s]+)", output):
                fuzz_result.crash_artifacts.append(match.group(1))

            # Extract Java reproducer paths
            for match in re.finditer(r"Java reproducer written to \./([^\s]+)", output):
                fuzz_result.java_reproducers.append(match.group(1))

        # Check for timeout
        if timeout_seconds and result.returncode != 0:
            # libFuzzer exit code 77 = timeout
            fuzz_result.timeout_occurred = result.returncode == 77

        logger.info(
            f"Fuzz result: runs={fuzz_result.run_count}, "
            f"corpus={fuzz_result.corpus_size}, "
            f"crashes={fuzz_result.crash_count}"
        )

        return fuzz_result
