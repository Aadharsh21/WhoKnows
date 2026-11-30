"""Finding the passage in one person's own files that answers a question.

There is no shared index. Each agent searches only its own person's files, and
only the ones its person lets it share, then returns a short passage copied
exactly from the file so the gate can check it against the original.

Ranking is hybrid. BM25 over the paragraphs of those files weighs a rare word
("idempotency") above a common one ("payment"), and a small list of words
people use for the same thing ("double charge" for "duplicate") lets a question
find a note that says it differently. If an embedder is set (any function that
turns a list of texts into vectors), meaning counts too, for questions that
share no words with the note at all. Whichever way a passage is found, it's
still quoted word for word from the file.
"""

from __future__ import annotations

import math
import re

STOP = set("""
a an the and or but if of to in on at by for from with without about into over under is are was were be been being
do does did doing have has had having i you he she it we they me him her them my your his its our their this that these
those what which who whom whose why how when where can could would should will shall may might must not no yes get gets
got make makes made any some all just only also very there here than then so too up down out off again once more most
other such own same both each few anyone anybody know knows need needs work works working tell said say
""".split())


def stem(word: str) -> str:
    word = _suffix(word)
    if len(word) > 4 and word.endswith("e"):
        return word[:-1]  # so "charge" and "charged" (charg) are the same word
    return word


def _suffix(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    return word


def terms(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {stem(w) for w in words if (len(w) >= 3 or w.isdigit()) and w not in STOP}


def best_passage(text: str, want: set[str], max_lines: int = 3) -> tuple[str | None, int]:
    """The paragraph sharing the most terms with the question, trimmed around its best line."""
    if not want:
        return None, 0
    lines = text.split("\n")
    paragraphs, current = [], []
    for i, line in enumerate(lines):
        if line.strip():
            current.append(i)
        elif current:
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)
    best_score, best = 0, None
    for para in paragraphs:
        found = set()
        for i in para:
            found |= terms(lines[i]) & want
        if len(found) > best_score:
            best_score, best = len(found), para
    if not best:
        return None, 0
    while len(best) > 1 and lines[best[0]].lstrip().startswith("#"):
        best = best[1:]  # a heading isn't an answer
    if len(best) > max_lines:
        scores = [len(terms(lines[i]) & want) for i in best]
        k = scores.index(max(scores))
        start = max(0, min(k - 1, len(best) - max_lines))
        best = best[start:start + max_lines]
    return "\n".join(lines[i] for i in best), best_score


# Words people use for the same thing in a software team. Each group is one idea; a question that uses any
# word in it also looks for the others, at half weight, so the note's own wording still ranks first.
SAME = [
    "duplicate double twice second repeat",
    "charge payment billing pay",
    "conflict 409 collision",
    "reject refuse decline deny",
    "login signin auth authentication session",
    "error fail failure crash exception broken",
    "slow latency timeout lag",
    "deploy release ship rollout",
    "config setting option env",
    "test spec check",
    "doc docs readme note",
    "bug issue defect",
    "key token secret credential",
    "retry backoff",
    "order checkout cart",
    "user customer account",
    "remove delete drop",
    "database db postgres sql",
]
RELATED: dict[str, set[str]] = {}
for _group in SAME:
    _words = {stem(w) for w in _group.split()}
    for _w in _words:
        RELATED.setdefault(_w, set()).update(_words - {_w})

K1, B = 1.2, 0.75   # the usual BM25 settings
RELATED_WEIGHT = 0.5
SEMANTIC_MIN = 0.75  # how alike a passage's meaning must be to answer with no words in common
SEMANTIC_WEIGHT = 2.0

embedder = None  # set to a function list[str] -> list[list[float]] to rank by meaning as well


def expand(want: set[str]) -> dict[str, float]:
    """The question's own terms at full weight, and the words that mean the same at half."""
    weights = {w: 1.0 for w in want}
    for w in want:
        for other in RELATED.get(w, ()):
            weights.setdefault(other, RELATED_WEIGHT)
    return weights


def _paragraphs(text: str) -> list[list[int]]:
    lines = text.split("\n")
    paragraphs, current = [], []
    for i, line in enumerate(lines):
        if line.strip():
            current.append(i)
        elif current:
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)
    return paragraphs


def _trim(lines: list[str], para: list[int], weights: dict[str, float], max_lines: int) -> str:
    while len(para) > 1 and lines[para[0]].lstrip().startswith("#"):
        para = para[1:]  # a heading isn't an answer
    if len(para) > max_lines:
        scores = [sum(weights.get(t, 0) for t in terms(lines[i])) for i in para]
        k = scores.index(max(scores))
        start = max(0, min(k - 1, len(para) - max_lines))
        para = para[start:start + max_lines]
    return "\n".join(lines[i] for i in para)


def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    size = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / size if size else 0.0


def answers(question: str, files: dict[str, str], need: int, max_lines: int = 3) -> list[dict]:
    """The best passage from each file that answers the question, best first: {path, text, score}.

    A passage counts as an answer when it shares at least `need` of the question's terms (a word that means
    the same counts as half), or, with an embedder, when its meaning is close enough on its own."""
    weights = expand(terms(question))
    if not weights or not files:
        return []
    docs = []  # (path, lines, paragraph, its terms)
    for path, text in files.items():
        lines = text.split("\n")
        for para in _paragraphs(text):
            if all(lines[i].lstrip().startswith("#") for i in para):
                continue  # a heading on its own isn't an answer, and BM25 would favor it for being short
            words = [t for i in para for t in re.findall(r"[a-z0-9]+", lines[i].lower())]
            docs.append((path, lines, para, [stem(w) for w in words if (len(w) >= 3 or w.isdigit()) and w not in STOP]))
    n = len(docs)
    avg = sum(len(d[3]) for d in docs) / n or 1.0
    df: dict[str, int] = {}
    for d in docs:
        for t in set(d[3]):
            df[t] = df.get(t, 0) + 1
    meaning = [0.0] * n
    if embedder is not None:
        try:
            vectors = embedder([question] + ["\n".join(d[1][i] for i in d[2]) for d in docs])
            meaning = [_cosine(vectors[0], v) for v in vectors[1:]]
        except Exception:
            meaning = [0.0] * n  # no embedder today: words still work
    best: dict[str, tuple] = {}
    for k, (path, lines, para, words) in enumerate(docs):
        counts: dict[str, int] = {}
        for t in words:
            counts[t] = counts.get(t, 0) + 1
        overlap = sum(w for t, w in weights.items() if t in counts)
        bm25 = 0.0
        for t, w in weights.items():
            f = counts.get(t)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                bm25 += w * idf * f * (K1 + 1) / (f + K1 * (1 - B + B * len(words) / avg))
        if overlap < need and meaning[k] < SEMANTIC_MIN:
            continue
        score = round(bm25 + SEMANTIC_WEIGHT * max(meaning[k], 0.0), 4)
        if path not in best or score > best[path][0]:
            best[path] = (score, lines, para)
    found = [{"path": path, "text": _trim(lines, para, weights, max_lines), "score": score}
             for path, (score, lines, para) in best.items()]
    return sorted(found, key=lambda a: -a["score"])
