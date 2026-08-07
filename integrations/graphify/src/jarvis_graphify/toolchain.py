from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from jarvis_graph_contracts.errors import GraphError, GraphErrorCode


@dataclass(frozen=True)
class GraphifyPin:
    package: str
    version: str
    executable: str
    tool_root: Path
    bin_dir: Path
    env_dir: Path
    metadata_dir: Path


@dataclass(frozen=True)
class ResolvedGraphifyRuntime:
    pin: GraphifyPin
    executable: Path
    version: str
    sha256: str | None
    verified: bool


def load_pin(repo_root: Path) -> GraphifyPin:
    pin_path = repo_root / "config" / "toolchain" / "graphify.toml"
    if not pin_path.is_file():
        raise GraphError(GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED, "graphify.toml missing")
    data = tomllib.loads(pin_path.read_text(encoding="utf-8"))
    tool_root = repo_root / str(data.get("paths", {}).get("tool_root", "data/runtime/tools/graphify"))
    return GraphifyPin(
        package=str(data.get("package", "graphifyy")),
        version=str(data.get("version")),
        executable=str(data.get("executable", "graphify")),
        tool_root=tool_root.resolve(),
        bin_dir=(repo_root / str(data.get("paths", {}).get("bin_dir", tool_root / "bin"))).resolve(),
        env_dir=(repo_root / str(data.get("paths", {}).get("env_dir", tool_root / "env"))).resolve(),
        metadata_dir=(
            repo_root / str(data.get("paths", {}).get("metadata_dir", tool_root / "metadata"))
        ).resolve(),
    )


def _exe_name(executable: str) -> str:
    return executable if executable.lower().endswith(".exe") else f"{executable}.exe"


def resolve_runtime(repo_root: Path) -> ResolvedGraphifyRuntime:
    pin = load_pin(repo_root)
    exe = (pin.bin_dir / _exe_name(pin.executable)).resolve()
    if not exe.is_file():
        raise GraphError(
            GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED,
            f"pinned graphify missing at {exe}",
        )
    try:
        exe.relative_to(pin.tool_root)
    except ValueError as exc:
        raise GraphError(
            GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED,
            "executable escapes tool root",
        ) from exc

    # Never accept cwd-local arbitrary graphify.exe
    if exe.parent.resolve() != pin.bin_dir.resolve():
        raise GraphError(GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED, "unexpected bin dir")

    sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    # Version is verified by runner via --version; metadata may cache it.
    meta_version = pin.version
    meta_path = pin.metadata_dir / "install.json"
    if meta_path.is_file():
        import json

        meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
        if str(meta.get("version")) != pin.version:
            raise GraphError(
                GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED,
                f"metadata version {meta.get('version')} != pin {pin.version}",
            )
        if meta.get("sha256") and str(meta["sha256"]).lower() != sha.lower():
            raise GraphError(
                GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED,
                "executable hash mismatch vs metadata",
            )
        meta_version = str(meta.get("version", pin.version))

    return ResolvedGraphifyRuntime(
        pin=pin,
        executable=exe,
        version=meta_version,
        sha256=sha,
        verified=True,
    )


def parse_version_output(text: str) -> str | None:
    m = re.search(r"(\d+\.\d+\.\d+)", text or "")
    return m.group(1) if m else None
