"""Device pool management for Android fuzzing."""

from __future__ import annotations

import threading
import time
from typing import Optional

from loguru import logger

from .adb_wrapper import adb_devices, adb_shell, adb_getprop
from ..types import DeviceInfo


class DevicePool:
    """Manages a pool of Android devices connected via USB."""

    def __init__(self):
        self.devices: dict[str, DeviceInfo] = {}
        self._lock = threading.Lock()

    def scan(self) -> list[DeviceInfo]:
        """Scan for connected devices via adb.

        Returns:
            List of newly discovered DeviceInfo objects.
        """
        raw_devices = adb_devices()
        newly_found = []

        for raw in raw_devices:
            serial = raw["serial"]
            if serial in self.devices:
                # Update status if device was offline
                if self.devices[serial].status == "offline":
                    self.devices[serial].status = "idle"
                continue

            info = self._query_device_info(serial)
            self.devices[serial] = info
            newly_found.append(info)
            logger.info(
                f"Discovered device: {info.model} ({info.serial}) "
                f"SDK {info.sdk_version} {info.cpu_abi}"
            )

        return newly_found

    def _query_device_info(self, serial: str) -> DeviceInfo:
        """Query detailed device information via getprop.

        Args:
            serial: Device serial number.

        Returns:
            DeviceInfo with populated fields.
        """
        try:
            model = adb_getprop(serial, "ro.product.model")
            device = adb_getprop(serial, "ro.product.device")
            sdk_str = adb_getprop(serial, "ro.build.version.sdk")
            android_version = adb_getprop(serial, "ro.build.version.release")
            cpu_abi = adb_getprop(serial, "ro.product.cpu.abi")
            fingerprint = adb_getprop(serial, "ro.build.display.id")

            # Check root access
            root_result = adb_shell(serial, "su -c id", timeout=10)
            root_access = "uid=0" in root_result.stdout

        except Exception as e:
            logger.warning(f"Failed to query device info for {serial}: {e}")
            model = raw.get("model", "Unknown") if (raw := {}) else "Unknown"
            device = ""
            sdk_str = "0"
            android_version = ""
            cpu_abi = ""
            fingerprint = ""
            root_access = False

        return DeviceInfo(
            serial=serial,
            model=model,
            device=device,
            sdk_version=int(sdk_str) if sdk_str.isdigit() else 0,
            android_version=android_version,
            cpu_abi=cpu_abi,
            build_fingerprint=fingerprint,
            root_access=root_access,
            status="idle",
        )

    def health_check(self, serial: str) -> bool:
        """Check if a device is responsive.

        Args:
            serial: Device serial number.

        Returns:
            True if device is healthy.
        """
        try:
            result = adb_shell(serial, "echo ok", timeout=10)
            if result.stdout.strip() == "ok":
                if serial in self.devices:
                    self.devices[serial].status = (
                        "idle" if self.devices[serial].assigned_job is None else "busy"
                    )
                return True
        except Exception:
            pass

        if serial in self.devices:
            self.devices[serial].status = "offline"
        return False

    def health_check_all(self):
        """Check health of all known devices."""
        for serial in list(self.devices.keys()):
            self.health_check(serial)

    def allocate(self, job_id: str) -> Optional[DeviceInfo]:
        """Allocate an idle device for a job.

        Args:
            job_id: Job identifier to assign to the device.

        Returns:
            Allocated DeviceInfo, or None if no devices available.
        """
        with self._lock:
            for dev in self.devices.values():
                if dev.status == "idle":
                    dev.status = "busy"
                    dev.assigned_job = job_id
                    logger.info(f"Allocated device {dev.serial} ({dev.model}) for job {job_id}")
                    return dev
        return None

    def release(self, serial: str):
        """Release a device back to the pool.

        Args:
            serial: Device serial number to release.
        """
        with self._lock:
            dev = self.devices.get(serial)
            if dev:
                dev.status = "idle"
                dev.assigned_job = None
                logger.info(f"Released device {serial}")

    def get_device(self, serial: str) -> Optional[DeviceInfo]:
        """Get a device by serial number.

        Args:
            serial: Device serial number.

        Returns:
            DeviceInfo if found, None otherwise.
        """
        return self.devices.get(serial)

    def list_devices(self) -> list[DeviceInfo]:
        """List all known devices.

        Returns:
            List of all DeviceInfo objects.
        """
        return list(self.devices.values())

    def refresh(self):
        """Refresh device list and health status."""
        self.scan()
        self.health_check_all()
