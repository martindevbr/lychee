"""Colours Lychee source at build time, with the classes that static/lychee.js gives in the
editor, so that a page is readable without JavaScript and nothing changes after it loads."""

import html
import re

KEYWORDS = set("fn struct enum match extern import const global test if else while for in return break continue fail catch or var as assert".split())
TYPES = set("int float byte bool str chan map i32 ptr".split())
CONSTS = {"true", "false", "none"}

TOKEN = re.compile(r"""(?P<com>//[^\n]*)|(?P<quote>")|(?P<char>'(?:\\.|[^'\\\n])')
|(?P<num>0[xX][0-9a-fA-F_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)|(?P<word>[A-Za-z_]\w*)|(?P<op>!=|:=|=>)|(?P<prop>[?!])|(?P<rest>.)""", re.X | re.S)
IN_STRING = re.compile(r'(?P<esc>\\.)|(?P<open>\$\{)|(?P<end>")|(?P<text>(?:[^\\"$]|\$(?!\{))+)', re.S)


def span(cls, text):
    return f'<span class="t-{cls}">{html.escape(text, quote=False)}</span>'


def highlight(src):
    out, i, prev = [], 0, ""
    depth = []  # of the braces inside each open ${...}

    def string(i):
        text = ""
        while i < len(src):
            m = IN_STRING.match(src, i)
            if not m:
                break
            i = m.end()
            if m["text"]:
                text += m[0]
                continue
            if m["end"]:
                out.append(span("str", text + '"'))
                return i
            if text:
                out.append(span("str", text))
                text = ""
            if m["esc"]:
                out.append(span("esc", m[0]))
            else:
                out.append(span("punc", "${"))
                depth.append(0)
                return i
        if text:
            out.append(span("str", text))
        return i

    while i < len(src):
        m = TOKEN.match(src, i)
        kind, text = m.lastgroup, m[0]
        i = m.end()
        if kind == "com":
            out.append(span("com", text))
        elif kind == "quote":
            out.append(span("str", '"'))
            i = string(i)
        elif kind == "char":
            out.append(span("str", text))
        elif kind == "num":
            out.append(span("num", text))
        elif kind == "word":
            after = src[i:i + 1]
            if text in KEYWORDS:
                cls = "kw"
            elif text in CONSTS:
                cls = "const"
            elif text in TYPES and after != "(":
                cls = "type"
            elif prev in ("fn", "struct", "enum"):
                cls = "def"
            elif text[0].isupper():
                cls = "type"
            else:
                cls = "call" if after == "(" else None
            out.append(span(cls, text) if cls else text)
            prev = text
        elif kind in ("op", "prop"):
            out.append(span(kind, text))
        else:
            if depth and text == "}" and depth[-1] == 0:
                depth.pop()
                out.append(span("punc", "}"))
                i = string(i)
                continue
            if depth and text in "{}":
                depth[-1] += 1 if text == "{" else -1
            if text not in " \t\n([":
                prev = ""
            out.append(html.escape(text, quote=False))
    return "".join(out)


def looks_like_lychee(text):
    """Whether a code block without a language is Lychee, and not a command or its output."""
    return bool(re.search(r'(^|\n)\s*(fn |struct |enum |import "|test "|\w+ := )', text) or re.search(r"\bfn\s*\(", text))
