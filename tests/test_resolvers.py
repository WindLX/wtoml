"""Verify built-in and caller resolvers, script exports, and path handling."""

import math
from pathlib import Path

import pytest

import wtoml


def test_builtin_env_reads_environment_and_uses_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the real environment and return the supplied default or None when absent."""
    monkeypatch.setenv("WTOML_TEST_PRESENT", "configured")
    monkeypatch.delenv("WTOML_TEST_ABSENT", raising=False)
    assert wtoml.loads("""
    present = "${env('WTOML_TEST_PRESENT', 'ignored')}"
    default = "${env('WTOML_TEST_ABSENT', default='fallback')}"
    missing = "${env('WTOML_TEST_ABSENT')}"
    """) == {"present": "configured", "default": "fallback", "missing": None}


def test_builtin_conversion_math_and_path_resolvers() -> None:
    """Expose the documented conversion, aggregation, math, and path functions."""
    result = wtoml.loads("""
    integer = "${int('42')}"
    decimal = "${float('1.25')}"
    string = "${str(42)}"
    flag = "${bool(0)}"
    length = "${len([1, 2, 3])}"
    smallest = "${min(3, 5, 1)}"
    largest = "${max([3, 5, 1])}"
    total = "${sum([1, 2, 3, 4])}"
    rounded = "${round(2.375, 2)}"
    magnitude = "${abs(-7)}"
    power = "${pow(2, 5)}"
    joined = "${path('config', 'models', 'default.toml')}"
    """)
    assert type(result["integer"]) is int
    assert type(result["decimal"]) is float
    assert result["flag"] is False
    assert result == {
        "integer": 42,
        "decimal": 1.25,
        "string": "42",
        "flag": False,
        "length": 3,
        "smallest": 1,
        "largest": 5,
        "total": 10,
        "rounded": 2.38,
        "magnitude": 7,
        "power": 32,
        "joined": str(Path("config") / "models" / "default.toml"),
    }


def test_builtin_math_functions_and_constants() -> None:
    """Support common math module functions and fallback constants without shadowing user names."""
    result = wtoml.loads("""
    ceil_val = "${ceil(2.1)}"
    floor_val = "${floor(2.9)}"
    trunc_val = "${trunc(-2.9)}"
    gcd_val = "${gcd(12, 18)}"
    lcm_val = "${lcm(4, 6)}"
    root = "${sqrt(9)}"
    exponential = "${exp(0)}"
    natural_log = "${log(e)}"
    log_base_2 = "${log2(8)}"
    log_base_10 = "${log10(1000)}"
    sine = "${sin(pi / 2)}"
    cosine = "${cos(0)}"
    tangent = "${tan(0)}"
    arc_sin = "${asin(1)}"
    arc_cos = "${acos(1)}"
    arc_tan = "${atan(0)}"
    arc_tan2 = "${atan2(1, 1)}"
    hypotenuse = "${hypot(3, 4)}"
    rad = "${radians(180)}"
    deg = "${degrees(tau)}"
    float_abs = "${fabs(-3.5)}"
    signed = "${copysign(2.5, -1)}"
    close = "${isclose(0.1 + 0.2, 0.3)}"
    finite = "${isfinite(1.5)}"
    """)
    assert result["ceil_val"] == 3
    assert result["floor_val"] == 2
    assert result["trunc_val"] == -2
    assert result["gcd_val"] == 6
    assert result["lcm_val"] == 12
    assert result["root"] == pytest.approx(3.0)
    assert result["exponential"] == pytest.approx(1.0)
    assert result["natural_log"] == pytest.approx(1.0)
    assert result["log_base_2"] == pytest.approx(3.0)
    assert result["log_base_10"] == pytest.approx(3.0)
    assert result["sine"] == pytest.approx(1.0)
    assert result["cosine"] == pytest.approx(1.0)
    assert result["tangent"] == pytest.approx(0.0)
    assert result["arc_sin"] == pytest.approx(math.pi / 2)
    assert result["arc_cos"] == pytest.approx(0.0)
    assert result["arc_tan"] == pytest.approx(0.0)
    assert result["arc_tan2"] == pytest.approx(math.pi / 4)
    assert result["hypotenuse"] == pytest.approx(5.0)
    assert result["rad"] == pytest.approx(math.pi)
    assert result["deg"] == pytest.approx(360.0)
    assert result["float_abs"] == pytest.approx(3.5)
    assert result["signed"] == pytest.approx(-2.5)
    assert result["close"] is True
    assert result["finite"] is True

    # User-defined context, macro, and document keys take precedence over built-in constants.
    assert wtoml.loads('e = 10\nval = "${e + 1}"') == {"e": 10, "val": 11}
    assert wtoml.loads('val = "${pi}"', context={"pi": 3}) == {"val": 3}


def test_caller_resolver_receives_positional_and_keyword_arguments() -> None:
    """Call an explicitly registered function with evaluated Python arguments."""

    def make_label(name: str, *, level: int) -> str:
        """Combine the name and level into a label."""
        return f"{name}:{level}"

    source = """label = "${make_label('worker', level=2 + 1)}" """
    assert wtoml.loads(source, resolvers={"make_label": make_label}) == {"label": "worker:3"}


@pytest.mark.parametrize(
    ("declarations", "excluded_name"),
    [
        (
            "from collections import UserDict\n"
            "RESOLVERS = UserDict({'chosen': _private})\n"
            "__all__ = ['listed']\n",
            "listed",
        ),
        ("chosen = _private\n__all__ = ['chosen']\n", "public"),
        ("chosen = _private\n", "_private"),
    ],
    ids=["resolvers-mapping", "all", "public-callables"],
)
def test_script_exports_only_names_selected_by_its_export_rule(
    tmp_path: Path, declarations: str, excluded_name: str
) -> None:
    """Honor RESOLVERS first, then __all__, then public top-level callables."""
    (tmp_path / "exports.py").write_text(
        "def _private(): return 'selected'\n"
        "def listed(): return 'listed'\n"
        "def public(): return 'public'\n" + declarations,
        encoding="utf-8",
    )
    header = "#!script exports.py\n"

    assert wtoml.loads(
        header + 'value = "${chosen()}"',
        allow_script=True,
        base_dir=tmp_path,
    ) == {"value": "selected"}

    with pytest.raises(wtoml.WtomlEvalError, match="Only registered resolver names"):
        wtoml.loads(
            header + 'value = "${' + excluded_name + '()}"',
            allow_script=True,
            base_dir=tmp_path,
        )


def test_resolver_precedence(tmp_path: Path) -> None:
    """Override a built-in in each layer, with later header scripts winning ties."""
    for filename, label in [
        ("first.py", "first"),
        ("second helper.py", "second"),
        ("explicit.py", "explicit"),
    ]:
        (tmp_path / filename).write_text(f"def str(value): return {label!r}\n", encoding="utf-8")
    body = 'value = "${str(42)}"'
    first = "#!script first.py\n"
    both = first + '#!script "second helper.py"\n'

    assert wtoml.loads(body) == {"value": "42"}
    assert wtoml.loads(first + body, base_dir=tmp_path, allow_script=True) == {"value": "first"}
    assert wtoml.loads(both + body, base_dir=tmp_path, allow_script=True) == {"value": "second"}
    assert wtoml.loads(both + body, base_dir=tmp_path, allow_script=True, script="explicit.py") == {
        "value": "explicit"
    }
    assert wtoml.loads(
        both + body,
        base_dir=tmp_path,
        allow_script=True,
        script="explicit.py",
        resolvers={"str": lambda value: "caller"},
    ) == {"value": "caller"}


def test_relative_script_paths_use_config_parent_or_text_base_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolve the same relative path against the documented base for each read API."""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    config_path = config_dir / "settings.toml"
    source = "#!script './helper.py'\n" + 'value = "${origin()}"'
    config_path.write_text(source, encoding="utf-8")
    (config_dir / "helper.py").write_text("def origin(): return 'config'\n", encoding="utf-8")
    (tmp_path / "helper.py").write_text("def origin(): return 'cwd'\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert wtoml.load(config_path, allow_script=True) == {"value": "config"}
    assert wtoml.loads(source, allow_script=True, base_dir=config_dir) == {"value": "config"}
    assert wtoml.loads(source, allow_script=True) == {"value": "cwd"}


@pytest.mark.parametrize(
    ("filename", "source", "reason"),
    [
        ("missing.py", None, "Could not load resolver script"),
        ("not_python.txt", "def name(): return 1\n", r"Expected a \.py file"),
        ("bad_mapping.py", "RESOLVERS = {'name': 1}\n", "not callable"),
        ("bad_all.py", "__all__ = ['name']\nname = 1\n", "not callable"),
        ("runtime_error.py", "raise RuntimeError('script failed')\n", "script failed"),
    ],
    ids=["missing", "suffix", "mapping-noncallable", "all-noncallable", "runtime-error"],
)
def test_script_failures_are_reported_as_evaluation_errors(
    tmp_path: Path, filename: str, source: str | None, reason: str
) -> None:
    """Surface load and export errors with the script's filename and diagnostic."""
    if source is not None:
        (tmp_path / filename).write_text(source, encoding="utf-8")

    with pytest.raises(wtoml.WtomlEvalError, match=reason) as caught:
        wtoml.loads(f"#!script {filename}\nvalue = 1", allow_script=True, base_dir=tmp_path)
    assert filename in str(caught.value)
