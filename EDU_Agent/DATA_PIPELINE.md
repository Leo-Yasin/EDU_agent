# 独立教材数据处理管道

更新日期：2026-11-17。该工具与网页 DocMind 上传链路独立，输出不会自动进入网页知识库。需要 Python 3.10+、可执行的 `mineru-kit` 及 Basic ONNX 模型；安装本包不会自动准备全部解析模型。

## macOS / Linux

从仓库根目录开始：

```bash
cd EDU_Agent
command -v mineru-kit
mineru-kit models verify --tier basic --small-backend onnx
PYTHONPATH=src python -m edu_agent.data_pipeline.mineru_extractor \
  --input "doc/教材/Chinese(fifth_1).pdf" \
  --output "data/processed/chinese_fifth_1" \
  --document-id chinese_fifth_1 \
  --subject 语文 --grade 5 --semester 1 --edition 人教版
```

## Windows PowerShell

```powershell
Set-Location EDU_Agent
$env:PYTHONPATH = "$PWD\src"
python -m edu_agent.data_pipeline.mineru_extractor `
  --input "doc/教材/Chinese(fifth_1).pdf" `
  --output "data/processed/chinese_fifth_1" `
  --document-id chinese_fifth_1 `
  --subject "语文" --grade 5 --semester 1 --edition "人教版"
```

如果已在子项目目录，不要重复执行进入目录命令。也可在该目录 `python -m pip install -e .` 后使用 `edu-mineru`。

## 配置和输出

使用 `--mineru-kit /实际路径/mineru-kit` 或 `MINERU_KIT_PATH` 指定解析器。代码检查显式路径、环境变量、PATH 和子项目 `.mineru` 环境。不要把 Windows 的 `.exe` 路径套用于 macOS。

当前配置使用 `basic` 与默认 `auto` OCR，哈希和配置相同时可复用 ZIP；`--overwrite` 重新解析；`--skip-model-check` 仅跳过检查，不安装缺失模型。运行 `PYTHONPATH=src python -m edu_agent.data_pipeline.mineru_extractor --help` 查看全部选项。

```text
data/processed/chinese_fifth_1/
├── intermediate/
│   ├── mineru/                 # ZIP、日志与解析元数据
│   └── mineru_extracted/       # 解压结果
├── processed/
│   ├── page_text_raw/
│   ├── page_text_clean/
│   ├── document.clean.txt
│   ├── document.pages.jsonl
│   └── quality_report.json
└── manifest.json
```

下游索引读取分页 JSONL 后继续切块、向量化和入库；保留原件及页码元数据。检查去拼音是否误删英文或中文，不能只看输出文件存在。

## Python 调用

在已安装本包或设置 `PYTHONPATH=src` 的环境中，从子项目目录执行：

```python
from pathlib import Path
from edu_agent.data_pipeline import MinerUPipelineConfig, process_pdf

result = process_pdf(
    input_pdf=Path('doc/教材/Chinese(fifth_1).pdf'),
    output_dir=Path('data/processed/chinese_fifth_1'),
    config=MinerUPipelineConfig(),
    document_id='chinese_fifth_1',
    metadata={'subject': '语文', 'grade': 5, 'semester': 1, 'edition': '人教版'},
)
```

## 检查

```bash
# 在 EDU_Agent 目录，不加载完整 MinerU 模型
PYTHONPATH=src python -m unittest discover -s tests -v
```

2026-11-17：5 项中 4 项通过，一项拼音清洗断言失败，见[实验指南](../docs/comp5511/03-实验与复现指南.md)。notebook 和保存指标是具体实验产物，重跑前核对输入和路径，不将其自动视为当前环境的模型表现。
