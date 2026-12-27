#!/usr/bin/env python3
"""Compare the quality-check answers of every run with the baseline run.

Reads <folder>/<run>/quality.json for every run folder (written by quality.py).
With Python 3 on your machine:
  python3 scripts/compare.py results R0-h100-bf16 > results/compare.txt
Without Python locally, copy the files into the test pod and run it there:
  cd results && tar cf - */quality.json | kubectl exec -i -n <namespace> vllm-bench -- sh -c 'rm -rf /tmp/q && mkdir -p /tmp/q && tar xf - -C /tmp/q'
  kubectl exec -i -n <namespace> vllm-bench -- python3 - /tmp/q R0-h100-bf16 < ../scripts/compare.py > compare.txt
Arguments: the folder that holds the run folders (default results), and the baseline run (default R0-h100-bf16).
Uses only the Python standard library.

Table cells:  =      the answer text is identical to the baseline
              87%w12 the answer differs: 87% of the words match, first different word is word 12
"""
import difflib
import glob
import json
import os
import sys

folder = sys.argv[1] if len(sys.argv) > 1 else "results"
base_name = sys.argv[2] if len(sys.argv) > 2 else "R0-h100-bf16"

runs = {}
for path in sorted(glob.glob(os.path.join(folder, "*", "quality.json"))):
    name = os.path.basename(os.path.dirname(path))
    try:
        with open(path) as f:
            runs[name] = {r["id"]: r for r in json.load(f)["results"]}
    except (ValueError, KeyError) as err:
        print(f"skipped {name}: cannot read quality.json ({err})")
if base_name not in runs:
    sys.exit(f"baseline {base_name} not found in {folder}; found: {', '.join(runs) or 'nothing'}")

base = runs[base_name]
open_ids = [i for i in base if i.startswith("O")]
scored_ids = [i for i in base if i.startswith("S")]


def compare(a, b):
    """Return '=' or 'NN%wK' for two answers."""
    if a == b:
        return "="
    wa, wb = a.split(), b.split()
    first = next((k for k, (x, y) in enumerate(zip(wa, wb)) if x != y), min(len(wa), len(wb)))
    ratio = difflib.SequenceMatcher(None, wa, wb, autojunk=False).ratio()
    return f"{round(ratio * 100)}%w{first + 1}"


print(f"Answers compared with {base_name}   (= identical text, 87%w12 = 87% of words match, first change at word 12)")
print(f"{'run':<16}" + "".join(f"{i:>8}" for i in open_ids) + "   open same   scored same")
details = []
for name, res in runs.items():
    if name == base_name:
        continue
    cells, same = [], 0
    for i in open_ids:
        a, b = base[i]["answer"], res.get(i, {}).get("answer", "")
        cell = compare(a, b)
        same += cell == "="
        cells.append(cell)
        if cell != "=":
            wa, wb = a.split(), b.split()
            k = int(cell.split("w")[1]) - 1
            before = " ".join(wa[max(0, k - 5):k])
            details.append(f"{name} {i} word {k + 1}: ...{before} [{' '.join(wa[k:k + 6])}] -> [{' '.join(wb[k:k + 6])}]")
    scored_same = sum(base[i]["answer"] == res.get(i, {}).get("answer") for i in scored_ids)
    for i in scored_ids:
        if base[i]["answer"] != res.get(i, {}).get("answer"):
            details.append(f"{name} {i} scored: [{base[i]['answer'][:40]}] -> [{res.get(i, {}).get('answer', '')[:40]}]")
    print(f"{name:<16}" + "".join(f"{c:>8}" for c in cells) + f"   {same:>2}/{len(open_ids)}       {scored_same:>2}/{len(scored_ids)}")

print()
print(f"Where each changed answer first differs (baseline words -> run words):")
for line in details:
    print(" " + line.replace("\n", " ")[:150])
