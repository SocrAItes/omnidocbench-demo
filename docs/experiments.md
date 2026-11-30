# 真实样本复现

本项目使用一个固定的 OmniDocBench 官方提交评分，基于已保存的 MinerU2.5 预测做变形测试。原论文提出相邻段落的匹配方法，后续官方版本加入多粒度自适应匹配。这里扩展了**针对评分器的成对回归实验**，并复用复评时输入完全相同的页面。[原论文第 4.2 节](https://arxiv.org/html/2412.07626v2#S4.SS2) · [官方版本记录](https://github.com/opendatalab/OmniDocBench#updates)

## 数据与版本

- 评测代码固定在 `3b9b0bb6c778fff2a28c9123e2616443f1888296`。相关补丁位于 [patches](../patches)，所涉上游代码使用 Apache-2.0。
- 页图与人工标注从官方数据集的固定修订 `aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec` 下载。本仓库随代码附带数值结果与原创合成示例。真实论文页、标注与预测在本地生成，请遵循上游数据使用条款。[数据集固定修订](https://huggingface.co/datasets/opendatalab/OmniDocBench/tree/aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec)
- 模型为 `opendatalab/MinerU2.5-2509-1.2B`，固定修订 `1aa090b41282e64fadd79c10572221f91ec21924`，在 Apple Silicon 上用 MLX 运行。推理脚本核验 2.31 GB 权重和输入页图的 SHA-256。[模型固定修订](https://huggingface.co/opendatalab/MinerU2.5-2509-1.2B/tree/1aa090b41282e64fadd79c10572221f91ec21924)

## 下载与推理

从仓库根目录执行。先按首页安装评分器环境并获取官方源码。

```bash
.venv/bin/python scripts/prepare.py --full-json .work/OmniDocBench.json
.venv/bin/python scripts/holdout.py .work/OmniDocBench.json
.venv/bin/python scripts/holdout.py .work/OmniDocBench.json --positive

uv venv --python 3.12 .venv-mlx
uv pip install --python .venv-mlx/bin/python -r environment/mineru-macos-py312.txt
.venv-mlx/bin/hf download opendatalab/MinerU2.5-2509-1.2B \
  --revision 1aa090b41282e64fadd79c10572221f91ec21924 --local-dir .work/mineru
HF_HUB_OFFLINE=1 .venv-mlx/bin/python scripts/infer.py .work/mineru
HF_HUB_OFFLINE=1 .venv-mlx/bin/python scripts/infer.py .work/mineru --holdout
HF_HUB_OFFLINE=1 .venv-mlx/bin/python scripts/infer.py .work/mineru --positive
```

推理保存原始块的内容、类型和坐标，并按顺序拼接为 Markdown。开发组包含 5 页指定样本，补充验证包含 3 页按固定哈希抽取的样本和 2 页含跨栏标注的正例。

## 评分与回归

```bash
EVAL_PYTHON="$(pwd)/.venv/bin/python" bash scripts/replay.sh .work/omnidocbench
.venv/bin/python experiments/incremental/run.py .work/omnidocbench .work/timing
.venv/bin/python experiments/incremental/branches.py .work/omnidocbench .work/branches

git -C .work/omnidocbench worktree add --detach "$(pwd)/.work/scorer-patched" HEAD
git -C .work/scorer-patched apply "$(pwd)/patches/simple_match_both_fixes.patch"
.venv/bin/python experiments/incremental/table_swap.py \
  .work/omnidocbench .work/scorer-patched .work/table-order
```

`replay.sh` 保存逐块匹配、逐页指标和配置。生成的 `demo.html` 可在本地打开，对照原图、块序列和 MinerU 输出。前三组分支使用同一套评分逻辑。表格位置实验同时使用官方原版和应用补丁的工作副本。

## 复核发现

- 在样本 190 上，单纯拆段的文本与顺序分均一致。交换左右栏边界的两条参考文献后，顺序误差从 0 升至 0.13333，文字误差为 0.00164。先交换再拆段保留了相同的错序惩罚。[分支数据](../benchmarks/branches.json)
- 在样本 180 上，两段跨栏文字都出现在模型输出，但标注合并为一个段落。把输出中已有的两段拼接后，文本页误差从 0.04416 降至 0.00161。这个操作使用人工标注定位，属于匹配诊断。候选提示器在补抽的两张正例中命中一张，另一张的逗号结尾触发漏报。[样本结果与续段审计](../benchmarks/document-results.json)
- 顺序编辑距离为 0 的样本，应结合参评块数看。样本 166 有 105 个可比较块对，样本 201 只有一个参评块，没有可比较的块对。项目额外记录了匹配覆盖、逆序块对和缺块编号。[逐页分数](../benchmarks/document-results.json)
- 计时仅覆盖固定配置下的文本和阅读顺序评测。表格内容编辑距离用于验证表格位置修复。此项目样本规模不足以估计对全量榜单的影响。[表格位置实验](../benchmarks/table-order.json) · [两轮耗时](../benchmarks/incremental.json)
