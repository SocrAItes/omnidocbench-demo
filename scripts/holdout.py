"""Draw three additional pages deterministically and copy their original scans."""
import hashlib
import json
import sys
from flag_continuations import reference_pairs
from pathlib import Path
from prepare import BASE, DATA, IDS, fetch, save

pages = json.loads(Path(sys.argv[1]).read_text())
pool = []
for p in pages:
    info = p["page_info"]
    attr = info["page_attribute"]
    if (attr["data_source"] == "academic_literature" and attr["layout"] == "double_column"
        and attr["language"] == "english" and info.get("sample_id") not in IDS
        and sum(b["category_type"] == "text_block" and not b.get("ignore") for b in p["layout_dets"]) >= 3):
        pool.append(p)
def key(p):
    return hashlib.sha256(("omnidoc-holdout-v1/"+p["page_info"]["image_path"]).encode()).hexdigest()
selected = sorted(pool,key=key)[:3]
kind = "positive" if "--positive" in sys.argv[2:] else "holdout"
if kind == "positive":
    used = {key(p) for p in selected}
    selected = [p for p in sorted(pool, key=key) if key(p) not in used and reference_pairs(p)][:2]
    assert len(selected) == 2
dest = DATA/kind
manifest = []
for p in selected:
    info = p["page_info"]
    path = dest/"images"/info["image_path"]
    if not path.exists():
        fetch(f"{BASE}/images/{path.name}?download=true",path)
    manifest.append(dict(id=info["sample_id"],file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
save(dest/"manifest.json",manifest)
save(dest/"pages.json",selected)
