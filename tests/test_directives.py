"""Verify header directives through resolved values and public exceptions."""

import tomllib
from pathlib import Path

import pytest

import wtoml


def test_define_reads_toml_values_with_bom_crlf_and_comments() -> None:
    """Parse typed macros across a BOM, CRLF line breaks, and ordinary comments."""
    source = "\ufeff" + "\r\n".join(
        [
            "# Header comment",
            "",
            '  #!define _label1 = "part#one" # trailing comment',
            "#!define limits = [1, 2, 3]",
            "#!define metadata = { active = true, count = 4 }",
            "#!define started_at = 2026-12-07T14:03:02+05:30",
            'label = "${_label1}"',
            'limits = "${limits}"',
            'metadata = "${metadata}"',
            'started_at = "${started_at}"',
        ]
    )
    expected = tomllib.loads(
        'label = "part#one"\n'
        "limits = [1, 2, 3]\n"
        "metadata = { active = true, count = 4 }\n"
        "started_at = 2026-12-07T14:03:02+05:30\n"
    )
    assert wtoml.loads(source) == expected


def test_macro_expression_uses_the_final_context() -> None:
    """A referenced macro sees a caller override rather than its original default."""
    source = """
#!define base_lr = 0.001
#!define warm_lr = "${base_lr * 0.1}"
warmup = "${warm_lr}"
"""
    assert wtoml.loads(source, context={"base_lr": 0.01}) == {"warmup": pytest.approx(0.001)}


@pytest.mark.parametrize(
    ("source", "line"),
    [
        ("x = 1\n#!script helper.py", 2),
        ("[settings]\n\t#!define x = 1", 2),
        ("x = 1\n\n# Body comment\n  #!define y = 2", 4),
        ('value = """\n  #!script helper.py\n"""\n', 2),
    ],
    ids=["body", "table-header", "after-comment", "inside-multiline-string"],
)
def test_directives_are_rejected_after_the_header(source: str, line: int) -> None:
    """Reject directive-shaped lines after the body starts, with their original line number."""
    with pytest.raises(wtoml.WtomlParseError, match=rf"(?i)\bline {line}\b"):
        wtoml.loads(source)


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("#!define x = 1\n#!define x = 2", "Duplicate macro"),
        ("#!define 2bad = 1", "Invalid macro name"),
        ("#!define train.lr = 1", "Invalid macro name"),
        ("#!define x = [", "Invalid TOML value"),
        ("#!unknown x", "Unknown header directive"),
        ("#!script ", "Script path must not be empty"),
        ("#!script ''", "Script path must not be empty"),
        ('#!script ""', "Script path must not be empty"),
    ],
    ids=[
        "duplicate",
        "leading-digit",
        "dotted",
        "invalid-value",
        "unknown",
        "blank",
        "single",
        "double",
    ],
)
def test_malformed_header_reports_a_parse_error(source: str, reason: str) -> None:
    """Reject invalid directives as parse errors rather than deferring them to evaluation."""
    with pytest.raises(wtoml.WtomlParseError, match=reason):
        wtoml.loads(source)


def test_header_script_requires_opt_in_before_loading(tmp_path: Path) -> None:
    """Reject even an existing runnable header script when execution is not authorized."""
    script = tmp_path / "helper.py"
    script.write_text('raise RuntimeError("The script must not execute")\n', encoding="utf-8")

    with pytest.raises(wtoml.WtomlEvalError, match="allow_script=True"):
        wtoml.loads("#!script ./helper.py\nvalue = 1", base_dir=tmp_path, allow_script=False)
