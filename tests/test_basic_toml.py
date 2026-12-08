"""Exercise the public TOML read and write APIs against Python's standard parser."""

import tomllib
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path

import pytest

import wtoml


@pytest.mark.parametrize("allow_script", [False, True])
def test_raw_mode_skips_scripts_and_templates(tmp_path: Path, allow_script: bool) -> None:
    """Raw mode ignores script authorization and returns literal templates, even with opt-in."""
    helper = tmp_path / "helper.py"
    helper.write_text(
        'raise RuntimeError("Raw mode must not execute this script")\n', encoding="utf-8"
    )
    source = '#!script ./helper.py\nvalue = "${missing}"\nmarker = "null"\n'

    assert wtoml.loads(
        source,
        base_dir=tmp_path,
        script=helper,
        allow_script=allow_script,
        resolve=False,
        none_value="null",
    ) == {"value": "${missing}", "marker": None}


def test_standard_toml_round_trip_matches_tomllib() -> None:
    """Parse and serialize standard TOML types without changing their meaning or types."""
    source = """
    integer = -42
    ratio = 1.25
    enabled = true
    label = "sample"
    array = [1, "two", false]
    utc = 2026-12-07T04:05:06Z
    offset = 2026-12-07T04:05:06.123456-03:30
    local = 2026-12-07T04:05:06
    day = 2026-12-07
    clock = 04:05:06.123456

    [train.optimizer]
    name = "adam"

    [[jobs]]
    id = 1

    [[jobs]]
    id = 2
    """
    parsed = wtoml.loads(source)
    expected = tomllib.loads(source)
    assert parsed == expected
    assert {key: type(value) for key, value in parsed.items()} == {
        key: type(value) for key, value in expected.items()
    }
    offset = parsed["offset"]
    assert isinstance(offset, datetime)
    assert offset.utcoffset() == timedelta(hours=-3, minutes=-30)

    serialized = wtoml.dumps(expected)
    reparsed = tomllib.loads(serialized)
    assert reparsed == expected
    assert reparsed["offset"].utcoffset() == offset.utcoffset()
    assert wtoml.loads(serialized) == expected


@pytest.mark.parametrize("as_string", [False, True], ids=["path", "str"])
def test_load_and_dump_paths(tmp_path: Path, as_string: bool) -> None:
    """Both path forms round-trip UTF-8 data and count characters rather than bytes."""
    path = tmp_path / "config.toml"
    destination = str(path) if as_string else path
    data = {"label": "caf\N{LATIN SMALL LETTER E WITH ACUTE}"}

    count = wtoml.dump(data, destination)
    text = path.read_text(encoding="utf-8")
    assert count == len(text)
    assert tomllib.loads(text) == data
    assert wtoml.load(destination) == data


def test_load_and_dump_leave_text_streams_open() -> None:
    """Use a stream from its current position and leave ownership with the caller."""
    prefix = "# Existing text\n"
    stream = StringIO(prefix)
    stream.seek(len(prefix))
    data = {"label": "caf\N{LATIN SMALL LETTER E WITH ACUTE}"}

    count = wtoml.dump(data, stream)
    assert not stream.closed
    assert count == len(stream.getvalue()) - len(prefix)

    stream.seek(len(prefix))
    assert wtoml.load(stream) == data
    assert not stream.closed


def test_none_without_marker_omits_table_entries_and_rejects_array_items() -> None:
    """Without a marker, omit None in tables but reject it in arrays."""
    assert tomllib.loads(wtoml.dumps({"missing": None, "table": {"missing": None, "keep": 1}})) == {
        "table": {"keep": 1}
    }
    with pytest.raises(ValueError, match="none_value"):
        wtoml.dumps({"array": [1, None]})


def test_none_marker_round_trips_in_tables_and_arrays() -> None:
    """Encode and decode the configured marker recursively and leave keys untouched."""
    data = {"null": None, "items": [None, {"nested": None}], "keep": "NULL"}
    text = wtoml.dumps(data, none_value="null")

    assert tomllib.loads(text) == {
        "null": "null",
        "items": ["null", {"nested": "null"}],
        "keep": "NULL",
    }
    assert wtoml.loads(text, none_value="null") == data
    assert wtoml.loads(text) == tomllib.loads(text)


def test_template_none_does_not_require_a_marker() -> None:
    """A whole expression can produce None independently of the read marker."""
    assert wtoml.loads('value = "${None}"') == {"value": None}


def test_pretty_indents_arrays_without_changing_values() -> None:
    """Pretty mode expands an array over multiple lines, preserving valid TOML."""
    data = {"values": [1, 2, 3]}
    compact = wtoml.dumps(data, pretty=False)
    pretty = wtoml.dumps(data, pretty=True)

    assert len(compact.splitlines()) == 1
    assert any(line.startswith(" ") and line.strip() == "1," for line in pretty.splitlines())
    assert tomllib.loads(compact) == tomllib.loads(pretty) == data


@pytest.mark.parametrize(
    "value", [b"abc", bytearray(b"abc"), object()], ids=["bytes", "bytearray", "object"]
)
def test_dumps_rejects_unsupported_python_values(value: object) -> None:
    """Reject unsupported values instead of coercing binary data into integer arrays."""
    with pytest.raises(TypeError):
        wtoml.dumps({"value": value})


def test_invalid_toml_is_reported_as_wtoml_parse_error() -> None:
    """Expose the public parse exception with the failing source line."""
    with pytest.raises(wtoml.WtomlParseError, match="line 2"):
        wtoml.loads('valid = true\ninvalid = [1, "x"\n')
