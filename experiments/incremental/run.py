"""Replay one evaluation submission, reusing page evidence from a previous round."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
METRICS = ("text_block", "reading_order")
CONFIG = {"metrics": {k: {"metric": ["Edit_dist"]} for k in METRICS},
          "dataset": {"dataset_name":"end2end_dataset", "match_method":"quick_match",
                      "match_workers":1, "quick_match_truncated_timeout_sec":300, "match_timeout_sec":420}}
COMMIT = "3b9b0bb6c778fff2a28c9123e2616443f1888296"


def dump(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def fingerprint(value):
    raw = json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    return hashlib.sha256(raw).hexdigest()


def execution_context(repo):
    sha = subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
    if sha != COMMIT or subprocess.check_output(["git","-C",str(repo),"status","--porcelain","--untracked-files=all"]):
        raise ValueError("This experiment requires a clean checkout of the recorded commit")
    return dict(commit=sha, config=CONFIG, python=sys.version, platform=platform.platform(),
                packages=sorted((d.metadata["Name"],d.version) for d in importlib.metadata.distributions()),
                overrides={k:v for k,v in os.environ.items() if k.startswith(("OMNIDOCBENCH_", "OMP_", "OPENBLAS_", "MKL_"))})


def page_key(page, md, engine):
    return fingerprint([engine, page, hashlib.sha256(md).hexdigest()])


def run(repo, gt_path, predictions, engine, out, cache):
    start=time.perf_counter()
    out.mkdir()
    pages=json.loads(gt_path.read_text())
    names=[p["page_info"]["image_path"] for p in pages]
    if len(names)!=len(set(names)):
        raise ValueError("Duplicate page name")
    hits, pending, results = [], [], {}
    for p, name in zip(pages,names):
        md=(predictions/Path(name).with_suffix(".md")).read_bytes()
        key=page_key(p,md,engine)
        entry=cache/f"{key}.json" if cache else None
        if entry and entry.exists():
            record=json.loads(entry.read_text())
            if record["key"]!=key or record["name"]!=name:
                raise ValueError("Inconsistent cache entry")
            results[name]=record["scores"]
            hits.append(name)
        else:
            pending.append((p,name,key))
    if pending:
        partial=out/"pages.json"
        dump(partial,[p for p,_,_ in pending])
        cfg={"end2end_eval":{"metrics":CONFIG["metrics"],"dataset":dict(CONFIG["dataset"],
                ground_truth={"data_path":str(partial)},prediction={"data_path":str(predictions)})}}
        cfg_path=out/"config.json"
        dump(cfg_path,cfg)
        with (out/"official.log").open("w") as log:
            subprocess.run([sys.executable,str(repo/"pdf_validation.py"),"--config",str(cfg_path)],
                           cwd=out,stdout=log,stderr=subprocess.STDOUT,check=True)
        prefix=out/"result"/f"{predictions.name}_quick_match"
        def read(s):
            return json.loads(Path(f"{prefix}_{s}.json").read_text())
        fallbacks=read("run_summary")["stage_execution"]["page_match"]["fallbacks"]
        if any(v["count"] for v in fallbacks.values()):
            raise ValueError("Timing fallback occurred; omit this trial from the comparison")
        scores={m:read(f"{m}_per_page_edit") for m in METRICS}
        for m in METRICS:
            if set(scores[m])!={n for _,n,_ in pending}:
                raise ValueError(f"Incomplete output for {m}")
        for _,name,key in pending:
            results[name]={m:scores[m][name] for m in METRICS}
            if cache:
                with tempfile.NamedTemporaryFile(mode="w",dir=cache,delete=False) as f:
                    json.dump(dict(key=key,name=name,scores=results[name]),f,allow_nan=False)
                os.replace(f.name,cache/f"{key}.json")
    means={m:statistics.mean(results[n][m] for n in names) for m in METRICS}
    report=dict(pages=results,means=means,hits=hits,recomputed=[n for _,n,_ in pending])
    dump(out/"scores.json",report)
    report["seconds"]=time.perf_counter()-start
    print(out.name,len(hits),len(pending),round(report["seconds"],3),flush=True)
    return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("repo",type=Path)
    parser.add_argument("output",type=Path,help="New directory for cache, evaluation logs and results")
    args=parser.parse_args()
    repo=args.repo.resolve()
    root=args.output.resolve()
    root.mkdir()
    env=execution_context(repo)
    dump(root/"environment.json",env)
    engine=fingerprint(env)
    gt=PROJECT/"data/five_pages.json"
    original=PROJECT/"data/mineru"
    revised=root/"revised"
    revised.mkdir()
    for page in json.loads(gt.read_text()):
        name=Path(page["page_info"]["image_path"]).with_suffix(".md").name
        shutil.copyfile(original/name,revised/name)
        if page["page_info"]["sample_id"]==190:
            path=revised/name
    paragraphs=path.read_text().split("\n\n")
    anchors=["Kadokami K,", "Ma H,"]
    left,right=([i for i,t in enumerate(paragraphs) if t.startswith(a)] for a in anchors)
    if len(left)!=1 or len(right)!=1 or right[0]!=left[0]+1:
        raise ValueError("Expected two adjacent blocks at the column boundary")
    a,b=left[0],right[0]
    paragraphs[a],paragraphs[b]=paragraphs[b],paragraphs[a]
    path.write_text("\n\n".join(paragraphs))
    seed=root/"initial_cache"
    seed.mkdir()
    first=run(repo,gt,original,engine,root/"initial",seed)
    timing=[]
    for trial,order in enumerate([("incremental","full"),("full","incremental")],1):
        # Each trial starts from the original submission. Both test arms read
        # exactly the same revised files and reference annotations.
        cache=root/f"trial{trial}_cache"
        shutil.copytree(seed,cache)
        measured={}
        for method in order:
            measured[method]=run(repo,gt,revised,engine,root/f"trial{trial}_{method}",
                                 cache if method=="incremental" else None)
        assert measured["incremental"]["pages"]==measured["full"]["pages"]
        assert measured["incremental"]["means"]==measured["full"]["means"]
        assert len(measured["incremental"]["hits"])==4
        edited=measured["incremental"]["recomputed"]
        assert len(edited)==1 and Path(edited[0]).with_suffix(".md").name==path.name
        timing.append({m:measured[m]["seconds"] for m in order})
    old,new=first["pages"][edited[0]],measured["full"]["pages"][edited[0]]
    assert new["reading_order"]>old["reading_order"] and old["text_block"]==new["text_block"]
    report=dict(timing=timing,initial_seconds=first["seconds"],case=edited[0],before=old,after=new,
                original_means=first["means"],revised_means=measured["full"]["means"],hits=4,
                recomputed=1,all_page_values_identical=True)
    dump(root/"comparison.json",report)
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    main()
