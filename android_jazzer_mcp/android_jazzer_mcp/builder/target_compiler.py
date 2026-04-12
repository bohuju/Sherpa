"""Fuzz target compiler - wraps javac + d8 dex compilation."""

from __future__ import annotations

import os
import subprocess
import shutil
from pathlib import Path
from typing import Optional

from loguru import logger

from ..types import CompileResult


class TargetCompiler:
    """Compiles Java fuzz targets and converts them to DEX format for Android."""

    def __init__(
        self,
        android_home: str,
        build_tools_version: str,
        min_api: int = 26,
    ):
        self.android_home = android_home
        self.build_tools_version = build_tools_version
        self.min_api = min_api
        self.d8_path = os.path.join(
            android_home, "build-tools", build_tools_version, "d8"
        )

    def compile(
        self,
        source_path: str,
        target_class: str,
        api_jar: str,
        output_dir: Optional[str] = None,
    ) -> CompileResult:
        """Compile Java source and convert to DEX format.

        Args:
            source_path: Path to Java source file or directory.
            target_class: Fully qualified target class name.
            api_jar: Path to libapi.jar for compilation.
            output_dir: Output directory (default: ./output/android).

        Returns:
            CompileResult with jar path and status.
        """
        if output_dir is None:
            output_dir = os.path.join(os.getcwd(), "output", "android")

        source = Path(source_path)
        out_dir = Path(output_dir)
        classes_dir = out_dir / "classes"
        output_jar = out_dir / "fuzz_target.jar"

        # Clean previous output
        if classes_dir.exists():
            shutil.rmtree(classes_dir)
        classes_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Find Java source files
        java_files = self._find_java_files(source)
        if not java_files:
            return CompileResult(
                status="error",
                error=f"No Java source files found at: {source_path}",
            )

        # Step 2: Compile with javac
        logger.info(f"Compiling {len(java_files)} Java file(s)...")
        javac_result = subprocess.run(
            [
                "javac",
                "-source", "8",
                "-target", "8",
                "-cp", api_jar,
                "-d", str(classes_dir),
                *[str(f) for f in java_files],
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )

        if javac_result.returncode != 0:
            return CompileResult(
                status="error",
                error=f"javac failed:\n{javac_result.stderr[-2000:]}",
            )

        # List compiled classes
        compiled_classes = [
            str(f.relative_to(classes_dir))
            for f in classes_dir.rglob("*.class")
        ]

        if not compiled_classes:
            return CompileResult(
                status="error",
                error="javac produced no .class files",
            )

        logger.info(f"Compiled {len(compiled_classes)} class(es)")

        # Step 3: DEX compile with d8
        if not os.path.isfile(self.d8_path):
            return CompileResult(
                status="error",
                error=f"d8 not found at: {self.d8_path}",
            )

        class_files = [str(f) for f in classes_dir.rglob("*.class")]

        logger.info(f"Running d8 dex compilation (min-api {self.min_api})...")
        d8_result = subprocess.run(
            [
                self.d8_path,
                "--min-api", str(self.min_api),
                "--classpath", api_jar,
                "--output", str(out_dir),
                *class_files,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )

        if d8_result.returncode != 0:
            return CompileResult(
                status="error",
                error=f"d8 failed:\n{d8_result.stderr[-2000:]}",
            )

        # d8 outputs classes.dex into the output dir; we need it as a jar
        # If output_jar doesn't exist, d8 may have put classes.dex in out_dir
        if not output_jar.exists():
            dex_path = out_dir / "classes.dex"
            if dex_path.exists():
                # Create jar from classes.dex
                jar_result = subprocess.run(
                    ["jar", "cf", str(output_jar), "-C", str(out_dir), "classes.dex"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if jar_result.returncode != 0:
                    return CompileResult(
                        status="error",
                        error=f"jar creation failed:\n{jar_result.stderr}",
                    )

        # Step 4: Verify output
        if not output_jar.exists():
            return CompileResult(
                status="error",
                error=f"fuzz_target.jar not created at: {output_jar}",
            )

        has_dex = self._verify_dex(output_jar)

        if not has_dex:
            return CompileResult(
                status="error",
                error="fuzz_target.jar does not contain classes.dex",
            )

        logger.success(f"Target compiled: {output_jar}")

        return CompileResult(
            status="success",
            jar_path=str(output_jar),
            classes=compiled_classes,
            has_classes_dex=True,
        )

    def _find_java_files(self, source: Path) -> list[Path]:
        """Find Java source files.

        Args:
            source: File or directory path.

        Returns:
            List of Java file paths.
        """
        if source.is_file() and source.suffix == ".java":
            return [source]
        if source.is_dir():
            return list(source.rglob("*.java"))
        return []

    def _verify_dex(self, jar_path: Path) -> bool:
        """Verify that a JAR contains classes.dex.

        Args:
            jar_path: Path to the JAR file.

        Returns:
            True if classes.dex is present.
        """
        try:
            result = subprocess.run(
                ["unzip", "-l", str(jar_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return "classes.dex" in result.stdout
        except Exception:
            return False
