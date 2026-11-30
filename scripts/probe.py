"""Counterfactual for page 180. Join two existing cross-column fragments only."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
data = ROOT/"data"
page = next(p for p in json.loads((data/"five_pages.json").read_text())
            if p["page_info"]["sample_id"] == 180)
name = Path(page["page_info"]["image_path"]).with_suffix(".md").name
paragraphs = (data/"mineru"/name).read_text().rstrip("\n").split("\n\n")
def locate(prefix):
    ids = [i for i, t in enumerate(paragraphs) if t.startswith(prefix)]
    if len(ids) != 1:
        raise ValueError(f"Expected a unique fragment with prefix {prefix!r}")
    return ids[0]
left = locate("Concerning the quality")
right = locate("ally characterized")
assert left < right
paragraphs[right] = paragraphs[left] + paragraphs[right]
del paragraphs[left]
out = data/"joined_fragments"
out.mkdir(exist_ok=True)
(out/name).write_text("\n\n".join(paragraphs) + "\n")
(data/"probe_page.json").write_text(json.dumps([page], indent=2, ensure_ascii=False))
