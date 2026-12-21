"""A line-based calculator.

Reads lines from standard input. Each non-empty line is either an expression
or `name = expression`. Prints the value with four decimals, or an error.
"""

import re
import sys


class SyntaxErr(Exception):
    pass


class DivZero(Exception):
    pass


class UnknownVar(Exception):
    def __init__(self, name):
        super().__init__(name)
        self.name = name


NUM_RE = re.compile(r"[0-9]+\.?[0-9]*|\.[0-9]+")
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def tokenize(text):
    """Return a list of (kind, value) tokens, ending with ('end', None)."""
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        m = NUM_RE.match(text, i)
        if m:
            tokens.append(("num", float(m.group())))
            i = m.end()
            continue
        m = NAME_RE.match(text, i)
        if m:
            tokens.append(("name", m.group()))
            i = m.end()
            continue
        if c in "+-*/()=":
            tokens.append(("op", c))
            i += 1
            continue
        raise SyntaxErr()
    tokens.append(("end", None))
    return tokens


class Parser:
    """Recursive descent parser producing a tree of tuples.

    expr   := term (('+' | '-') term)*
    term   := unary (('*' | '/') unary)*
    unary  := '-' unary | primary
    primary := NUMBER | NAME | '(' expr ')'
    """

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos]

    def advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def is_op(self, tok, ops):
        return tok[0] == "op" and tok[1] in ops

    def expr(self):
        node = self.term()
        while self.is_op(self.peek(), "+-"):
            op = self.advance()[1]
            node = (op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while self.is_op(self.peek(), "*/"):
            op = self.advance()[1]
            node = (op, node, self.unary())
        return node

    def unary(self):
        if self.is_op(self.peek(), "-"):
            self.advance()
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        kind, value = self.advance()
        if kind == "num":
            return ("num", value)
        if kind == "name":
            return ("var", value)
        if kind == "op" and value == "(":
            node = self.expr()
            if not self.is_op(self.advance(), ")"):
                raise SyntaxErr()
            return node
        raise SyntaxErr()

    def parse_expression_only(self):
        node = self.expr()
        if self.peek()[0] != "end":
            raise SyntaxErr()
        return node


def parse_line(text):
    """Return (target_name_or_None, tree)."""
    tokens = tokenize(text)
    target = None
    start = 0
    if (
        len(tokens) >= 3
        and tokens[0][0] == "name"
        and tokens[1] == ("op", "=")
    ):
        target = tokens[0][1]
        start = 2
    parser = Parser(tokens[start:])
    tree = parser.parse_expression_only()
    return target, tree


def evaluate(node, env):
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "var":
        name = node[1]
        if name not in env:
            raise UnknownVar(name)
        return env[name]
    if kind == "neg":
        return -evaluate(node[1], env)
    op, left, right = node
    a = evaluate(left, env)
    b = evaluate(right, env)
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if b == 0:
            raise DivZero()
        return a / b
    raise SyntaxErr()


def format_value(value):
    text = f"{value:.4f}"
    if text == "-0.0000":
        text = "0.0000"
    return text


def process(line, env):
    """Return the output line for one non-empty input line."""
    try:
        target, tree = parse_line(line)
        value = evaluate(tree, env)
    except DivZero:
        return "error: division by zero"
    except UnknownVar as e:
        return f"error: unknown variable {e.name}"
    except (SyntaxErr, RecursionError):
        return "error: syntax"
    if target is not None:
        env[target] = value
    return format_value(value)


def main():
    env = {}
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        print(process(line, env))


if __name__ == "__main__":
    main()
