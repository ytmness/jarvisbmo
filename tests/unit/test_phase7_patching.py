"""Unit tests for Developer Mode patch utilities."""

from __future__ import annotations

import pytest

from jarvis_core.developer.patching import (
    apply_unified_diff,
    normalize_relative_path,
    parse_unified_diff,
)
from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode


def test_normalize_relative_path_ok() -> None:
    assert normalize_relative_path("src/discounts.py") == "src/discounts.py"
    assert normalize_relative_path(r"src\catalog.py") == "src/catalog.py"
    assert normalize_relative_path("./src/./discounts.py") == "src/discounts.py"


@pytest.mark.parametrize(
    "raw",
    [
        "/etc/passwd",
        "~/.ssh/id_rsa",
        "C:/Windows/system32",
        "../secrets",
        "src/../../.env",
        "",
        "   ",
    ],
)
def test_normalize_relative_path_denied(raw: str) -> None:
    with pytest.raises(DeveloperError) as ei:
        normalize_relative_path(raw)
    assert ei.value.code == DeveloperErrorCode.PATH_ESCAPE


def test_parse_unified_diff_basic() -> None:
    patch = (
        "--- a/src/discounts.py\n"
        "+++ b/src/discounts.py\n"
        "@@ -1,3 +1,3 @@\n"
        " line1\n"
        "-old\n"
        "+new\n"
        " line3\n"
    )
    hunks = parse_unified_diff(patch)
    assert len(hunks) == 1
    assert hunks[0].old_start == 1
    assert hunks[0].target_path == "src/discounts.py"
    assert "-old" in hunks[0].lines
    assert "+new" in hunks[0].lines


def test_parse_unified_diff_empty_rejected() -> None:
    with pytest.raises(DeveloperError) as ei:
        parse_unified_diff("   ")
    assert ei.value.code == DeveloperErrorCode.PATCH_REJECTED


def test_parse_unified_diff_binary_denied() -> None:
    with pytest.raises(DeveloperError) as ei:
        parse_unified_diff("GIT binary patch\nliteral 0\n")
    assert ei.value.code == DeveloperErrorCode.UNSUPPORTED_OPERATION


def test_apply_unified_diff_replaces_line() -> None:
    original = "a\nb\nc\n"
    patch = (
        "--- a/f.py\n"
        "+++ b/f.py\n"
        "@@ -1,3 +1,3 @@\n"
        " a\n"
        "-b\n"
        "+B\n"
        " c\n"
    )
    assert apply_unified_diff(original, patch) == "a\nB\nc\n"


def test_apply_unified_diff_context_mismatch() -> None:
    original = "only\n"
    patch = (
        "--- a/f.py\n"
        "+++ b/f.py\n"
        "@@ -1,2 +1,2 @@\n"
        " missing\n"
        "-x\n"
        "+y\n"
    )
    with pytest.raises(DeveloperError) as ei:
        apply_unified_diff(original, patch)
    assert ei.value.code == DeveloperErrorCode.PATCH_APPLY_FAILED
