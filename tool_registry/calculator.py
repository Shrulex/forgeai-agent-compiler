"""Arithmetic-only calculator that evaluates a restricted Python AST."""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Callable


_BINARY_OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_MAX_EXPRESSION_LENGTH = 256
_MAX_NODES = 40
_MAX_ABS_RESULT = 1e15
_MAX_EXPONENT = 12


def safe_calculate(expression: str) -> int | float:
    """Evaluate numeric arithmetic; names, calls, attributes and builtins are rejected."""

    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("A non-empty arithmetic expression is required")
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise ValueError("Expression is too long")

    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Invalid arithmetic expression") from exc

    if sum(1 for _ in ast.walk(tree)) > _MAX_NODES:
        raise ValueError("Expression is too complex")

    result = _evaluate(tree.body)
    if not math.isfinite(float(result)) or abs(result) > _MAX_ABS_RESULT:
        raise ValueError("Calculation result is outside the supported numeric range")
    if isinstance(result, float) and result.is_integer():
        return int(result)
    return result


def _evaluate(node: ast.AST) -> int | float:
    if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
        return node.value

    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
        return _UNARY_OPERATORS[type(node.op)](_evaluate(node.operand))

    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
        left = _evaluate(node.left)
        right = _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(float(right)) > _MAX_EXPONENT:
            raise ValueError("Exponent magnitude exceeds the configured limit")
        try:
            return _BINARY_OPERATORS[type(node.op)](left, right)
        except ZeroDivisionError as exc:
            raise ValueError("Division by zero is not allowed") from exc
        except OverflowError as exc:
            raise ValueError("Calculation result overflowed") from exc

    raise ValueError(f"Unsupported expression element: {type(node).__name__}")
