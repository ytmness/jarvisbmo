from jarvis_diagnostics_cli.cli import session_env_exports


def test_session_env_exports_powershell_uses_quoted_assignment() -> None:
    snippet = session_env_exports("ses_abc", "tok_123", powershell=True)
    assert snippet == (
        "$env:JARVIS_SESSION_ID='ses_abc'\n$env:JARVIS_SESSION_TOKEN='tok_123'"
    )
    assert "export " not in snippet


def test_session_env_exports_posix_uses_export() -> None:
    snippet = session_env_exports("ses_abc", "tok_123", powershell=False)
    assert snippet == "export JARVIS_SESSION_ID=ses_abc\nexport JARVIS_SESSION_TOKEN=tok_123"
