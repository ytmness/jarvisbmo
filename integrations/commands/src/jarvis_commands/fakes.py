from __future__ import annotations

from pathlib import Path
from typing import Any

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode


class FakeCommandRunner:
    def __init__(self) -> None:
        self.results: dict[str, dict[str, Any]] = {}
        self.calls: list[str] = []
        self.fail_once: set[str] = set()

    def set_result(self, command_id: str, *, passed: bool = True, exit_code: int = 0) -> None:
        self.results[command_id] = {
            "command_id": command_id,
            "argv": [command_id],
            "exit_code": exit_code if not passed else 0,
            "passed": passed,
            "stdout": "ok" if passed else "fail",
            "stderr": "" if passed else "failed",
            "duration_ms": 1,
            "cwd": "",
        }

    async def run(
        self,
        command_id: str,
        *,
        cwd: Path,
        env_extra: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(command_id)
        if command_id in {"npm_install", "pip_install", "uv_add"}:
            raise DeveloperError(
                DeveloperErrorCode.COMMAND_DENIED,
                f"{command_id} is forbidden",
            )
        if " " in command_id or "&&" in command_id or "|" in command_id:
            raise DeveloperError(
                DeveloperErrorCode.COMMAND_NOT_REGISTERED,
                "raw command lines are not accepted",
            )
        if command_id in self.fail_once:
            self.fail_once.remove(command_id)
            return {
                "command_id": command_id,
                "argv": [command_id],
                "exit_code": 1,
                "passed": False,
                "stdout": "",
                "stderr": "fail once",
                "duration_ms": 1,
                "cwd": str(cwd),
            }
        if command_id in self.results:
            out = dict(self.results[command_id])
            out["cwd"] = str(cwd)
            return out
        return {
            "command_id": command_id,
            "argv": [command_id],
            "exit_code": 0,
            "passed": True,
            "stdout": "ok",
            "stderr": "",
            "duration_ms": 1,
            "cwd": str(cwd),
        }
