"""Does a report interpret, or list? Measures it against the hand-written example.

    .venv/bin/python scripts/check_style.py reports/trevor-story-2026

Counts are for the text a reader sees, without headings, charts or Data & Methods.
Meeting the targets doesn't make a report good. Missing them usually means it lists stats.
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_numbers import numbers, paragraphs  # noqa: E402

WORDS, NUMBERS = (900, 1200), (70, 100)


def measure(text):
    found = numbers(text)
    lines = [t for _, t in paragraphs(text)]
    sentences = [s for t in lines if not t.startswith("- ") for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", t)]
    # Seasons, spans and cutoffs such as 95+ aren't counted as numbers
    plain = [s for s in sentences if not numbers(s)]
    return {"words": sum(len(t.split()) for t in lines), "numbers": len(found),
            "sentences": len(sentences), "plain": len(plain),
            "busiest": Counter(n["text"] for n in found).most_common(3)}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    m = measure((Path(sys.argv[1]) / "report.md").read_text())
    share = m["plain"] / max(m["sentences"], 1)
    rows = [("Words", m["words"], WORDS[0] <= m["words"] <= WORDS[1], f"{WORDS[0]}-{WORDS[1]}"),
            ("Numbers", m["numbers"], NUMBERS[0] <= m["numbers"] <= NUMBERS[1], f"{NUMBERS[0]}-{NUMBERS[1]}")]
    for name, value, ok, target in rows:
        print(f"{'ok  ' if ok else 'MISS'}  {name}: {value} (target {target})")
    print(f"\nSentences with no number: {share:.0%} (the example: 38%). No target: chasing it adds filler.")
    print("Most numbers in one paragraph:")
    for text, n in m["busiest"]:
        print(f"  {n}  {text[:90]}")
    sys.exit(0 if all(r[2] for r in rows) else 1)


if __name__ == "__main__":
    main()
