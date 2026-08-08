from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode

FORBIDDEN_COMMAND_IDS = frozenset(
    {
        "npm_install",
        "pip_install",
        "uv_add",
        "pnpm_add",
        "yarn_add",
        "shell",
        "git_commit",
        "git_push",
    }
)

SECRET_ENV_KEYS = frozenset(
    {
        "CURSOR_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_ACCESS_KEY_ID",
        "SSH_AUTH_SOCK",
        "GITHUB_TOKEN",
        "GH_TOKEN",
        "NPM_TOKEN",
        "PASSWORD",
        "SECRET",
        "TOKEN",
        "CREDENTIAL",
    }
)


@dataclass(frozen=True)
class CommandDescriptor:
    command_id: str
    executable: str
    args: tuple[str, ...] = ()
    timeout_ms: int = 60_000
    env_allowlist: tuple[str, ...] = ()
    network: str = "denied"
    max_stdout_bytes: int = 200_000
    max_stderr_bytes: int = 100_000
    allowed_exit_codes: tuple[int, ...] = (0,)


@dataclass
class CommandRegistry:
    commands: dict[str, CommandDescriptor] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> CommandRegistry:
        if not path.is_file():
            return cls({})
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        commands: dict[str, CommandDescriptor] = {}
        raw_cmds = data.get("commands") or {}
        for cid, raw in raw_cmds.items():
            if cid in FORBIDDEN_COMMAND_IDS:
                continue
            commands[cid] = CommandDescriptor(
                command_id=cid,
                executable=str(raw["executable"]),
                args=tuple(raw.get("args") or []),
                timeout_ms=int(raw.get("timeout_ms", 60_000)),
                env_allowlist=tuple(raw.get("env_allowlist") or []),
                network=str(raw.get("network", "denied")),
                max_stdout_bytes=int(raw.get("max_stdout_bytes", 200_000)),
                max_stderr_bytes=int(raw.get("max_stderr_bytes", 100_000)),
                allowed_exit_codes=tuple(raw.get("allowed_exit_codes") or [0]),
            )
        return cls(commands)

    def get(self, command_id: str) -> CommandDescriptor:
        if command_id in FORBIDDEN_COMMAND_IDS:
            raise DeveloperError(
                DeveloperErrorCode.COMMAND_DENIED,
                f"command_id {command_id} is forbidden",
            )
        if command_id not in self.commands:
            raise DeveloperError(
                DeveloperErrorCode.COMMAND_NOT_REGISTERED,
                f"command_id {command_id} is not registered",
            )
        return self.commands[command_id]
