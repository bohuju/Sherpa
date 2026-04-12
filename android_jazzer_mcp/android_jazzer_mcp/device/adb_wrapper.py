"""Low-level adb command wrappers."""

from __future__ import annotations

import subprocess
from typing import Optional

from loguru import logger


def adb_run(
    *args: str,
    serial: Optional[str] = None,
    timeout: int = 60,
    check: bool = False,
) -> subprocess.CompletedProcess:
    """Execute an adb command.

    Args:
        *args: adb subcommand and arguments.
        serial: Device serial number (uses -s flag if provided).
        timeout: Command timeout in seconds.
        check: If True, raise on non-zero exit code.

    Returns:
        CompletedProcess with stdout/stderr captured.
    """
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    cmd += list(args)

    logger.debug(f"adb command: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=check,
        )
        return result
    except subprocess.TimeoutExpired:
        logger.error(f"adb command timed out after {timeout}s: {' '.join(cmd)}")
        raise
    except FileNotFoundError:
        logger.error("adb not found in PATH")
        raise


def adb_devices() -> list[dict[str, str]]:
    """List connected devices via `adb devices -l`.

    Returns:
        List of dicts with keys: serial, state, and optional model, device, product.
    """
    result = adb_run("devices", "-l", timeout=10)
    devices = []

    for line in result.stdout.strip().splitlines()[1:]:
        line = line.strip()
        if not line or "offline" in line.lower():
            continue

        parts = line.split()
        if len(parts) < 2:
            continue

        serial = parts[0]
        state = parts[1]

        if state != "device":
            continue

        info: dict[str, str] = {"serial": serial, "state": state}

        # Parse key=value pairs from the rest of the line
        for part in parts[2:]:
            if ":" in part:
                key, _, value = part.partition(":")
                info[key] = value

        devices.append(info)

    return devices


def adb_shell(serial: str, command: str, timeout: int = 60) -> subprocess.CompletedProcess:
    """Run a shell command on a device.

    Args:
        serial: Device serial number.
        command: Shell command to execute.
        timeout: Command timeout in seconds.

    Returns:
        CompletedProcess result.
    """
    return adb_run("shell", command, serial=serial, timeout=timeout)


def adb_push(
    serial: str, local_path: str, remote_path: str, timeout: int = 120
) -> subprocess.CompletedProcess:
    """Push a file to a device.

    Args:
        serial: Device serial number.
        local_path: Local file path.
        remote_path: Remote destination path.
        timeout: Push timeout in seconds.

    Returns:
        CompletedProcess result.
    """
    return adb_run("push", local_path, remote_path, serial=serial, timeout=timeout)


def adb_pull(
    serial: str, remote_path: str, local_path: str, timeout: int = 120
) -> subprocess.CompletedProcess:
    """Pull a file from a device.

    Args:
        serial: Device serial number.
        remote_path: Remote file path.
        local_path: Local destination path.
        timeout: Pull timeout in seconds.

    Returns:
        CompletedProcess result.
    """
    return adb_run("pull", remote_path, local_path, serial=serial, timeout=timeout)


def adb_getprop(serial: str, prop: str, timeout: int = 10) -> str:
    """Get a device property.

    Args:
        serial: Device serial number.
        prop: Property name (e.g., ro.product.model).
        timeout: Command timeout in seconds.

    Returns:
        Property value as string, stripped of whitespace.
    """
    result = adb_shell(serial, f"getprop {prop}", timeout=timeout)
    return result.stdout.strip()


def adb_shell_su(serial: str, command: str, timeout: int = 60) -> subprocess.CompletedProcess:
    """Run a shell command as root on a device.

    Args:
        serial: Device serial number.
        command: Shell command to execute.
        timeout: Command timeout in seconds.

    Returns:
        CompletedProcess result.
    """
    return adb_shell(serial, f"su -c '{command}'", timeout=timeout)
