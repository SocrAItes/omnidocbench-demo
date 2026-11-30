"""Self-contained reproduction using original fixture text and five synthetic pages."""
import argparse
from pathlib import Path
import json
import shutil
import subprocess
import sys

from run import COMMIT, PROJECT, dump, execution_context, fingerprint, run

TABLE = "<table><tr><td>Instrument</td><td>Reading</td></tr><tr><td>Sensor A</td><td>17</td></tr></table>"
PARAGRAPHS = (
    "Engineers recorded hourly temperatures at three observation stations.",
    "The calibration team reset the voltage before each measurement.",
    "Several instruments reported intermittent gaps during the experiment.",
    "Observers logged their arrival and departure times for every session.",
    "The data manager archived a final copy in the laboratory registry.",
)


def generate_inputs(output):
    pages = []
    original = output / "original"
    revised = output / "revised"
    original.mkdir()
    revised.mkdir()
    for i in range(5):
        name = f"example-{i}"
        annotations = []
        for number, (category, field, value) in enumerate(
            [("table", "html", TABLE)] +
            [("text_block", "text", p) for p in PARAGRAPHS], start=1
        ):
            y = 40 * number
            annotations.append({
                "category_type": category, field: value, "anno_id": number,
                "order": number, "ignore": False, "attribute": {},
                "poly": [40, y, 500, y, 500, y + 30, 40, y + 30],
            })
        pages.append({
            "layout_dets": annotations, "extra": {"relation": []},
            "page_info": {"image_path": f"{name}.jpg", "page_no": i, "width": 600, "height": 300,
                          "page_attribute": {"data_source": "academic_literature",
                                             "language": "english", "layout": "double_column"}},
        })
        (original / f"{name}.md").write_text("\n\n".join((TABLE, *PARAGRAPHS)) + "\n")
        content = (*PARAGRAPHS, TABLE) if i == 0 else (TABLE, *PARAGRAPHS)
        (revised / f"{name}.md").write_text("\n\n".join(content) + "\n")
    annotation = output / "labels.json"
    dump(annotation, pages)
    return annotation, original, revised


def check_original_position(repo, labels, prediction, output):
    output.mkdir()
    config = output / "config.json"
    dump(config, {"end2end_eval": {
        "dataset": {"dataset_name": "end2end_dataset", "match_method": "quick_match",
                    "match_workers": 1, "ground_truth": {"data_path": str(labels)},
                    "prediction": {"data_path": str(prediction)}},
        "metrics": {"reading_order": {"metric": ["Edit_dist"]}},
    }})
    with (output / "scorer.log").open("w") as log:
        subprocess.run([sys.executable, str(repo / "pdf_validation.py"), "--config", str(config)],
                       cwd=output, stdout=log, stderr=subprocess.STDOUT, check=True)
    scores = output / "result" / f"{prediction.name}_quick_match_reading_order_per_page_edit.json"
    return json.loads(scores.read_text())["example-0.jpg"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    args = parser.parse_args()
    repo, output = args.repo.resolve(), args.output.resolve()
    engine = fingerprint(execution_context(repo))
    output.mkdir()
    annotation, original, revised = generate_inputs(output)

    cache = output / "cache"
    cache.mkdir()
    run(repo, annotation, original, engine, output / "cache_seed", cache)
    incremental = run(repo, annotation, revised, engine, output / "incremental", cache)
    full = run(repo, annotation, revised, engine, output / "full", None)
    assert incremental["pages"] == full["pages"]
    assert incremental["means"] == full["means"]
    assert len(incremental["hits"]) == 4 and len(incremental["recomputed"]) == 1

    patched = output / "patched-scorer"
    subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(repo), str(patched)], check=True)
    subprocess.run(["git", "-C", str(patched), "checkout", "--quiet", "--detach", COMMIT], check=True)
    subprocess.run(["git", "-C", str(patched), "apply",
                    str(PROJECT / "patches/simple_match_both_fixes.patch")], check=True)
    original_scores = {
        label: check_original_position(repo, annotation, preds, output / f"original_{label}")
        for label, preds in (("correct", original), ("moved", revised))
    }
    patched_scores = {
        label: check_original_position(patched, annotation, preds, output / f"patched_{label}")
        for label, preds in (("correct", original), ("moved", revised))
    }
    assert original_scores["correct"] == original_scores["moved"]
    assert patched_scores["correct"] == 0 < patched_scores["moved"]
    shutil.rmtree(patched)
    result = {"original": original_scores, "patched": patched_scores,
              "cache_hits": len(incremental["hits"]), "recomputed": len(incremental["recomputed"]),
              "full_and_incremental_scores_match": True}
    dump(output / "comparison.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
