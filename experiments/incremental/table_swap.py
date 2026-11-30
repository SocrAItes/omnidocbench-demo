"""Check discrimination: move an unchanged table past all nine prose blocks."""
import argparse
from pathlib import Path
import json
import subprocess
import sys
from run import PROJECT, COMMIT, dump, METRICS


def main():
    p=argparse.ArgumentParser()
    p.add_argument("original",type=Path)
    p.add_argument("patched",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    out=args.out.resolve()
    out.mkdir()
    page=next(p for p in json.loads((PROJECT/"data/holdout/pages.json").read_text())
              if p["page_info"]["sample_id"]==977)
    name=page["page_info"]["image_path"]
    md=Path(name).with_suffix(".md")
    text=(PROJECT/"data/holdout/mineru"/md).read_text()
    blocks=text.split("\n\n")
    [index]=[i for i,b in enumerate(blocks) if b.startswith("<table>")]
    [last]=[i for i,b in enumerate(blocks) if b.startswith("The median dose")]
    assert index<last
    table=blocks.pop(index)
    blocks.insert(last,table)
    assert sorted(blocks)==sorted(text.split("\n\n"))
    pred=out/"moved"
    pred.mkdir()
    (pred/md).write_text("\n\n".join(blocks))
    dump(out/"page.json",[page])
    comparison={}
    for label,repo in (("tables_original",args.original.resolve()),("tables_fixed",args.patched.resolve())):
        if subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()!=COMMIT:
            raise ValueError("Unexpected upstream revision")
        patch=subprocess.check_output(["git","-C",str(repo),"diff","HEAD"])
        expected=b"" if label=="tables_original" else (PROJECT/"patches/simple_match_both_fixes.patch").read_bytes()
        assert patch==expected
        work=out/label
        work.mkdir()
        config={"end2end_eval":{"metrics":{m:{"metric":["Edit_dist"]} for m in (*METRICS,"table")},
                "dataset":{"dataset_name":"end2end_dataset","ground_truth":{"data_path":str(out/"page.json")},
                           "prediction":{"data_path":str(pred)},"match_method":"quick_match","match_workers":1}}}
        dump(work/"config.json",config)
        with (work/"official.log").open("w") as log:
            subprocess.run([sys.executable,str(repo/"pdf_validation.py"),"--config",str(work/"config.json")],
                           cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
        result={}
        for scenario,folder,prefix in (("correct",PROJECT/"results"/label/"result","mineru"),
                                       ("moved",work/"result","moved")):
            scores={m:json.loads((folder/f"{prefix}_quick_match_{m}_per_page_edit.json").read_text())[name]
                    for m in (*METRICS,"table")}
            rows=json.loads((folder/f"{prefix}_quick_match_reading_order_result.json").read_text())
            record=next(r for r in rows if r["img_id"]==name)
            result[scenario]=dict(scores=scores,gt=record["gt"],pred=record["pred"])
        comparison[label]=result
    dump(out/"comparison.json",comparison)
    print(json.dumps(comparison))


if __name__=="__main__":
    main()
