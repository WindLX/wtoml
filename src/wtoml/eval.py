"""Evaluate templates with a closed AST interpreter and lazy document dependencies."""

from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from typing import SupportsIndex, cast

from wtoml.errors import WtomlEvalError
from wtoml.types import ContextMapping, ResolverMapping, TomlTable, TomlValue

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.MatMult: operator.matmul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
}
_UNARY = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Invert: operator.invert,
    ast.Not: operator.not_,
}
_COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}
_ALLOWED = frozenset(
    {
        ast.Constant,
        ast.Name,
        ast.Load,
        ast.Attribute,
        ast.Subscript,
        ast.Slice,
        ast.BinOp,
        ast.UnaryOp,
        ast.BoolOp,
        ast.And,
        ast.Or,
        ast.Compare,
        ast.In,
        ast.NotIn,
        ast.IfExp,
        ast.List,
        ast.Tuple,
        ast.Dict,
        ast.Set,
        ast.Call,
        ast.keyword,
        *_BINARY,
        *_UNARY,
        *_COMPARE,
    }
)
_START = re.compile(r"\$\$|\$\{")
_BUILTIN_CONSTANTS: Mapping[str, float] = {
    "pi": math.pi,
    "tau": math.tau,
    "e": math.e,
}


@dataclass(frozen=True)
class _Expression:
    """Raw text of one expression, without its template delimiters."""

    source: str


def _scan(text: str, field_path: str) -> Iterator[str | _Expression]:
    """Yield literal text and expressions from text, using field_path for delimiter errors."""
    cursor = 0
    while match := _START.search(text, cursor):
        if match.start() > cursor:
            yield text[cursor : match.start()]
        if match.group() == "$$":
            yield "$"
            cursor = match.end()
            continue

        # Only unquoted, uncommented braces contribute to the delimiter depth.
        start = index = match.end()
        depth = 1
        quote: str | None = None
        while index < len(text):
            char = text[index]
            if quote is not None:
                if char == "\\":
                    index += 2
                    continue
                if text.startswith(quote, index):
                    index += len(quote)
                    quote = None
                    continue
            elif char in ('"', "'"):
                quote = char * 3 if text.startswith(char * 3, index) else char
                index += len(quote)
                continue
            elif char == "#":
                newline = text.find("\n", index + 1)
                if newline == -1:
                    break
                index = newline
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    yield _Expression(text[start:index])
                    cursor = index + 1
                    break
            index += 1
        if depth != 0:
            raise WtomlEvalError(
                "Unclosed template expression", field_path=field_path, expression=text[start:]
            )
    if cursor < len(text):
        yield text[cursor:]


class _Source(Enum):
    """Distinguish raw document and macro paths even when their keys coincide."""

    DOCUMENT = auto()
    MACRO = auto()


class _State(Enum):
    """Evaluation state of one raw field or container."""

    UNVISITED = auto()
    EVALUATING = auto()
    DONE = auto()


type _Path = tuple[str | int, ...]


@dataclass(frozen=True)
class _Field:
    """A raw TOML value and its location in the document or macro namespace."""

    source: _Source
    path: _Path
    raw: TomlValue

    @property
    def label(self) -> str:
        """Return the dotted field path with brackets for array indices or nonidentifiers."""
        label = "macro" if self.source is _Source.MACRO else ""
        for part in self.path:
            if isinstance(part, str) and part.isidentifier():
                label = f"{label}.{part}" if label else part
            else:
                label += f"[{part!r}]"
        return label

    def child(self, part: str | int, raw: TomlValue) -> _Field:
        """Return the child with path component part and the supplied raw value."""
        return _Field(self.source, (*self.path, part), raw)


class _Evaluator:
    """Evaluate one document using independent caches for its raw field paths."""

    def __init__(
        self,
        data: TomlTable,
        macros: TomlTable,
        context: ContextMapping,
        resolvers: ResolverMapping,
    ) -> None:
        """Bind the document, macro and caller scopes and the callable resolver table."""
        self.data = data
        self.macros = macros
        self.context = context
        self.resolvers = resolvers
        self.states: dict[tuple[_Source, _Path], _State] = {}
        self.cache: dict[tuple[_Source, _Path], object] = {}
        self.stack: list[_Field] = []

    def _memoize(self, field: _Field, compute: Callable[[], object]) -> object:
        """Compute a field once, or report its cycle using the active dependency stack."""
        key = (field.source, field.path)
        match self.states.get(key, _State.UNVISITED):
            case _State.DONE:
                return self.cache[key]
            case _State.EVALUATING:
                start = next(
                    i for i, active in enumerate(self.stack) if (active.source, active.path) == key
                )
                chain = " -> ".join(item.label for item in (*self.stack[start:], field))
                raise WtomlEvalError(f"Circular reference: {chain}")
        self.states[key] = _State.EVALUATING
        self.stack.append(field)
        try:
            result = compute()
            self.cache[key] = result
            self.states[key] = _State.DONE
            return result
        finally:
            self.stack.pop()
            if self.states[key] is _State.EVALUATING:
                del self.states[key]

    def _read(self, value: object) -> object:
        """Resolve scalar references, leaving raw containers lazy for child selection."""
        if not isinstance(value, _Field):
            return value
        if isinstance(value.raw, str):
            text = value.raw
            return self._memoize(value, lambda: self._expand(text, value.label))
        if isinstance(value.raw, (dict, list)):
            return value
        return value.raw

    def _value(self, value: object) -> object:
        """Materialize a lazy field or pass through an ordinary Python result."""
        result = self._read(value)
        if not isinstance(result, _Field):
            return result
        # A shallowly evaluated alias still contributes an edge when materialized.
        alias = value if isinstance(value, _Field) and isinstance(value.raw, str) else None
        if alias is not None:
            self.stack.append(alias)
        try:
            return self._memoize(result, lambda: self._container(result))
        except WtomlEvalError as exc:
            if exc.field_path is None and alias is not None and isinstance(alias.raw, str):
                raise WtomlEvalError(
                    exc.reason, field_path=alias.label, expression=alias.raw[2:-1]
                ) from exc
            raise
        finally:
            if alias is not None:
                self.stack.pop()

    def _container(self, field: _Field) -> dict[str, object] | list[object]:
        """Resolve all children of a raw container, preserving its original keys."""
        raw = field.raw
        if isinstance(raw, dict):
            return {key: self._value(field.child(key, value)) for key, value in raw.items()}
        assert isinstance(raw, list)
        return [self._value(field.child(index, item)) for index, item in enumerate(raw)]

    def _select(self, value: object, key: object, *, attribute: bool = False) -> object:
        """Select a child lazily; dot access is available only for mapping keys."""
        value = self._read(value)
        if isinstance(value, _Field):
            raw = value.raw
            if isinstance(raw, dict):
                if not isinstance(key, str):
                    raise TypeError("TOML table keys must be strings")
                return value.child(key, raw[key])
            if isinstance(raw, list) and not attribute:
                if isinstance(key, slice):
                    return [self._value(value.child(i, raw[i])) for i in range(len(raw))[key]]
                if isinstance(key, SupportsIndex):
                    index = range(len(raw))[operator.index(key)]
                    return value.child(index, raw[index])
                raise TypeError("Sequence indices must be integers or slices")
        if isinstance(value, Mapping):
            return cast("Mapping[object, object]", value)[key]
        if not attribute and isinstance(value, Sequence):
            sequence = cast("Sequence[object]", value)
            if isinstance(key, SupportsIndex):
                return sequence[operator.index(key)]
            if isinstance(key, slice):
                return sequence[cast("slice[int | None, int | None, int | None]", key)]
            raise TypeError("Sequence indices must be integers or slices")
        if attribute:
            raise TypeError("Attribute access is only allowed on mappings")
        raise TypeError(f"Cannot index {type(value).__name__}")

    def _truth(self, value: object) -> bool:
        """Test truthiness without forcing children of a raw container."""
        value = self._read(value)
        return bool(value.raw if isinstance(value, _Field) else value)

    def _expand(self, text: str, field_path: str) -> object:
        """Expand a raw field string, preserving the type of a single expression."""
        parts = list(_scan(text, field_path))
        single = len(parts) == 1
        output: list[str] = []
        for part in parts:
            if isinstance(part, str):
                output.append(part)
                continue
            try:
                node = ast.parse(part.source.strip(), mode="eval").body
                # Check all branches before evaluation, including short-circuited ones.
                for child in ast.walk(node):
                    if type(child) not in _ALLOWED:
                        raise ValueError(f"Unsupported expression node: {type(child).__name__}")
                    if isinstance(child, ast.Attribute) and child.attr.startswith("__"):
                        raise ValueError(f"Double-underscore attribute is forbidden: {child.attr}")
                    if isinstance(child, ast.Call) and (
                        not isinstance(child.func, ast.Name) or child.func.id not in self.resolvers
                    ):
                        raise ValueError("Only registered resolver names may be called")
                    if isinstance(child, ast.keyword) and child.arg is None:
                        raise ValueError("Keyword unpacking is not supported")
                    if isinstance(child, ast.Dict) and None in child.keys:
                        raise ValueError("Dictionary unpacking is not supported")
                result = self._eval(node)
                if single:
                    return self._read(result)
                output.append(str(self._value(result)))
            except WtomlEvalError as exc:
                if exc.field_path is not None:
                    raise
                raise WtomlEvalError(
                    exc.reason, field_path=field_path, expression=part.source
                ) from exc
            except (
                ArithmeticError,
                LookupError,
                TypeError,
                ValueError,
                SyntaxError,
                RecursionError,
            ) as exc:
                raise WtomlEvalError(
                    str(exc), field_path=field_path, expression=part.source
                ) from exc
        return "".join(output)

    def _eval(self, node: ast.expr) -> object:
        """Interpret one validated AST expression, possibly returning a lazy field reference."""
        match node:
            case ast.Constant(value=value):
                return cast(object, value)
            case ast.Name(id=name):
                if name in self.context:
                    return self.context[name]
                if name in self.macros:
                    return _Field(_Source.MACRO, (name,), self.macros[name])
                if name in self.data:
                    return _Field(_Source.DOCUMENT, (name,), self.data[name])
                if name in _BUILTIN_CONSTANTS:
                    return _BUILTIN_CONSTANTS[name]
                raise ValueError(f"Undefined variable: {name}")
            case ast.Attribute(value=value, attr=attr):
                return self._select(self._eval(value), attr, attribute=True)
            case ast.Subscript(value=value, slice=index):
                return self._select(self._eval(value), self._value(self._eval(index)))
            case ast.Slice(lower=lower, upper=upper, step=step):
                bounds = [
                    self._value(self._eval(part)) if part is not None else None
                    for part in (lower, upper, step)
                ]
                return slice(*bounds)
            case ast.BinOp(left=left, op=op, right=right):
                binary = cast("Callable[[object, object], object]", _BINARY[type(op)])
                return binary(self._value(self._eval(left)), self._value(self._eval(right)))
            case ast.UnaryOp(op=ast.Not(), operand=operand):
                return not self._truth(self._eval(operand))
            case ast.UnaryOp(op=op, operand=operand):
                unary = cast("Callable[[object], object]", _UNARY[type(op)])
                return unary(self._value(self._eval(operand)))
            case ast.BoolOp(op=op, values=values):
                for part in values[:-1]:
                    result = self._eval(part)
                    if self._truth(result) == isinstance(op, ast.Or):
                        return result
                return self._eval(values[-1])
            case ast.Compare(left=left, ops=ops, comparators=comparators):
                previous = self._value(self._eval(left))
                comparison: object = True
                for cmp_op, comparator in zip(ops, comparators, strict=True):
                    following = self._value(self._eval(comparator))
                    if isinstance(cmp_op, (ast.In, ast.NotIn)):
                        contains = cast("Callable[[object, object], bool]", operator.contains)
                        comparison = contains(following, previous) == isinstance(cmp_op, ast.In)
                    else:
                        compare = cast("Callable[[object, object], object]", _COMPARE[type(cmp_op)])
                        comparison = compare(previous, following)
                    if not comparison:
                        return comparison
                    previous = following
                return comparison
            case ast.IfExp(test=test, body=body, orelse=otherwise):
                return self._eval(body if self._truth(self._eval(test)) else otherwise)
            case ast.List(elts=items):
                return [self._value(self._eval(item)) for item in items]
            case ast.Tuple(elts=items):
                return tuple(self._value(self._eval(item)) for item in items)
            case ast.Set(elts=items):
                return {self._value(self._eval(item)) for item in items}
            case ast.Dict(keys=keys, values=dict_values):
                return {
                    self._value(self._eval(key)): self._value(self._eval(value))
                    for key, value in zip(keys, dict_values, strict=True)
                    if key is not None  # Already checked by the whitelist.
                }
            case ast.Call(func=ast.Name(id=name), args=args, keywords=keywords):
                positional = [self._value(self._eval(arg)) for arg in args]
                named = {
                    kw.arg: self._value(self._eval(kw.value))
                    for kw in keywords
                    if kw.arg is not None
                }
                if len(named) != len(keywords):
                    raise TypeError("Duplicate resolver keyword argument")
                try:
                    return self.resolvers[name](*positional, **named)
                except Exception as exc:
                    # Registered callbacks may raise arbitrary application exceptions.
                    raise ValueError(f"Resolver {name!r} failed: {exc}") from exc
            case _:
                raise ValueError(f"Unsupported expression node: {type(node).__name__}")


def evaluate(
    data: TomlTable,
    macros: TomlTable,
    context: ContextMapping | None,
    resolvers: ResolverMapping,
) -> dict[str, object]:
    """Return the resolved document using caller context, macros, and registered resolvers."""
    evaluator = _Evaluator(data, macros, {} if context is None else context, resolvers)
    return {
        key: evaluator._value(_Field(_Source.DOCUMENT, (key,), value))
        for key, value in data.items()
    }
