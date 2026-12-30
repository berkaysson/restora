"""Show where engines read a page differently, for checking against the image.

    python compare.py BASE.json OTHER.json [...]

All engines get the same reading order (the layout of the first file that is
not Surya's), so only the recognised text is compared.
"""

import difflib
import json
import re
import sys
from pathlib import Path


def clean(text: str) -> str:
    text = re.sub(r"</?[a-z]+[^>]*>", "", text)
    for old, new in (("“", '"'), ("”", '"'), ("„", '"'), ("’", "'"), ("‘", "'"), ("…", "..."), ("–", "-"), ("—", "-")):
        text = text.replace(old, new)
    return re.sub(r"[.\s·]{4,}", " ", text)


def in_order(lines: list) -> str:
    """Single-column text: top to bottom, fragments of one line left to right."""
    rows = []
    for line in sorted(lines, key=lambda l: l["bbox"][1] + l["bbox"][3]):
        y = (line["bbox"][1] + line["bbox"][3]) / 2
        if rows and y - rows[-1][0] < 0.5 * (line["bbox"][3] - line["bbox"][1]):
            rows[-1][1].append(line)
        else:
            rows.append((y, [line]))
    return "\n".join(" ".join(l["text"] for l in sorted(r, key=lambda l: l["bbox"][0])) for _, r in rows)


def words(page: dict, layout: list) -> list:
    blocks = {}
    for line in page["text_lines"]:
        x0, y0, x1, y1 = line["bbox"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        inside = [b["position"] for b in layout if b["bbox"][0] <= cx <= b["bbox"][2] and b["bbox"][1] <= cy <= b["bbox"][3]]
        blocks.setdefault(min(inside, default=999), []).append(line)
    return [w for _, lines in sorted(blocks.items()) for w in clean(in_order(lines)).split()]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    runs = [json.loads(Path(p).read_text("utf-8")) for p in sys.argv[1:]]
    order = next(r for r in runs if "surya" not in r["engine"])
    for name in runs[0]["pages"]:
        texts = [words(r["pages"][name], order["pages"][name]["layout_blocks"]) for r in runs]
        print(f"\n## {name}: " + ", ".join(f"{r['engine']} {len(t)} words" for r, t in zip(runs, texts)))
        for run, other in zip(runs[1:], texts[1:]):
            print(f"-- {run['engine']}")
            for tag, a, b, c, d in difflib.SequenceMatcher(None, texts[0], other, False).get_opcodes():
                if tag != "equal":
                    print("   ", " ".join(texts[0][a:b]) or "∅", " → ", " ".join(other[c:d]) or "∅")


if __name__ == "__main__":
    main()
