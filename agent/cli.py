"""Review immutable local Git objects without checking out or importing PR code."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import urllib.request

from .engine import review
from tools.standalone import export


def git(*args):
    return subprocess.check_output(["git", *args])


def snapshot(revision, destination):
    total = 0
    for record in git("ls-tree", "-rlz", revision).split(b"\0"):
        if not record:
            continue
        header, raw_path = record.split(b"\t", 1)
        mode, kind, object_id, size = header.split()
        path = PurePosixPath(raw_path.decode())
        if mode not in (b"100644", b"100755") or path.suffix not in {".py", ".json", ".txt", ".csv"}:
            continue
        if "\\" in str(path) or ":" in str(path) or path.is_absolute() or ".." in path.parts or any(p.startswith(".") for p in path.parts):
            continue
        total += int(size)
        if total > 8_000_000 or int(size) > 1_000_000:
            raise ValueError("Snapshot exceeds the demo size budget")
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git("cat-file", "blob", object_id.decode()))


def model_order(candidates, stages):
    # Only the candidate IDs and edit labels are shared; credentials stay on the host.
    payload = {"model": os.environ["PROOFLINE_MODEL"], "max_tokens": 100, "temperature": 0,
               "messages": [{"role": "system", "content": "Order the candidate IDs for a Python logic regression. Return only a JSON array of integer IDs."},
                            {"role": "user", "content": json.dumps({"failures":stages[-1]["failed"],"choices":[label for _,label in candidates]})}]}
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Authorization": "Bearer "+os.environ["OPENAI_API_KEY"], "Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            answer = json.load(response)["choices"][0]["message"]["content"]
        ids = json.loads(answer)
        if isinstance(ids,list) and all(type(i) is int and 0<=i<len(candidates) for i in ids):
            return [candidates[i] for i in dict.fromkeys(ids+list(range(len(candidates))))]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        pass
    return candidates


def markdown(r):
    body = ["## Proofline review", "", r["reason"], "", "Commit: \x60"+r["head"]+"\x60", "",
            "| Stage | Generated checks | Existing tests | Result |", "|---|---:|---:|---|"]
    for row in r["stages"]+r["attempts"]:
        result = row.get("error") or ", ".join(row.get("failed",[])) or "pass"
        body.append(f"| {row.get('stage') or row['change']} | {row.get('checks',0)} | {row.get('suite_tests',0)} | {result} |")
    if gate := r.get("behavior_check"):
        body.extend(["", f"Additional behavior checks: {gate['repeatable']} repeatable base inputs; "
                     f"{len(gate['head_mismatches'])} differ on the proposed revision."])
        if r["state"]=="verified":
            body.append("The suggested edit matched the base on all repeatable inputs.")
    if r["state"]=="verified":
        patch = r["patch"]
        fence = "\x60" * max(3,1+max((len(m) for m in re.findall(r"\x60+",patch)),default=0))
        body.extend(["","Suggested change", "",fence+"diff",patch.rstrip(),fence])
    return "\n".join(body)+"\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base",required=True)
    parser.add_argument("--head",required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--model-rank",action="store_true")
    args=parser.parse_args()
    base,head=[git("rev-parse","--verify","--end-of-options",ref+"^{commit}").decode().strip() for ref in (args.base,args.head)]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name,rev in [("base",base),("head",head)]:
            snapshot(rev,root/name)
        config=json.loads((root/"base/proofline.json").read_text())
        report=review(root/"base",root/"head",config,ranker=model_order if args.model_rank else None)
    report.update(base=base,head=head)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"review.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (args.out/"review.md").write_text(markdown(report),encoding="utf-8")
    if "generated_tests" in report:
        (args.out/"test_regression.py").write_text(export(report["generated_tests"]), encoding="utf-8")
    print(report["state"]+": "+report["reason"])


if __name__=="__main__":
    main()
