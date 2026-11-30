"""Flag possible English cross-column continuations, then audit against held-out labels."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
def cross(a,b):
    return a[2] <= .5 and b[0] >= .5

def flag(blocks):
    # A caption can intervene in Markdown reading order. A heading or a reference
    # entry is evidence of a new section and prevents a proposed join.
    flow = [(i,b) for i,b in enumerate(blocks)
            if b["type"] in ("text","title","ref_text","table","code","equation")]
    return [(i,j) for (i,a),(j,b) in zip(flow,flow[1:])
            if a["type"] == b["type"] == "text" and cross(a["bbox"],b["bbox"])
            and re.search(r"[A-Za-z][-‐­]?$", (a.get("content") or "").rstrip())
            and re.match(r"[a-z]", (b.get("content") or "").lstrip())]

def iou(a,b):
    inter = max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return inter/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter)

def reference_pairs(page):
    info = page["page_info"]
    def box(b):
        x,y = b["poly"][::2],b["poly"][1::2]
        return [min(x)/info["width"],min(y)/info["height"],max(x)/info["width"],max(y)/info["height"]]
    items={b["anno_id"]:b for b in page["layout_dets"] if b["category_type"]=="text_block" and not b.get("ignore")}
    out=[]
    for rel in page["extra"]["relation"]:
        a,b = rel["source_anno_id"],rel["target_anno_id"]
        if rel["relation_type"]!="truncated" or a not in items or b not in items:
            continue
        left,right = sorted((items[a],items[b]),key=lambda t:t["order"])
        x,y = box(left),box(right)
        if cross(x,y):
            out.append((left["order"],right["order"],x,y))
    return out

def audit(data, gt):
    rows=[]
    for page in json.loads((data/gt).read_text()):
        info=page["page_info"]
        raw=data/"mineru_blocks"/Path(info["image_path"]).with_suffix(".json")
        blocks=json.loads(raw.read_text())["blocks"]
        pred=flag(blocks)
        refs=reference_pairs(page)
        matches=[]
        used=set()
        for i,j in pred:
            candidates=[(min(iou(blocks[i]["bbox"],x),iou(blocks[j]["bbox"],y)),k)
                        for k,(_,_,x,y) in enumerate(refs) if k not in used]
            best=max(candidates,default=(0,None))
            if best[0]>=.5:
                used.add(best[1])
                matches.append(dict(pred=[i,j],gt=refs[best[1]][:2],min_iou=best[0]))
        rows.append(dict(id=info["sample_id"],file=info["image_path"],pred=pred,gt=[v[:2] for v in refs],
                         matches=matches,tp=len(matches),fp=len(pred)-len(matches),fn=len(refs)-len(matches)))
    return rows

def main():
    data=ROOT/"data"
    report=dict(development=audit(data,"five_pages.json"),holdout=audit(data/"holdout","pages.json"),
                positive=audit(data/"positive","pages.json"))
    (ROOT/"results/continuation_audit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    for group,rows in report.items():
        print(group,[(r["id"],r["tp"],r["fp"],r["fn"]) for r in rows])

if __name__=="__main__":
    main()
