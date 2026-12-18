from __future__ import annotations

import unittest
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Union


class CalcError(Exception):
    pass


class CalcSyntaxError(CalcError):
    def __init__(self, message: str, position: int) -> None:
        super().__init__(f"syntax error at position {position}: {message}")
        self.position = position


class UnknownVariableError(CalcError):
    pass


class DivisionByZeroError(CalcError):
    pass


@dataclass(frozen=True)
class Token:
    kind: str  # NUM, NAME, OP, LP, RP, END
    text: str
    pos: int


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


def _is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def _is_name_start(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ch == "_"


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif _is_digit(ch):
            start = i
            while i < len(text) and _is_digit(text[i]):
                i += 1
            tokens.append(Token("NUM", text[start:i], start))
        elif _is_name_start(ch):
            start = i
            while i < len(text) and (_is_name_start(text[i]) or _is_digit(text[i])):
                i += 1
            tokens.append(Token("NAME", text[start:i], start))
        elif ch in "+-*/":
            tokens.append(Token("OP", ch, i))
            i += 1
        elif ch == "(":
            tokens.append(Token("LP", ch, i))
            i += 1
        elif ch == ")":
            tokens.append(Token("RP", ch, i))
            i += 1
        else:
            raise CalcSyntaxError(f"unexpected character {ch!r}", i)
    tokens.append(Token("END", "", len(text)))
    return tokens


class Parser:
    # expr   := term (('+' | '-') term)*
    # term   := unary (('*' | '/') unary)*
    # unary  := '-' unary | primary
    # primary := NUM | NAME | '(' expr ')'

    def __init__(self, text: str) -> None:
        self.tokens = tokenize(text)
        self.index = 0

    def peek(self) -> Token:
        return self.tokens[self.index]

    def advance(self) -> Token:
        tok = self.tokens[self.index]
        if tok.kind != "END":
            self.index += 1
        return tok

    def parse(self) -> Node:
        node = self.expr()
        tok = self.peek()
        if tok.kind != "END":
            raise CalcSyntaxError(f"unexpected {tok.text!r}", tok.pos)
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
        if tok.kind == "NAME":
            return Var(tok.text)
        if tok.kind == "LP":
            node = self.expr()
            close = self.advance()
            if close.kind != "RP":
                raise CalcSyntaxError("expected ')'", close.pos)
            return node
        if tok.kind == "END":
            raise CalcSyntaxError("unexpected end of input", tok.pos)
        raise CalcSyntaxError(f"unexpected {tok.text!r}", tok.pos)


def parse(text: str) -> Node:
    return Parser(text).parse()


def evaluate(node: Node, variables: Mapping[str, int]) -> int:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Var):
        if node.name not in variables:
            raise UnknownVariableError(f"unknown variable {node.name!r}")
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
    if right == 0:
        raise DivisionByZeroError("division by zero")
    quotient = abs(left) // abs(right)
    return quotient if (left < 0) == (right < 0) else -quotient


def calculate(text: str, variables: Mapping[str, int] | None = None) -> int:
    return evaluate(parse(text), variables or {})


def main() -> None:
    variables = {"x": 5, "y": 2}
    for expr in ("2 + 3 * (x - 1)", "(x + y) * -3", "x / y - 7"):
        print(f"{expr} = {calculate(expr, variables)}")


class CalcTests(unittest.TestCase):
    def test_precedence_with_variable(self) -> None:
        self.assertEqual(calculate("2 + 3 * (x - 1)", {"x": 5}), 14)

    def test_left_associative_subtraction(self) -> None:
        self.assertEqual(calculate("10 - 4 - 3"), 3)

    def test_unary_minus(self) -> None:
        self.assertEqual(calculate("-(2 + 3) * 2"), -10)
        self.assertEqual(calculate("4 - -2"), 6)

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

    def test_missing_close_paren_reports_position(self) -> None:
        with self.assertRaisesRegex(CalcSyntaxError, "position 6"):
            calculate("(1 + 2")

    def test_unexpected_character_reports_position(self) -> None:
        with self.assertRaisesRegex(CalcSyntaxError, "position 2"):
            calculate("2 $ 3")

    def test_trailing_token_reports_position(self) -> None:
        with self.assertRaisesRegex(CalcSyntaxError, "position 2: unexpected '2'"):
            calculate("1 2")

    def test_empty_input(self) -> None:
        with self.assertRaisesRegex(CalcSyntaxError, "unexpected end of input"):
            calculate("")


if __name__ == "__main__":
    main()
