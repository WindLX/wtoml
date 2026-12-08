"""Exercise typed interpolation, dependency resolution, and the AST allowlist."""

import json

import pytest

import wtoml


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("${port}", 8080),
        ("${1.25}", 1.25),
        ("${port > 0}", True),
        ("${[1, 2]}", [1, 2]),
        ("${{'outer': {'inner': 2}}}", {"outer": {"inner": 2}}),
        ("${None}", None),
        ("port-${port}-${True}", "port-8080-True"),
        ("${str(port)}", "8080"),
        ("${'right brace } in a quoted string'}", "right brace } in a quoted string"),
        ("$${not_a_template} $$", "${not_a_template} $"),
        ("$${not_a_template}", "${not_a_template}"),
    ],
    ids=[
        "integer",
        "float",
        "boolean",
        "list",
        "nested-dict",
        "none",
        "mixed-text",
        "explicit-string",
        "quoted-brace",
        "escaped-dollars",
        "escaped-expression",
    ],
)
def test_template_values_and_interpolation(template: str, expected: object) -> None:
    """Preserve whole-expression types and treat mixed or escaped text as strings."""
    result = wtoml.loads(f"value = {json.dumps(template)}", context={"port": 8080})["value"]
    assert type(result) is type(expected)
    assert result == expected


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("(3, 4)", (3, 4)),
        ("{1, 2}", {1, 2}),
        ("[0, 1, 2, 3][::-2]", [3, 1]),
        ("'abcd'[1:3]", "bc"),
        ("{'x': 7}.x + [2][0]", 9),
        ("2 ** 3 - -1", 9),
        ("not False and 1 < 2 <= 2", True),
        ("3 if 2 in [1, 2] else missing", 3),
        ("0 or 7", 7),
        ("0 and missing", 0),
    ],
    ids=[
        "tuple",
        "set",
        "reverse-slice",
        "string-slice",
        "mapping-and-index",
        "binary-unary",
        "chained-compare",
        "condition",
        "or",
        "and",
    ],
)
def test_allowed_expression_nodes(expression: str, expected: object) -> None:
    """Evaluate allowed nodes with Python semantics, including short-circuiting."""
    value = wtoml.loads(f"value = {json.dumps('${' + expression + '}')}")["value"]
    assert type(value) is type(expected)
    assert value == expected


def test_context_overrides_macro_and_macro_overrides_root_field() -> None:
    """Apply precedence to references without replacing the original document field."""
    source = """
#!define port = 7001
port = 7000
root_only = 9000
chosen = "${port}"
copied = "${root_only}"
"""
    assert wtoml.loads(source) == {"port": 7000, "root_only": 9000, "chosen": 7001, "copied": 9000}
    assert wtoml.loads(source, context={"port": 7002}) == {
        "port": 7000,
        "root_only": 9000,
        "chosen": 7002,
        "copied": 9000,
    }


def test_sibling_and_cross_table_references_resolve_at_field_granularity() -> None:
    """Resolve siblings and aliased tables without forcing unrelated fields first."""
    source = """
    alias = "${train}"

    [train]
    lr = "${alias.batch_size * settings.scale}"
    batch_size = 32
    sibling = "${train.batch_size}"

    [settings]
    scale = 0.001
    copied = "${train.lr}"
    """
    assert wtoml.loads(source) == {
        "alias": {"lr": 0.032, "batch_size": 32, "sibling": 32},
        "train": {"lr": 0.032, "batch_size": 32, "sibling": 32},
        "settings": {"scale": 0.001, "copied": 0.032},
    }


def test_array_tables_and_nested_values_resolve_without_evaluating_keys() -> None:
    """Resolve values at any depth but keep literal template text in keys."""
    source = """
    seed = 4
    "${not_defined}" = "${seed}"
    nested = [["${seed + 1}"], [{ "${other_key}" = "${seed + 2}" }]]

    [[jobs]]
    value = "${jobs[1].value}"

    [[jobs]]
    value = "${seed * 2}"
    """
    assert wtoml.loads(source) == {
        "seed": 4,
        "${not_defined}": 4,
        "nested": [[5], [{"${other_key}": 6}]],
        "jobs": [{"value": 8}, {"value": 8}],
    }


@pytest.mark.parametrize(
    ("template", "expression", "reason"),
    [
        ("${missing}", "missing", "Undefined variable"),
        ("${port +", "port +", "Unclosed template expression"),
        ("${1 + }", "1 + ", "invalid syntax"),
        ("${lambda: 1}", "lambda: 1", "Unsupported expression node"),
        ("${train.__class__}", "train.__class__", "Double-underscore attribute"),
        ("${unregistered()}", "unregistered()", "Only registered resolver names"),
        ("${True or (lambda: 0)}", "True or (lambda: 0)", "Unsupported expression node"),
        ("${1 if True else unregistered()}", "1 if True else unregistered()", "Only registered"),
    ],
    ids=["undefined", "unclosed", "syntax", "lambda", "dunder", "call", "dead-lambda", "dead-call"],
)
def test_expression_errors_include_path_and_original_expression(
    template: str, expression: str, reason: str
) -> None:
    """Report exact expression text and the nested path for syntax and safety errors."""
    source = f"[train]\nsteps = [0, {json.dumps(template)}]"
    with pytest.raises(wtoml.WtomlEvalError, match=reason) as caught:
        wtoml.loads(source)

    assert caught.value.field_path == "train.steps[1]"
    assert caught.value.expression == expression


@pytest.mark.parametrize(
    ("source", "chain", "field", "expression"),
    [
        ('a = "${a}"', "a -> a", "a", "a"),
        ('a = "${b}"\nb = "${c}"\nc = "${a}"', "a -> b -> c -> a", "c", "a"),
        (
            '#!define a = "${b}"\n#!define b = "${a}"\nresult = "${a}"',
            "macro.a -> macro.b -> macro.a",
            "macro.b",
            "a",
        ),
    ],
    ids=["direct", "indirect", "macro"],
)
def test_cycles_report_the_reference_chain(
    source: str, chain: str, field: str, expression: str
) -> None:
    """Identify the dependency chain and the expression that closes the cycle."""
    with pytest.raises(wtoml.WtomlEvalError, match="Circular reference") as caught:
        wtoml.loads(source)

    assert chain in str(caught.value)
    assert caught.value.field_path == field
    assert caught.value.expression == expression
