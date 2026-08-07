from __future__ import annotations

from pathlib import Path

from jarvis_graphify.runner import build_minimal_env


def test_runner_env_has_no_proxy_or_api_keys(tmp_path: Path) -> None:
    env = build_minimal_env(bin_dir=tmp_path)
    for banned in (
        "CURSOR_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "GRAPHIFY_QUERY_LOG_RESPONSES",
    ):
        assert banned not in env
    assert env["GRAPHIFY_QUERY_LOG_DISABLE"] == "1"
