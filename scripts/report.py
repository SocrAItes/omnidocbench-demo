"""Produce an offline case viewer and transparent pairwise diagnostics."""
from itertools import combinations
from pathlib import Path
from html import escape
import json

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"data"
RESULTS = ROOT/"results"


def read(path):
    return json.loads(path.read_text())


def official(suite, name, component):
    return read(RESULTS/suite/"result"/f"{name}_{component}.json")


def pair_check(gt, pred):
    """Report matched coverage separately from pairwise inversions."""
    if len(set(gt)) != len(gt) or len(set(pred)) != len(pred):
        raise ValueError("Repeated IDs need a separate alignment policy")
    pred_rank = {v: i for i, v in enumerate(pred)}
    matched = [v for v in gt if v in pred_rank]
    pairs = list(combinations(matched, 2))
    inversions = [[a, b] for a, b in pairs if pred_rank[a] > pred_rank[b]]
    return dict(gt_count=len(gt), matched=len(matched), pairs=len(pairs),
                inversions=inversions, missing=[v for v in gt if v not in pred_rank])


def table(headers, rows):
    return "<table><thead><tr>"+"".join(f"<th>{escape(c)}</th>" for c in headers)+"</tr></thead><tbody>"+"".join(
        "<tr>"+"".join(f"<td>{escape(str(c))}</td>" for c in row)+"</tr>" for row in rows)+"</tbody></table>"


def annotated(page):
    info = page["page_info"]
    rects = []
    for b in page["layout_dets"]:
        if b.get("ignore") or b.get("order") is None:
            continue
        xx, yy = b["poly"][::2], b["poly"][1::2]
        x, y = min(xx), min(yy)
        label = b["order"]
        rects.append(f'<g><title>order {label}, anno_id {b["anno_id"]}</title>'
                     f'<rect x="{x}" y="{y}" width="{max(xx)-x}" height="{max(yy)-y}"/>'
                     f'<rect class="tag" x="{x-30}" y="{y}" width="33" height="32"/>'
                     f'<text x="{x-14}" y="{y+24}">{label}</text></g>')
    return (f'<figure><img src="data/images/{escape(info["image_path"])}" alt="论文原页">'
            f'<svg viewBox="0 0 {info["width"]} {info["height"]}">{"".join(rects)}</svg></figure>')


def main():
    pages = read(DATA/"five_pages.json")
    records = []
    cases = []
    mineru = "mineru_quick_match"
    read_rows = {r["img_id"]:r for r in official("mineru", mineru, "reading_order_result")}
    text_by_page = official("mineru", mineru, "text_block_per_page_edit")
    for p in pages:
        info = p["page_info"]
        name, n = info["image_path"], info["sample_id"]
        row = read_rows[name]
        raw = read(DATA/"mineru_blocks"/Path(name).with_suffix(".json"))
        diag = pair_check(row["gt"], row["pred"])
        r = dict(id=n, text=text_by_page[name], order=row["edit"], **diag)
        records.append(r)
        paragraphs = "".join(f'<li><b>{escape(b["type"])}</b> {escape(str(b["content"]))}</li>'
                             for b in raw["blocks"] if b.get("content"))
        cases.append(f'<details><summary>样本 {n} · 顺序误差 {r["order"]:.4f} · 可比较 {r["pairs"]} 对</summary>'
                     '<div class="cols"><div><h3>人工标注的块与顺序</h3>'+annotated(p)+'</div><div>'
                     f'<h3>计分器使用的序列</h3><p>标注　{escape(str(row["gt"]))}</p>'
                     f'<p>预测　{escape(str(row["pred"]))}</p><h3>MinerU 原始输出顺序</h3>'
                     f'<ol class="raw">{paragraphs}</ol></div></div></details>')
    controls = []
    anchor = next(p for p in pages if p["page_info"]["sample_id"] == 190)
    labels = dict(baseline="原样", split="拆开首段", swap="互换第 6、7 块", delete="删除第 6 块")
    for name, label in labels.items():
        for suite, mode in (("controls", "quick_match"), ("controls", "simple_match"), ("simple_fixed", "simple_match")):
            key = f"{name}_{mode}"
            d = official(suite, key, "metric_result")
            r = official(suite, key, "reading_order_result")[0]
            controls.append(dict(sample=name, suite=suite, method=mode, label=label,
                                 text=d["text_block"]["all"]["Edit_dist"]["ALL_page_avg"],
                                 order=r["edit"], **pair_check(r["gt"],r["pred"])))
    probe = official("join_probe","joined_fragments_quick_match","text_block_per_page_edit")
    probe_score = next(iter(probe.values()))
    summary = dict(mineru=records, controls=controls, page180_joined_text=probe_score)
    qrows = [[r["label"],f'{r["text"]:.5f}', f'{r["order"]:.5f}',f'{r["matched"]}/{r["gt_count"]}',
              f'{len(r["inversions"])}/{r["pairs"]}'] for r in controls if r["method"]=="quick_match"]
    head = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>双栏论文的阅读顺序评测</title><style>
*{box-sizing:border-box}body{overflow-wrap:anywhere;max-width:1080px;margin:42px auto;padding:0 24px 60px;color:#172f33;background:#fafaf7;font:17px/1.65 system-ui,sans-serif}h1,h2,h3{line-height:1.3}h1{font-size:clamp(30px,4.5vw,46px)}h2{margin-top:42px;border-top:1px solid #b7c8c4;padding-top:22px}h3{font-size:17px}table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%}td,th{text-align:left;border-bottom:1px solid #d8dfdb;padding:8px 4px}th{color:#15645f}details{margin:14px 0;border-bottom:1px solid #c6d4cd;padding:6px 0}summary{cursor:pointer;color:#075f60;font-weight:650}.cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:22px}figure{position:relative;margin:0}figure img{width:100%;display:block}svg{position:absolute;inset:0;width:100%;height:100%}svg rect{fill:transparent;stroke:#197a82;stroke-width:3}.tag{fill:#06575e;stroke:none}svg text{fill:white;font: bold 23px sans-serif;text-anchor:middle}ol.raw{max-height:580px;overflow:auto;font-size:14px;padding-left:2em}.raw li{padding:4px 0}.raw b{color:#1c6762}a{color:#056668}@media(max-width:650px){.cols{grid-template-columns:1fr}body{padding:0 12px;font-size:15px}td,th{font-size:13px}}</style><main>"""
    case_image = annotated(anchor)
    case180 = next(p for p in pages if p["page_info"]["sample_id"]==180)
    crop_view = dict(case180,layout_dets=[b for b in case180["layout_dets"] if b.get("order") in (10,13)])
    before = next(r["text"] for r in records if r["id"]==180)
    body = [head,"<h1>双栏论文有没有被读串？</h1><p>OmniDocBench 评测复现 · MinerU2.5 本地推理 · 2026 年 11 月 30 日</p>",
            "<h2>样本 190 的人工对照</h2><p>同一页共有 15 个计分块。第 6 块位于左栏末尾，第 7 块位于右栏开头。保留全部字符并交换这两块，可单独检验评分器对串栏的反应。以下为原版 quick_match，编辑距离越低越好。</p>",
            table(["预测改动","文本误差","顺序误差","匹配块 / 标注块","逆序对 / 可比对"],qrows),
            "<details><summary>查看样本 190 的标注原图</summary>"+case_image+"</details>",
            "<h2>5 页真实 MinerU 输出</h2>",
            table(["样本 ID","文本误差","顺序误差","参与计分的标注块","可比较块对"],
                  [[r["id"],f'{r["text"]:.5f}',f'{r["order"]:.5f}',r["gt_count"],r["pairs"]] for r in records]),
            "<p>块对数和逆序对由本项目在官方输出的块序列上计算。样本 201 只有一个计分块，无法从该页验证两个块的先后关系。原图标框包含部分未进入最终指标的元素。</p>",
            *cases,"<h2>一次跨栏拼接实验</h2>",
            f"<p>样本 180 的第 10、13 块在标注中属于同一段。MinerU 输出中保留了两段文字，匹配日志仅把右栏后半段配给整段标注。在预测文件中把已有前半段移到后半段前并拼接，整页文本误差由 {before:.5f} 降到 {probe_score:.5f}，顺序误差仍为 0。拼接使用已知标注定位样例，用于解释扣分。</p>",
            "<p><a href='docs/experiments.md'>实验记录与解释</a>　<a href='results/summary.json'>机器可读结果</a></p></main></html>"]
    body.insert(-1,"<div class='cols'><div>"+annotated(crop_view)+"</div><div><h3>顺着原图查一次扣分</h3><p>人工标注将左栏块 10 和右栏块 13 连成一段。左侧预测结尾是 <code>usu</code>，右侧预测以 <code>ally characterized</code> 开头。</p><p>原始匹配仅取右侧片段，这个匹配项记 106 次字符编辑。把左侧已有内容移到右侧片段前，再用同一配置计分。</p><p><a href='results/mineru/result/mineru_quick_match_text_block_result.json'>原始匹配记录</a>　<a href='results/join_probe/result/joined_fragments_quick_match_text_block_result.json'>拼接后的匹配记录</a></p></div></div>")
    checks = read(RESULTS/"continuation_audit.json")
    audit_rows = []
    for group, label in (("development","开发页"),("holdout","按固定哈希抽取"),("positive","按标注补抽正例")):
        rr = checks[group]
        audit_rows.append([label, len(rr), sum(len(r["gt"]) for r in rr),
                           sum(r["tp"] for r in rr),sum(r["fp"] for r in rr),sum(r["fn"] for r in rr)])
    supplementary = []
    for group in ("holdout","positive"):
        order_by_page = {r["img_id"]:r for r in official(group,mineru,"reading_order_result")}
        texts = official(group,mineru,"text_block_per_page_edit")
        for r in checks[group]:
            order_row = order_by_page[r["file"]]
            supplementary.append(dict(group=group,id=r["id"],file=r["file"],text=texts[r["file"]],
                                      order=order_row["edit"],sequence=order_row["pred"],gt=order_row["gt"]))
    summary.update(supplementary=supplementary,continuation_review=checks)
    tables = {}
    for suite in ("tables_original","tables_fixed"):
        scores = official(suite,mineru,"reading_order_per_page_edit")
        rows = official(suite,mineru,"table_result")
        tables[suite] = {r["img_id"]:dict(pred_idx=r["pred_idx"],pred_position=r["pred_position"],
                                        order=scores[r["img_id"]],table_edit=r["metric"]["Edit_dist"]) for r in rows}
    summary["table_position_probe"] = tables
    display=[]
    ids={r["file"]:r["id"] for r in supplementary}
    for img,first in tables["tables_original"].items():
        fixed = tables["tables_fixed"][img]
        display.append([ids[img],str(first["pred_idx"]), "空",fixed["pred_position"],
                        f'{first["order"]:.4f}',f'{fixed["order"]:.4f}'])
    body.insert(2,"<h2>表格已读到，为什么顺序仍然扣分？</h2><p>两个真实页面都含有一张表。模型输出相同，官方评分器也成功匹配了表格，但索引 0 让它丢掉了表格在 Markdown 中的位置。修复位置记录后，表格重新参与顺序计算。</p>"+
                table(["样本","表格候选索引","原版位置","修复后位置","原版顺序误差","修复后顺序误差"],display)+
                "<p>位置是预测 Markdown 的字符偏移量。两页的表格内容编辑距离在复评前后相同。此处展示的是本地评分器修复，后文的模型原始成绩保留官方口径。</p>")
    (RESULTS/"summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    body.insert(-1,"<h2>让程序提示可能漏配的跨栏续段</h2><p>候选规则只读取模型的文本、块类型与位置。左栏末段没有明显句末标点，右栏下一个正文块以小写字母开始时，将两块交给人工核查。评估阶段才读取标注；左右候选框分别与标注框的交并比均至少为 0.5 才算命中。保留每页原始模型输出。</p>"+
                table(["取样方式","页数","标注续段对","命中","误报","漏报"],audit_rows)+
                "<p>哈希抽样组没有标注正例，只能观察误报。补抽组通过标注确保含有正例，可用来检查漏报；它的正例比例由实验设计决定。样本 162 的左栏以逗号收尾，右栏仍在续写同一句，当前规则漏报。本次保留这个失败例。</p>"+
                "<h3>补充页的原始模型得分</h3>"+
                table(["样本","文本误差","顺序误差","标注序列","预测序列"],
                      [[r["id"],f'{r["text"]:.5f}', f'{r["order"]:.5f}'," ".join(map(str,r["gt"]))," ".join(map(str,r["sequence"]))] for r in supplementary]))
    (ROOT/"demo.html").write_text("".join(body))


if __name__ == "__main__":
    main()
