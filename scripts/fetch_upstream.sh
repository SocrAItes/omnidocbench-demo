#!/usr/bin/env bash
set -euo pipefail

repo="${1:?Pass the destination for the pinned upstream checkout}"
commit=3b9b0bb6c778fff2a28c9123e2616443f1888296
if [[ -e "$repo" ]]; then
    [[ "$(git -C "$repo" rev-parse HEAD)" == "$commit" ]]
else
    git init -q "$repo"
    git -C "$repo" remote add origin https://github.com/opendatalab/OmniDocBench.git
    git -C "$repo" fetch --depth=1 origin "$commit"
    git -C "$repo" checkout --quiet --detach FETCH_HEAD
fi
