"""Select fixed public pages, download their scans and construct paired controls."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REV = "aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec"
BASE = f"https://huggingface.co/datasets/opendatalab/OmniDocBench/resolve/{REV}"
IDS = [166, 174, 180, 190, 201]
ANCHOR = 190


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def fetch(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    subprocess.run(["curl", "-fLsS", "--retry", "3", "--max-time", "120",
                    url, "-o", str(part)], check=True)
    part.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--full-json", type=Path, required=True,
                        help="Cache path for the full pinned annotation file")
    path = parser.parse_args().full_json
    if not path.exists():
        fetch(f"{BASE}/OmniDocBench.json?download=true", path)
    pages = json.loads(path.read_text())
    selected = sorted([p for p in pages if p["page_info"].get("sample_id") in IDS],
                      key=lambda p: p["page_info"]["sample_id"])
    assert [p["page_info"]["sample_id"] for p in selected] == IDS
    manifest = []
    for page in selected:
        info = page["page_info"]
        assert info["page_attribute"]["layout"] == "double_column"
        assert info["page_attribute"]["data_source"] == "academic_literature"
        image = DATA / "images" / info["image_path"]
        if not image.exists():
            fetch(f"{BASE}/images/{image.name}?download=true", image)
        manifest.append(dict(id=info["sample_id"], file=image.name,
                             sha256=hashlib.sha256(image.read_bytes()).hexdigest()))
    save(DATA / "manifest.json", manifest)
    save(DATA / "five_pages.json", selected)
    anchor = next(p for p in selected if p["page_info"]["sample_id"] == ANCHOR)
    save(DATA / "control_page.json", [anchor])
    blocks = sorted([b for b in anchor["layout_dets"] if b.get("order") is not None
                     and not b.get("ignore")], key=lambda b: b["order"])
    assert [b["order"] for b in blocks] == list(range(1, 16))
    assert not anchor["extra"]["relation"]
    texts = [b["text"] for b in blocks]
    boundary = texts[0].index(" ", len(texts[0]) // 2)
    split = texts.copy()
    split[0] = texts[0][:boundary] + "\n\n" + texts[0][boundary+1:]
    swap = texts.copy()
    swap[5], swap[6] = swap[6], swap[5]
    variants = dict(baseline=texts, split=split, swap=swap, delete=texts[:5]+texts[6:])
    for name, values in variants.items():
        out = DATA / "controls" / name / Path(anchor["page_info"]["image_path"]).with_suffix(".md")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n\n".join(values) + "\n")
    save(DATA / "control_design.json", dict(anchor=ANCHOR, split_order=1, split_char=boundary,
         swap_orders=[6,7], delete_order=6, blocks=[
             dict(order=b["order"], anno_id=b["anno_id"], poly=b["poly"],
                  category=b["category_type"]) for b in blocks]))


if __name__ == "__main__":
    main()
