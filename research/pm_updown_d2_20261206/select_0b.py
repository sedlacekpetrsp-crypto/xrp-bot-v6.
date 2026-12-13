"""DODATEK 2 krok 0b — deterministický výběr 40 trhů (KROK_0B_PROTOKOL.md §2).

Použití: python -I select_0b.py population_d.tsv sample_0b.tsv
"""
import random
import sys
from collections import defaultdict

SEED = 20261206
PER_SEG = 5


def select(rows):
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    rng = random.Random(SEED)
    out = []
    for seg in sorted(by):
        items = sorted(by[seg], key=lambda r: r[1])
        pick = items if len(items) <= PER_SEG else rng.sample(items, PER_SEG)
        out.extend(sorted(pick, key=lambda r: r[1]))
    return out


def main(src, dst):
    lines = open(src).read().strip().splitlines()
    rows = [ln.split("\t") for ln in lines[1:]]
    out = select(rows)
    with open(dst, "w") as fh:
        fh.write(lines[0] + "\n" + "".join("\t".join(r) + "\n" for r in out))
    print(len(rows), "->", len(out))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
