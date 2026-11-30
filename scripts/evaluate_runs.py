"""Run the unchanged official CLI. Keep its full outputs and effective config."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
COMMIT = "3b9b0bb6c778fff2a28c9123e2616443f1888296"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("suite", choices=("demo", "controls", "simple_fixed", "mineru", "join_probe", "holdout", "positive", "tables_original", "tables_fixed"))
    parser.add_argument("--simple-repo", type=Path, help="Separate checkout with the recorded return-value patch")
    args = parser.parse_args()
    if args.suite in ("controls", "simple_fixed", "tables_fixed") and args.simple_repo is None:
        parser.error(f"{args.suite} requires --simple-repo with the documented patch applied")
    repo = args.repo.resolve()
    rev = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    if rev != COMMIT:
        raise RuntimeError(f"Expected {COMMIT}, got {rev}")
    if args.suite == "demo":
        jobs = [(repo/"demo_data/omnidocbench_demo/OmniDocBench_demo.json",
                 repo/"demo_data/end2end", "quick_match")]
    elif args.suite in ("controls", "simple_fixed"):
        jobs = [(DATA/"control_page.json", DATA/"controls"/v, mode)
                for v in ("baseline", "split", "swap", "delete")
                for mode in (("simple_match",) if args.suite == "simple_fixed" else ("simple_match", "quick_match"))]
    elif args.suite in ("tables_original","tables_fixed"):
        selected = [p for p in json.loads((DATA/"holdout/pages.json").read_text()) if p["page_info"]["sample_id"] in (977,171)]
        if len(selected) != 2:
            raise ValueError("Missing paired table examples")
        pair_path = ROOT/"results"/args.suite/"table_pages.json"
        pair_path.parent.mkdir(parents=True,exist_ok=True)
        pair_path.write_text(json.dumps(selected,ensure_ascii=False,indent=2))
        jobs = [(pair_path,DATA/"holdout/mineru","quick_match")]
    elif args.suite in ("holdout","positive"):
        jobs = [(DATA/args.suite/"pages.json", DATA/args.suite/"mineru", "quick_match")]
    elif args.suite == "join_probe":
        jobs = [(DATA/"probe_page.json", DATA/"joined_fragments", "quick_match")]
    else:
        jobs = [(DATA/"five_pages.json", DATA/"mineru", "quick_match")]
    for gt, pred, mode in jobs:
        expected = {Path(p["page_info"]["image_path"]).with_suffix(".md").name
                    for p in json.loads(gt.read_text())}
        missing = [name for name in sorted(expected) if not (pred/name).is_file()]
        if missing:
            raise ValueError(f"Missing predictions: {missing}")
        out = ROOT/"results"/args.suite
        out.mkdir(parents=True, exist_ok=True)
        config = {"end2end_eval": {"metrics": {
            "text_block": {"metric": ["Edit_dist"]},
            "reading_order": {"metric": ["Edit_dist"]}},
            "dataset": {"dataset_name": "end2end_dataset",
                        "ground_truth": {"data_path": str(gt)},
                        "prediction": {"data_path": str(pred)},
                        "match_method": mode, "match_workers": 1}}}
        if args.suite.startswith("tables_"):
            config["end2end_eval"]["metrics"]["table"] = {"metric":["Edit_dist"]}
        chosen = args.simple_repo.resolve() if (mode == "simple_match" or args.suite == "tables_fixed") and args.simple_repo else repo
        diff = subprocess.check_output(["git", "-C", str(chosen), "diff", "HEAD"])
        patch = "simple_match_both_fixes.patch" if args.suite in ("simple_fixed","tables_fixed") else "simple_match_adapter.patch"
        expected_diff = (ROOT/"patches"/patch).read_bytes() if chosen != repo else b""
        chosen_rev = subprocess.check_output(["git", "-C", str(chosen), "rev-parse", "HEAD"], text=True).strip()
        if chosen_rev != COMMIT or diff != expected_diff:
            raise RuntimeError("Evaluator revision or tracked changes differ from the recorded experiment")
        config_path = out/f"{pred.name}_{mode}.yaml"
        config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False))
        log_path = ROOT/"logs"/f"{args.suite}_{pred.name}_{mode}.log"
        with log_path.open("w") as log:
            subprocess.run([sys.executable, str(chosen/"pdf_validation.py"), "--config", str(config_path)],
                           cwd=out, stdout=log, stderr=subprocess.STDOUT, check=True)
        prefix = out/"result"/f"{pred.name}_{mode}"
        for metric in ("reading_order", "text_block"):
            path = Path(f"{prefix}_{metric}_per_page_edit.json")
            scores = json.loads(path.read_text())
            if len(scores) != len(expected):
                raise ValueError(f"{path} has {len(scores)} pages; expected {len(expected)}")
        print(pred.name, mode, len(expected), "pages scored", flush=True)


if __name__ == "__main__":
    main()
