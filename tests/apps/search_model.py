"""A second full-text search, written apart from search.lych, with random texts and questions."""
import math
import random
import re

WORDS = "sun moon star stars bus buses box boxes story stories glass glasses is this class sea seas tree trees fly flies église ação x1 42".split()


def stem(w):
    b = w.encode()
    if len(b) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(b) > 4 and w.endswith(("sses", "shes", "ches", "xes")):
        return w[:-2]
    if len(b) > 3 and w.endswith("s") and w[-2] not in "su":
        return w[:-1]
    return w


def words(text):
    return [stem(w) for w in re.findall(r"[^\W_]+", text.lower())]


def match(q, doc):
    """How often q is in the list of words, or None when it is not there."""
    kind, x = q
    if kind == "word":
        return doc.count(x) or None
    if kind == "row":
        return sum(doc[i:i + len(x)] == x for i in range(len(doc))) or None


class Search:
    def __init__(self, texts):
        self.docs = [(n, words(t)) for n, t in texts]
        self.average = sum(len(d) for _, d in self.docs) / len(self.docs)

    def weigh(self, q):
        kind, x = q
        if kind in ("word", "row"):
            tf = {i: n for i, (_, d) in enumerate(self.docs) if (n := match(q, d))}
            idf = math.log(1 + (len(self.docs) - len(tf) + 0.5) / (len(tf) + 0.5))
            return {i: idf * n * 2.2 / (n + 1.2 * (0.25 + 0.75 * len(self.docs[i][1]) / self.average)) for i, n in tf.items()}
        if kind == "begin":
            return self.add([self.weigh(("word", w)) for w in sorted({w for _, d in self.docs for w in d if w.startswith(x)})])
        if kind == "any":
            return self.add([self.weigh(y) for y in x])
        yes = [self.weigh(y) for y in x if y[0] != "not"]
        no = [self.weigh(y[1]) for y in x if y[0] == "not"]
        return {i: v for i, v in self.add(yes).items() if all(i in m for m in yes) and not any(i in m for m in no)}

    def add(self, maps):
        return {i: sum(m.get(i, 0) for m in maps) for i in set().union(*maps)} if maps else {}

    def answer(self, q):
        """Names with their scores. Which of two equal ones comes first is left open."""
        found = self.weigh(q)
        return sorted(((self.docs[i][0], v) for i, v in found.items()), key=lambda p: -p[1])


def question(r, d):
    """A question as a tree, and as text."""
    k = r.randrange(8)
    if d == 0 or k < 4:
        w = r.choice(WORDS)
        if k == 0:
            ws = [r.choice(WORDS) for _ in range(r.randrange(2, 4))]
            return ("row", [stem(x) for x in ws]), '"%s"' % " ".join(ws)
        if k == 1:
            return ("begin", w[:2]), w[:2] + "*"
        return ("word", stem(w)), r.choice([w, w.upper()])
    xs = [question(r, d - 1) for _ in range(r.randrange(2, 4))]
    if k < 6:
        return ("any", [x[0] for x in xs]), "(%s)" % " OR ".join(x[1] for x in xs)
    trees, texts = [xs[0][0]], [xs[0][1]]
    for x in xs[1:]:
        no = r.random() < 0.3
        trees.append(("not", x[0]) if no else x[0])
        texts.append("-" * no + x[1])
    return ("all", trees), "(%s)" % " ".join(texts)


def case(seed):
    """The input of `search batch`, and what each question must give."""
    r = random.Random(seed)
    texts = [("t%d" % i, "".join(r.choice(WORDS) + r.choice([" ", " ", ", ", ". ", "-"]) for _ in range(r.randrange(25)))) for i in range(r.randrange(1, 40))]
    if not any(words(t) for _, t in texts):
        texts.append(("last", "sun"))
    s, qs = Search(texts), [question(r, 2) for _ in range(20)]
    lines = ["%s\t%s" % t for t in texts] + [""] + [q for _, q in qs]
    return "\n".join(lines) + "\n", [(text, s.answer(tree)) for tree, text in qs]


def same(line, want):
    """Whether the line names five of the best, each with its score."""
    got = line.split()
    names, scores = got[::2], [float(x) for x in got[1::2]]
    known = dict(want)
    close = lambda a, b: abs(a - b) < 2e-6
    return (len(names) == min(5, len(want)) == len(set(names)) and all(n in known and close(known[n], v) for n, v in zip(names, scores))
            and all(close(v, w) for v, (_, w) in zip(scores, want)))
