from __future__ import annotations

import unittest
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Union


class CalcError(Exception):
    """Base error for the calculator."""


class ParseError(CalcError):
    def __init__(self, message: str, pos: int) -> None:
        super().__init__(f"{message} at position {pos}")
        self.pos = pos


class UnknownVariableError(CalcError):
    pass


class DivisionByZeroError(CalcError):
    pass


@dataclass(frozen=True)
class Num:
    value: int


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Neg:
    operand: Node


@dataclass(frozen=True)
class BinOp:
    op: str
    left: Node
    right: Node


Node = Union[Num, Var, Neg, BinOp]


@dataclass(frozen=True)
class Token:
    kind: str  # NUM, ID, OP (operators and parentheses), EOF
    text: str
    pos: int


DIGITS = "0123456789"
OPERATORS = "+-*/()"


def tokenize(src: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    while i < len(src):
        c = src[i]
        if c.isspace():
            i += 1
        elif c in DIGITS:
            start = i
            while i < len(src) and src[i] in DIGITS:
                i += 1
            tokens.append(Token("NUM", src[start:i], start))
        elif c.isascii() and (c.isalpha() or c == "_"):
            start = i
            while i < len(src) and src[i].isascii() and (src[i].isalnum() or src[i] == "_"):
                i += 1
            tokens.append(Token("ID", src[start:i], start))
        elif c in OPERATORS:
            tokens.append(Token("OP", c, i))
            i += 1
        else:
            raise ParseError(f"unexpected character {c!r}", i)
    tokens.append(Token("EOF", "", len(src)))
    return tokens


class _Parser:
    """Recursive descent parser.

    expr    := term (('+' | '-') term)*
    term    := unary (('*' | '/') unary)*
    unary   := '-' unary | primary
    primary := NUM | ID | '(' expr ')'
    """

    def __init__(self, src: str) -> None:
        self.tokens = tokenize(src)
        self.i = 0

    def peek(self) -> Token:
        return self.tokens[self.i]

    def advance(self) -> Token:
        tok = self.tokens[self.i]
        if tok.kind != "EOF":
            self.i += 1
        return tok

    def parse(self) -> Node:
        node = self.expr()
        tok = self.peek()
        if tok.kind != "EOF":
            raise ParseError(f"unexpected token {tok.text!r}", tok.pos)
        return node

    def expr(self) -> Node:
        node = self.term()
        while self.peek().kind == "OP" and self.peek().text in ("+", "-"):
            op = self.advance().text
            node = BinOp(op, node, self.term())
        return node

    def term(self) -> Node:
        node = self.unary()
        while self.peek().kind == "OP" and self.peek().text in ("*", "/"):
            op = self.advance().text
            node = BinOp(op, node, self.unary())
        return node

    def unary(self) -> Node:
        tok = self.peek()
        if tok.kind == "OP" and tok.text == "-":
            self.advance()
            return Neg(self.unary())
        return self.primary()

    def primary(self) -> Node:
        tok = self.advance()
        if tok.kind == "NUM":
            return Num(int(tok.text))
        if tok.kind == "ID":
            return Var(tok.text)
        if tok.kind == "OP" and tok.text == "(":
            node = self.expr()
            closing = self.peek()
            if not (closing.kind == "OP" and closing.text == ")"):
                raise ParseError("expected ')'", closing.pos)
            self.advance()
            return node
        if tok.kind == "EOF":
            raise ParseError("unexpected end of input", tok.pos)
        raise ParseError(f"unexpected token {tok.text!r}", tok.pos)


def parse(src: str) -> Node:
    return _Parser(src).parse()


def evaluate(node: Node, env: Mapping[str, int]) -> int:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Var):
        if node.name not in env:
            raise UnknownVariableError(f"unknown variable {node.name!r}")
        return env[node.name]
    if isinstance(node, Neg):
        return -evaluate(node.operand, env)
    a = evaluate(node.left, env)
    b = evaluate(node.right, env)
    if node.op == "+":
        return a + b
    if node.op == "-":
        return a - b
    if node.op == "*":
        return a * b
    if b == 0:
        raise DivisionByZeroError("division by zero")
    # Truncate toward zero, unlike Python's floor division.
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def calculate(src: str, env: Mapping[str, int] | None = None) -> int:
    return evaluate(parse(src), env or {})


class CalcTests(unittest.TestCase):
    def test_precedence_with_variable(self) -> None:
        self.assertEqual(calculate("2 + 3 * (x - 1)", {"x": 5}), 14)

    def test_unary_minus(self) -> None:
        self.assertEqual(calculate("-3 * -2"), 6)
        self.assertEqual(calculate("-(2 + 3)"), -5)

    def test_left_associativity(self) -> None:
        self.assertEqual(calculate("10 - 4 - 3"), 3)
        self.assertEqual(calculate("100 / 10 / 5"), 2)

    def test_division_truncates_toward_zero(self) -> None:
        self.assertEqual(calculate("-7 / 2"), -3)
        self.assertEqual(calculate("7 / -2"), -3)
        self.assertEqual(calculate("7 / 2"), 3)

    def test_unknown_variable(self) -> None:
        with self.assertRaisesRegex(UnknownVariableError, "unknown variable 'y'"):
            calculate("x + y", {"x": 1})

    def test_division_by_zero(self) -> None:
        with self.assertRaisesRegex(DivisionByZeroError, "division by zero"):
            calculate("4 / (2 - 2)")

    def test_syntax_error_position(self) -> None:
        with self.assertRaises(ParseError) as ctx:
            calculate("2 + * 3")
        self.assertEqual(ctx.exception.pos, 4)
        self.assertIn("at position 4", str(ctx.exception))

    def test_missing_closing_paren(self) -> None:
        with self.assertRaisesRegex(ParseError, "expected '\\)' at position 6"):
            calculate("(1 + 2")

    def test_trailing_token(self) -> None:
        with self.assertRaisesRegex(ParseError, "unexpected token '2' at position 2"):
            calculate("1 2")

    def test_bad_character(self) -> None:
        with self.assertRaisesRegex(ParseError, "unexpected character '\\$' at position 2"):
            calculate("1 $ 2")


def main() -> None:
    env = {"x": 5, "y": 3}
    for src in ("2 + 3 * (x - 1)", "(x + y) * -2", "x / y - 10"):
        print(f"{src} = {calculate(src, env)}")


if __name__ == "__main__":
    main()
