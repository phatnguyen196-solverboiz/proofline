"""Replay single-module before/after snapshots from 30 public upstream bug fixes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import statistics
import sys
import tempfile
import urllib.request
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agent.engine import review


def fetch(sha,path):
    url=f"https://raw.githubusercontent.com/TheAlgorithms/Python/{sha}/{path}"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=25) as response:
                return response.read(1_000_001)
        except OSError:
            if attempt==2: raise
            time.sleep(2)


def replay(case):
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        for directory,rev in [("base","fixed"),("head","buggy")]:
            file=root/directory/case["path"]
            file.parent.mkdir(parents=True)
            file.write_bytes(fetch(case[rev],case["path"]))
        # The fixed version supplies both the behavioral oracle and the diff location.
        # Candidate generation never receives its replacement text.
        result=review(root/"base",root/"head",{"module":case["path"]})
    return {"pr":case["pr"],"url":case["url"],**result}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=Path("benchmark-output"))
    args=parser.parse_args()
    manifest=json.loads((ROOT/"benchmark/manifest.json").read_text())
    args.out.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(replay,manifest))
    verified=[r for r in results if r["state"]=="verified"]
    reproduced=sum(len(r["stages"])==2 and bool(r["stages"][1].get("failed")) for r in results)
    summary={"total":len(results),"reproduced":reproduced,"test_verified_suggestions":len(verified),
             "abstained":len(results)-len(verified),"mean_review_seconds":round(statistics.mean(r["seconds"] for r in results),2),
             "model_api_usd_per_review":0,"human_adjudicated_precision":None}
    (args.out/"results.json").write_text(json.dumps({"summary":summary,"reviews":results},indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
