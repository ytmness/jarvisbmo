from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from jarvis_commands.registry import SECRET_ENV_KEYS, CommandRegistry
from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode


class SafeCommandRunner:
    """Execute only registered command_ids with shell=False and sanitized env."""

    def __init__(self, registry: CommandRegistry) -> None:
        self.registry = registry

    def build_env(self, allowlist: tuple[str, ...] | list[str]) -> dict[str, str]:
        env: dict[str, str] = {}
        # Minimal required process identity without secrets.
        for key in ("SystemRoot", "SYSTEMROOT", "WINDIR", "Path", "PATH", "TEMP", "TMP"):
            if key in os.environ:
                env[key] = os.environ[key]
        for key in allowlist:
            upper = key.upper()
            if upper in SECRET_ENV_KEYS or any(
                s in upper for s in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")
            ):
                continue
            if key in os.environ:
                env[key] = os.environ[key]
        # Explicit strip
        for banned in SECRET_ENV_KEYS:
            env.pop(banned, None)
        return env

    async def run(
        self,
        command_id: str,
        *,
        cwd: Path,
        env_extra: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        desc = self.registry.get(command_id)
        if desc.network != "denied":
            raise DeveloperError(
                DeveloperErrorCode.NETWORK_ACTION_REQUIRED,
                f"command {command_id} requires network which is denied in F7",
            )
        exe = desc.executable
        resolved = shutil.which(exe) if not Path(exe).is_file() else exe
        if not resolved:
            raise DeveloperError(
                DeveloperErrorCode.COMMAND_NOT_REGISTERED,
                f"executable not found: {exe}",
            )
        cwd = cwd.resolve()
        env = self.build_env(desc.env_allowlist)
        if env_extra:
            for k, v in env_extra.items():
                if k.upper() in SECRET_ENV_KEYS:
                    continue
                env[k] = v
        argv = [resolved, *desc.args]
        started = time.perf_counter()
        proc = subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            shell=False,
            env=env,
            timeout=max(1, desc.timeout_ms / 1000),
            check=False,
        )
        duration_ms = int((time.perf_counter() - started) * 1000)
        stdout = (proc.stdout or "")[: desc.max_stdout_bytes]
        stderr = (proc.stderr or "")[: desc.max_stderr_bytes]
        passed = proc.returncode in desc.allowed_exit_codes
        return {
            "command_id": command_id,
            "argv": argv,
            "exit_code": proc.returncode,
            "passed": passed,
            "stdout": stdout,
            "stderr": stderr,
            "duration_ms": duration_ms,
            "cwd": str(cwd),
        }
