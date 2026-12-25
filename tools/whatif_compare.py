"""Compare two or more whatif_eval CSVs idea by idea. Dev-only.

    python tools/whatif_compare.py tools/whatif_eval_baseline.csv tools/whatif_eval_step2.csv
"""
import csv
import sys


def load(path):
    with open(path, encoding="utf-8") as f:
        return {r["idea"]: r for r in csv.DictReader(f)}


def main(paths):
    runs = [load(p) for p in paths]
    cols = ["pages read", "on topic", "with source"]
    for idea in runs[0]:
        cells = []
        for col in cols:
            vals = []
            for run in runs:
                v = run.get(idea, {}).get(col, "")
                vals.append(str(len(v.split(" | ")) if v else 0) if col == "pages read" else (v or "-"))
            cells.append(f"{col}: {' -> '.join(vals)}")
        print(f"{idea[:44]:44} | " + " | ".join(cells))
    # the same idea on two PCs: do the pages read match?
    if len(runs) >= 2:
        same = sum(runs[-2][i]["pages read"] == runs[-1][i]["pages read"] for i in runs[-1] if i in runs[-2])
        print(f"pages read identical in the last two runs: {same} of {len(runs[-1])}")


if __name__ == "__main__":
    main(sys.argv[1:])
