#!/usr/bin/env python3
"""Capture a lightweight, machine-specific experiment reproducibility manifest.

Run from the repository root:
  python tools/capture_environment.py --input data/processed/dataset.csv --input configs/labels.yaml
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PACKAGES = (
    "numpy",
    "pandas",
    "scikit-learn",
    "xgboost",
    "torch",
    "flwr",
    "matplotlib",
    "PyYAML",
    "eclipse-sumo",
    "traci",
    "sumolib",
    "pytest",
    "threadpoolctl",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command_value(*args: str) -> str | None:
    try:
        result = subprocess.run(args, check=True, capture_output=True, text=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def git_value(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        action="append",
        default=[],
        help="Input/config/source file to fingerprint; may be supplied more than once.",
    )
    parser.add_argument(
        "--out",
        default="results/reproducibility/environment.json",
        help="Manifest output path (default: results/reproducibility/environment.json).",
    )
    args = parser.parse_args()

    root = Path.cwd()
    files = [
        "requirements.txt",
        "configs/labels.yaml",
        "preprocessing/build_dataset.py",
        "preprocessing/labeling.py",
    ]
    files.extend(args.input)

    fingerprints = {}
    missing = []
    for item in dict.fromkeys(files):
        path = Path(item)
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            missing.append(item)
            continue
        try:
            name = str(path.relative_to(root))
        except ValueError:
            name = str(path)
        fingerprints[name] = {
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }

    packages = {}
    for package in PACKAGES:
        try:
            packages[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            packages[package] = None

    manifest = {
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "repository": {
            "commit": git_value("rev-parse", "HEAD"),
            "branch": git_value("branch", "--show-current"),
            "working_tree_status": git_value("status", "--short"),
            "git_version": command_value("git", "--version"),
        },
        "runtime": {
            "python": sys.version,
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "sumo_version": command_value("sumo", "--version"),
            "msvan3t_commit": git_value("-C", str(Path.home() / "ms-van3t"), "rev-parse", "HEAD"),
            "ns3_commit": git_value("-C", str(Path.home() / "ms-van3t/ns-3-dev"), "rev-parse", "HEAD"),
            "ns3_working_tree_status": git_value("-C", str(Path.home() / "ms-van3t/ns-3-dev"), "status", "--short"),
        },
        "packages": packages,
        "pip_freeze": command_value(sys.executable, "-m", "pip", "freeze"),
        "files": fingerprints,
        "missing_inputs": missing,
    }

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(f"Fingerprinted {len(fingerprints)} files; missing inputs: {len(missing)}")
    if missing:
        print("Missing: " + ", ".join(missing))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
