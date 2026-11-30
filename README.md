# OmniDocBench Demo

一个用于**文档解析评测回归测试**的独立 Demo。项目以 MinerU2.5 的逐页 Markdown 为输入，用 OmniDocBench 验证文本和阅读顺序，再对预测结果做单项改动，检查评分器是否能容忍无害的分段变化、检测错序和漏段。

## 优化算法

**按页增量复评。** 对每页的人工标注、Markdown 原始字节、评分配置、代码提交和运行环境计算指纹。再次提交时，只将指纹变化的页面交给官方评分器。最后将缓存分数和新分数按页合并，重新计算文本和阅读顺序的页均编辑距离。实验同时执行全量重跑，逐页校验两种路径的分数。缓存实现见 [run.py](experiments/incremental/run.py)。

**成对回归测试。** 从同一份真实预测生成拆段、换序、删段、换序后再拆段四个分支。每种改动预先定义文本误差和阅读顺序误差应有的变化。两个指标一起检查，能区分真正的阅读顺序回归和排版差异。分支实现见 [branches.py](experiments/incremental/branches.py)。

## 实验结果

| 实验 | 原版或全量 | 优化后 |
|---|---:|---:|
| 正确位置的表格，阅读顺序误差 ↓ | 0.10 | **0.00** |
| 同一张表格移到九个块之后，阅读顺序误差 | 0.10 | **0.20** |
| 五页仅改一页，两轮平均复评时间 ↓ | 43.61 秒 | **1.29 秒** |
| 基线和四个测试分支需要计算的页次 ↓ | 25 | **9** |

表格用例中，官方评分器保留了内容匹配，却把候选索引 `0` 对应的 Markdown 位置记成了空。本地补丁恢复该位置后，两种输入得到不同的顺序分，文本和表格内容误差前后一致。[表格对照](benchmarks/table-order.json) · [评分器补丁](patches/simple_match_both_fixes.patch)

计时使用 Apple M6、单匹配进程和五页固定样本。两个回合交换全量复评与增量复评的执行先后。已预热、仅修改一张评分较快的页面时，增量路径耗时减少约 **97%**，两项指标的逐页分数均与全量重跑一致。冷启动需要先评分全部页面，实际节省取决于改动范围和各页耗时。[计时记录](benchmarks/incremental.json) · [分支结果](benchmarks/branches.json)

## 快速复跑

准备 Bash、Git、Python 3.10 和 [uv](https://docs.astral.sh/uv/)。下面的实验自动生成五张合成标注页及对应 Markdown。需要下载官方评分器和 Python 依赖，运行不需要下载论文数据、配置 GPU 或调用模型。当前锁定环境在 macOS arm64 上验证。

```bash
git clone https://github.com/SocrAItes/omnidocbench-demo.git
cd omnidocbench-demo
mkdir -p .work
bash scripts/fetch_upstream.sh .work/omnidocbench
uv venv --python 3.10 .venv
uv pip install --python .venv/bin/python -r environment/scorer-py310.txt
.venv/bin/python experiments/incremental/synthetic_demo.py .work/omnidocbench .work/synthetic
```

结果写入 `.work/synthetic/comparison.json`。合成样例会验证三件事：原版无法区分表格位置、修复版能检出移位、增量与全量结果一致。合成页面较轻，本步骤用于核对正确性。重复运行时选择新的输出目录。[合成样例的验证结果](benchmarks/synthetic.json)

完整真实样本复现、版本说明、适用范围和结果目录见 [实验文档](docs/experiments.md)。[OmniDocBench 原论文](https://arxiv.org/abs/2412.07626) · [官方评测器](https://github.com/opendatalab/OmniDocBench) · [官方数据集及使用条款](https://huggingface.co/datasets/opendatalab/OmniDocBench)
