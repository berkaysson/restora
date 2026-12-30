"""Character and word error rates against hand-checked text."""

import collections
import difflib
import re

from compare import clean


def distance(a, b) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]


def normal(text: str) -> str:
    return re.sub(r"\s+", " ", clean(text)).strip()


def score(pairs: list) -> dict:
    """``pairs`` of (truth, read) page texts."""
    chars = errors = words = wrong = 0
    changes = collections.Counter()
    for truth, read in pairs:
        truth, read = normal(truth), normal(read)
        chars += len(truth)
        errors += distance(truth, read)
        words += len(truth.split())
        wrong += distance(truth.split(), read.split())
        for tag, a, b, c, d in difflib.SequenceMatcher(None, truth, read, False).get_opcodes():
            if tag != "equal":
                changes[f"{truth[a:b]}→{read[c:d]}"] += 1
    return {"cer": round(100 * errors / chars, 2), "wer": round(100 * wrong / words, 1), "top": changes.most_common(9)}
