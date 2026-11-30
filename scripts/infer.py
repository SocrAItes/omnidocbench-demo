"""Infer each page from pixels with MinerU2.5. No ground truth enters the model."""
import argparse
import hashlib
import json
import time
from pathlib import Path

from PIL import Image
from mineru_vl_utils import MinerUClient

ROOT = Path(__file__).resolve().parents[1]
WEIGHT_SHA = "3a804fae906b01b0b2c66468c3e697c76446da4d4c66cb615a18e7755e39bc0c"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--holdout", action="store_true")
    group.add_argument("--positive", action="store_true")
    args = parser.parse_args()
    model = args.model_dir.resolve()
    data = ROOT/"data/holdout" if args.holdout else ROOT/"data"
    if args.positive:
        data = ROOT/"data/positive"
    with (model/"model.safetensors").open("rb") as weights:
        if hashlib.file_digest(weights, "sha256").hexdigest() != WEIGHT_SHA:
            raise ValueError("Weight checksum mismatch")
    md_dir = data/"mineru"
    raw_dir = data/"mineru_blocks"
    md_dir.mkdir(exist_ok=True)
    raw_dir.mkdir(exist_ok=True)
    client = MinerUClient(backend="mlx-engine", model_path=str(model),
                          batch_size=1, handle_equation_block=False)
    manifest = json.loads((data/"manifest.json").read_text())
    for item in manifest:
        image = data/"images"/item["file"]
        if hashlib.sha256(image.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Image checksum mismatch for {image.name}")
        print("start", item["id"], image.name, flush=True)
        start = time.monotonic()
        with Image.open(image) as scan:
            blocks = client.two_step_extract(scan.convert("RGB"))
        seconds = time.monotonic()-start
        record = {"id":item["id"], "image":image.name, "elapsed_seconds":seconds, "blocks":blocks}
        (raw_dir/f"{image.stem}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False))
        content = "\n\n".join(b["content"] for b in blocks if b.get("content"))
        if not content.strip():
            raise ValueError(f"Empty model output for {image.name}")
        (md_dir/f"{image.stem}.md").write_text(content+"\n")
        print("done", item["id"], len(blocks), round(seconds,2), flush=True)


if __name__ == "__main__":
    main()
