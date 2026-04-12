"""Data types for Android Jazzer MCP."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DeviceInfo:
    """Information about a connected Android device."""

    serial: str
    model: str = ""
    device: str = ""
    sdk_version: int = 0
    android_version: str = ""
    cpu_abi: str = ""
    build_fingerprint: str = ""
    root_access: bool = False
    status: str = "idle"  # idle, busy, offline
    assigned_job: str | None = None

    def to_dict(self) -> dict:
        return {
            "serial": self.serial,
            "model": self.model,
            "device": self.device,
            "sdk_version": self.sdk_version,
            "android_version": self.android_version,
            "cpu_abi": self.cpu_abi,
            "build_fingerprint": self.build_fingerprint,
            "root_access": self.root_access,
            "status": self.status,
        }


@dataclass
class FuzzRunResult:
    """Result of a fuzz run on an Android device."""

    exit_code: int = -1
    output: str = ""
    run_count: int = 0
    corpus_size: int = 0
    exec_per_sec: int = 0
    crashes_detected: bool = False
    crash_count: int = 0
    timeout_occurred: bool = False
    crash_artifacts: list[str] = field(default_factory=list)
    java_reproducers: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "exit_code": self.exit_code,
            "run_count": self.run_count,
            "corpus_size": self.corpus_size,
            "exec_per_sec": self.exec_per_sec,
            "crashes_detected": self.crashes_detected,
            "crash_count": self.crash_count,
            "timeout_occurred": self.timeout_occurred,
            "crash_artifacts": self.crash_artifacts,
            "java_reproducers": self.java_reproducers,
        }


@dataclass
class BuildResult:
    """Result of building Jazzer for Android."""

    status: str = "pending"
    binary_path: str = ""
    apk_path: str = ""
    api_jar_path: str = ""
    build_time_seconds: float = 0.0
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "binary_path": self.binary_path,
            "apk_path": self.apk_path,
            "api_jar_path": self.api_jar_path,
            "build_time_seconds": self.build_time_seconds,
        }


@dataclass
class CompileResult:
    """Result of compiling a fuzz target."""

    status: str = "pending"
    jar_path: str = ""
    classes: list[str] = field(default_factory=list)
    has_classes_dex: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "jar_path": self.jar_path,
            "classes": self.classes,
            "has_classes_dex": self.has_classes_dex,
        }


@dataclass
class DeployResult:
    """Result of deploying artifacts to a device."""

    status: str = "pending"
    device_serial: str = ""
    device_work_dir: str = ""
    pushed_files: list[str] = field(default_factory=list)
    corpus_files: int = 0
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "device_serial": self.device_serial,
            "device_work_dir": self.device_work_dir,
            "pushed_files": self.pushed_files,
            "corpus_files": self.corpus_files,
        }
