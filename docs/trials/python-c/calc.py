"""Arithmetic expression evaluator: tokenizer, recursive descent parser, tree evaluator."""

from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Mapping, Union


class CalcError(Exception):
    """Base class for all calculator errors."""


class SyntaxCalcError(CalcError):
    """Malformed expression; message includes the 0-based position."""

    def __init__(self, message: str, position: int) -> None:
        super().__init__(f"syntax error at position {position}: {message}")
        self.position = position


class UnknownVariableError(CalcError):
    def __init__(self, name: str) -> None:
        super().__init__(f"unknown variable {name!r}")
        self.name = name


class DivisionByZeroError(CalcError):
    def __init__(self) -> None:
        super().__init__("division by zero")


@dataclass(frozen=True)
class Token:
    kind: str  # NUM, IDENT, OP, LPAREN, RPAREN, END
    text: str
    position: int


@dataclass(frozen=True)
class Num:
    value: int


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Neg:
    operand: "Node"


@dataclass(frozen=True)
class BinOp:
    op: str
    left: "Node"
    right: "Node"


Node = Union[Num, Var, Neg, BinOp]

_SINGLE: dict[str, str] = {"+": "OP", "-": "OP", "*": "OP", "/": "OP", "(": "LPAREN", ")": "RPAREN"}


def tokenize(source: str) -> list[Token]:
    """Split source into tokens, ending with an END token."""
    tokens: list[Token] = []
    i = 0
    while i < len(source):
        ch = source[i]
        if ch.isspace():
            i += 1
        elif ch.isdigit():
            start = i
            while i < len(source) and source[i].isdigit():
                i += 1
            tokens.append(Token("NUM", source[start:i], start))
        elif ch.isalpha() or ch == "_":
            start = i
            while i < len(source) and (source[i].isalnum() or source[i] == "_"):
                i += 1
            tokens.append(Token("IDENT", source[start:i], start))
        elif ch in _SINGLE:
            tokens.append(Token(_SINGLE[ch], ch, i))
            i += 1
        else:
            raise SyntaxCalcError(f"unexpected character {ch!r}", i)
    tokens.append(Token("END", "", len(source)))
    return tokens


class Parser:
    """Recursive descent parser. Grammar:
    expr   := term (('+' | '-') term)*
    term   := unary (('*' | '/') unary)*
    unary  := '-' unary | primary
    primary := NUM | IDENT | '(' expr ')'
    """

    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._index = 0

    def _peek(self) -> Token:
        return self._tokens[self._index]

    def _advance(self) -> Token:
        token = self._tokens[self._index]
        self._index += 1
        return token

    def parse(self) -> Node:
        node = self._expr()
        token = self._peek()
        if token.kind != "END":
            raise SyntaxCalcError(f"unexpected {token.text!r}", token.position)
        return node

    def _expr(self) -> Node:
        node = self._term()
        while self._peek().kind == "OP" and self._peek().text in "+-":
            op = self._advance().text
            node = BinOp(op, node, self._term())
        return node

    def _term(self) -> Node:
        node = self._unary()
        while self._peek().kind == "OP" and self._peek().text in "*/":
            op = self._advance().text
            node = BinOp(op, node, self._unary())
        return node

    def _unary(self) -> Node:
        token = self._peek()
        if token.kind == "OP" and token.text == "-":
            self._advance()
            return Neg(self._unary())
        return self._primary()

    def _primary(self) -> Node:
        token = self._advance()
        if token.kind == "NUM":
            return Num(int(token.text))
        if token.kind == "IDENT":
            return Var(token.text)
        if token.kind == "LPAREN":
            node = self._expr()
            closing = self._advance()
            if closing.kind != "RPAREN":
                raise SyntaxCalcError("expected ')'", closing.position)
            return node
        if token.kind == "END":
            raise SyntaxCalcError("unexpected end of expression", token.position)
        raise SyntaxCalcError(f"unexpected {token.text!r}", token.position)


def parse(source: str) -> Node:
    """Parse an expression string into a tree."""
    return Parser(tokenize(source)).parse()


def _divide(a: int, b: int) -> int:
    """Integer division truncating toward zero."""
    if b == 0:
        raise DivisionByZeroError()
    quotient = abs(a) // abs(b)
    return quotient if (a < 0) == (b < 0) else -quotient


def evaluate(node: Node, variables: Mapping[str, int]) -> int:
    """Evaluate a tree against variable values."""
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Var):
        if node.name not in variables:
            raise UnknownVariableError(node.name)
        return variables[node.name]
    if isinstance(node, Neg):
        return -evaluate(node.operand, variables)
    left = evaluate(node.left, variables)
    right = evaluate(node.right, variables)
    if node.op == "+":
        return left + right
    if node.op == "-":
        return left - right
    if node.op == "*":
        return left * right
    return _divide(left, right)


def calculate(source: str, variables: Mapping[str, int] | None = None) -> int:
    """Parse and evaluate an expression string."""
    return evaluate(parse(source), variables or {})


def main() -> None:
    variables = {"x": 5, "y": -7}
    for expression in ["2 + 3 * (x - 1)", "-y / 2 + x * x", "(1 + 2) * -3 - 10 / 4"]:
        print(f"{expression} = {calculate(expression, variables)}")


class CalcTests(unittest.TestCase):
    def test_spec_example(self) -> None:
        self.assertEqual(calculate("2 + 3 * (x - 1)", {"x": 5}), 14)

    def test_precedence_and_left_associativity(self) -> None:
        self.assertEqual(calculate("10 - 4 - 3"), 3)
        self.assertEqual(calculate("20 / 4 / 2"), 2)
        self.assertEqual(calculate("2 + 3 * 4"), 14)

    def test_unary_minus(self) -> None:
        self.assertEqual(calculate("-3 * -2"), 6)
        self.assertEqual(calculate("-(2 + 3)"), -5)

    def test_division_truncates_toward_zero(self) -> None:
        self.assertEqual(calculate("7 / 2"), 3)
        self.assertEqual(calculate("-7 / 2"), -3)
        self.assertEqual(calculate("7 / -2"), -3)
        self.assertEqual(calculate("-7 / -2"), 3)

    def test_tree_shape(self) -> None:
        self.assertEqual(
            parse("1 + 2 * x"),
            BinOp("+", Num(1), BinOp("*", Num(2), Var("x"))),
        )

    def test_syntax_error_reports_position(self) -> None:
        with self.assertRaisesRegex(SyntaxCalcError, "position 4"):
            calculate("2 + * 3")
        with self.assertRaisesRegex(SyntaxCalcError, "expected '\\)'"):
            calculate("(1 + 2")
        with self.assertRaisesRegex(SyntaxCalcError, "unexpected character '#'"):
            calculate("1 # 2")
        with self.assertRaisesRegex(SyntaxCalcError, "end of expression"):
            calculate("1 +")

    def test_syntax_error_position_attribute(self) -> None:
        with self.assertRaises(SyntaxCalcError) as ctx:
            calculate("1 2")
        self.assertEqual(ctx.exception.position, 2)

    def test_unknown_variable(self) -> None:
        with self.assertRaisesRegex(UnknownVariableError, "unknown variable 'z'"):
            calculate("z + 1", {"x": 1})

    def test_division_by_zero(self) -> None:
        with self.assertRaisesRegex(DivisionByZeroError, "division by zero"):
            calculate("4 / (2 - 2)")


if __name__ == "__main__":
    main()
    unittest.main(argv=["calc.py"], exit=False)
