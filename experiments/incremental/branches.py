"""Apply four predefined edits to one real prediction and audit score responses."""
import argparse
import json
from pathlib import Path
import shutil
from run import PROJECT, dump, execution_context, fingerprint, run


def make_variant(paragraphs, kind):
    content=paragraphs.copy()
    def index(prefix):
        idx=[i for i,p in enumerate(content) if p.startswith(prefix)]
        if len(idx)!=1:
            raise ValueError(f"Expected unique anchor {prefix}")
        return idx[0]
    if kind in ("swap","swap_then_split"):
        a,b=index("Kadokami K,"),index("Ma H,")
        assert b==a+1
        content[a],content[b]=content[b],content[a]
    if kind in ("split","swap_then_split"):
        a=index("major chemicals")
        text=content[a]
        pos=text.index(" ",len(text)//2)
        content[a:a+1]=[text[:pos],text[pos+1:]]
    if kind=="drop":
        del content[index("Kadokami K,")]
    return content


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("repo",type=Path)
    parser.add_argument("output",type=Path,help="New path for a fresh tree")
    args=parser.parse_args()
    repo=args.repo.resolve()
    out=args.output.resolve()
    out.mkdir()
    cache=out/"cache"
    cache.mkdir()
    engine=fingerprint(execution_context(repo))
    gt=PROJECT/"data/five_pages.json"
    pages=json.loads(gt.read_text())
    original=PROJECT/"data/mineru"
    name=next(p["page_info"]["image_path"] for p in pages if p["page_info"]["sample_id"]==190)
    md_name=Path(name).with_suffix(".md").name
    base=run(repo,gt,original,engine,out/"baseline_scores",cache)
    reports={"baseline":base}
    for kind in ("split","swap","drop","swap_then_split"):
        variant=out/f"input_{kind}"
        variant.mkdir()
        for p in pages:
            filename=Path(p["page_info"]["image_path"]).with_suffix(".md").name
            shutil.copyfile(original/filename,variant/filename)
        path=variant/md_name
        path.write_text("\n\n".join(make_variant(path.read_text().split("\n\n"),kind)))
        reports[kind]=run(repo,gt,variant,engine,out/f"{kind}_scores",cache)
    res={k:v["pages"][name] for k,v in reports.items()}
    diagnosis={
        "split_invariant":res["baseline"]==res["split"],
        "swap_affects_order_only":res["swap"]["reading_order"]>res["baseline"]["reading_order"]
                               and res["swap"]["text_block"]==res["baseline"]["text_block"],
        "drop_detected":all(res["drop"][m]>res["baseline"][m] for m in res["drop"]),
        "split_keeps_real_swap_penalty":res["swap_then_split"]==res["swap"],
    }
    counts={k:len(v["recomputed"]) for k,v in reports.items()}
    dump(out/"branch_summary.json",dict(case=name, scores=res,checks=diagnosis,recomputed=counts,
         full_page_evaluations=len(pages)*len(reports),actual_page_evaluations=sum(counts.values())))
    print(json.dumps(diagnosis))


if __name__=="__main__":
    main()
