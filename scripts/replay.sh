#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
: "${EVAL_PYTHON:?Set EVAL_PYTHON to the Python 3.10 evaluator interpreter}"
cache_dir="$(mktemp -d)"
trap 'rm -rf "$cache_dir"' EXIT
upstream="${1:?Pass the path to the pinned upstream checkout}"
git clone --quiet --shared --no-checkout -- "$upstream" "$cache_dir/upstream"
repo="$cache_dir/upstream"
git -C "$repo" checkout --quiet --detach 3b9b0bb6c778fff2a28c9123e2616443f1888296
git -C "$repo" worktree add --quiet --detach "$cache_dir/adapter" HEAD
git -C "$cache_dir/adapter" apply "$project_dir/patches/simple_match_adapter.patch"
git -C "$repo" worktree add --quiet --detach "$cache_dir/both" HEAD
git -C "$cache_dir/both" apply "$project_dir/patches/simple_match_both_fixes.patch"
run="$project_dir/scripts/evaluate_runs.py"
"$EVAL_PYTHON" "$run" "$repo" demo
"$EVAL_PYTHON" "$run" "$repo" controls --simple-repo "$cache_dir/adapter"
"$EVAL_PYTHON" "$run" "$repo" simple_fixed --simple-repo "$cache_dir/both"
"$EVAL_PYTHON" "$run" "$repo" mineru
"$EVAL_PYTHON" "$project_dir/scripts/probe.py"
"$EVAL_PYTHON" "$run" "$repo" join_probe
"$EVAL_PYTHON" "$run" "$repo" holdout
"$EVAL_PYTHON" "$run" "$repo" positive
"$EVAL_PYTHON" "$run" "$repo" tables_original
"$EVAL_PYTHON" "$run" "$repo" tables_fixed --simple-repo "$cache_dir/both"
"$EVAL_PYTHON" "$project_dir/scripts/flag_continuations.py"
"$EVAL_PYTHON" "$project_dir/scripts/report.py"
