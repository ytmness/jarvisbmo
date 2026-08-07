from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from jarvis_graph_contracts.errors import GraphError, GraphErrorCode

from jarvis_graphify.toolchain import ResolvedGraphifyRuntime, parse_version_output

_SECRET_SUBSTR = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH")


@dataclass(frozen=True)
class RunnerResult:
    argv: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_ms: int
    env_keys: tuple[str, ...]


def build_minimal_env(*, bin_dir: Path) -> dict[str, str]:
    system_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or str(Path.cwd())
    path = os.pathsep.join(
        [
            str(bin_dir),
            str(Path(system_root) / "System32"),
            str(system_root),
        ]
    )
    env = {
        "SystemRoot": system_root,
        "WINDIR": system_root,
        "TEMP": temp,
        "TMP": temp,
        "PATH": path,
        "GRAPHIFY_QUERY_LOG_DISABLE": "1",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    # Path.home() / platform skill paths need a home directory, but no secrets.
    for key in (
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "HOME",
        "USERNAME",
        "USERDOMAIN",
        "APPDATA",
        "LOCALAPPDATA",
        "COMPUTERNAME",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "PATHEXT",
        "COMSPEC",
    ):
        if key in os.environ and os.environ[key]:
            env[key] = os.environ[key]
    assert "CURSOR_API_KEY" not in env
    assert env.get("GRAPHIFY_QUERY_LOG_DISABLE") == "1"
    assert "GRAPHIFY_QUERY_LOG_RESPONSES" not in env
    return env


class GraphifyRunner:
    def __init__(
        self,
        runtime: ResolvedGraphifyRuntime,
        *,
        timeout_s: float = 300.0,
        max_stdout_bytes: int = 2_000_000,
        max_stderr_bytes: int = 500_000,
    ) -> None:
        self.runtime = runtime
        self.timeout_s = timeout_s
        self.max_stdout_bytes = max_stdout_bytes
        self.max_stderr_bytes = max_stderr_bytes

    async def verify_version(self) -> str:
        result = await self.run(["--version"], cwd=self.runtime.pin.tool_root)
        version = parse_version_output(result.stdout + result.stderr)
        if version != self.runtime.pin.version:
            raise GraphError(
                GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED,
                f"version mismatch: expected {self.runtime.pin.version}, got {version}",
            )
        return version

    async def run(
        self,
        args: list[str],
        *,
        cwd: Path,
        env_extra: Mapping[str, str] | None = None,
        timeout_s: float | None = None,
    ) -> RunnerResult:
        if any(not isinstance(a, str) for a in args):
            raise GraphError(GraphErrorCode.INTERNAL_ERROR, "invalid argv")
        if len(args) == 1 and ("|" in args[0] or "&" in args[0] or ">" in args[0]):
            raise GraphError(GraphErrorCode.INTERNAL_ERROR, "refusing shell-like argv")

        argv = [str(self.runtime.executable), *args]
        env = build_minimal_env(bin_dir=self.runtime.pin.bin_dir)
        if env_extra:
            for k, v in env_extra.items():
                upper = k.upper()
                if upper == "CURSOR_API_KEY" or any(s in upper for s in _SECRET_SUBSTR):
                    continue
                if upper == "GRAPHIFY_QUERY_LOG_RESPONSES":
                    continue
                env[k] = v
        env["GRAPHIFY_QUERY_LOG_DISABLE"] = "1"

        loop = asyncio.get_running_loop()
        started = loop.time()
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(cwd),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise GraphError(
                GraphErrorCode.GRAPHIFY_RUNTIME_NOT_INSTALLED,
                "graphify executable not found",
            ) from exc

        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout_s or self.timeout_s,
            )
        except asyncio.TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise GraphError(GraphErrorCode.TIMEOUT, "graphify timeout") from exc
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise GraphError(GraphErrorCode.CANCELLED, "graphify cancelled") from None

        duration_ms = int((loop.time() - started) * 1000)
        stdout = stdout_b[: self.max_stdout_bytes].decode("utf-8", errors="replace")
        stderr = stderr_b[: self.max_stderr_bytes].decode("utf-8", errors="replace")
        return RunnerResult(
            argv=argv,
            returncode=int(proc.returncode or 0),
            stdout=stdout,
            stderr=stderr,
            duration_ms=duration_ms,
            env_keys=tuple(sorted(env.keys())),
        )
