from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any


MODEL_VERSION = "0.3.0"


def canonical_hash(value: Any) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@lru_cache(maxsize=1)
def git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def environment_summary() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
    }


@lru_cache(maxsize=1)
def code_fingerprint() -> str:
    package_root = Path(__file__).parent
    repository_root = package_root.parent
    digest = hashlib.sha256()
    for source_path in sorted(repository_root.rglob("*.py")):
        if any(part in {".git", "__pycache__", ".venv", "venv"} for part in source_path.parts):
            continue
        relative = source_path.relative_to(repository_root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(source_path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def build_provenance(config: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {
        "model_version": MODEL_VERSION,
        "git_commit": git_commit(),
        "code_fingerprint": code_fingerprint(),
        "seed": config.get("seed"),
        "config_hash": canonical_hash(config),
        "result_hash": canonical_hash(result),
        "environment": environment_summary(),
    }
