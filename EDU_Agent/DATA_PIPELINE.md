# EDU Agent 教材数据处理管道

## 运行方式

在项目根目录执行：

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m edu_agent.data_pipeline.mineru_extractor `
  --input ".\doc\教材\Chinese(fifth_1).pdf" `
  --output ".\data\processed\chinese_fifth_1" `
  --document-id "chinese_fifth_1" `
  --subject "语文" `
  --grade 5 `
  --semester 1 `
  --edition "人教版"
```

默认调用项目 `.mineru` 虚拟环境中的 `mineru-kit.exe`，使用已经完成对照实验的
`basic + auto OCR` 方案。第一次运行会解析完整 PDF；后续运行在 PDF 哈希和配置一致时
复用 ZIP。需要重新解析时增加 `--overwrite`。

## 输出结构

```text
data/processed/chinese_fifth_1/
├── intermediate/
│   ├── mineru/basic.zip
│   ├── mineru/mineru.log
│   └── mineru_extracted/structured_content.json
├── processed/
│   ├── page_text_raw/
│   ├── page_text_clean/
│   ├── document.clean.txt
│   ├── document.pages.jsonl
│   └── quality_report.json
└── manifest.json
```

RAG 的下一阶段读取 `document.pages.jsonl`，按章节和语义继续切块。不要直接把
MinerU 的 Markdown 或清洗前文本写入向量数据库。

## Python 调用

```python
from pathlib import Path

from edu_agent.data_pipeline import MinerUPipelineConfig, process_pdf

result = process_pdf(
    input_pdf=Path("doc/教材/Chinese(fifth_1).pdf"),
    output_dir=Path("data/processed/chinese_fifth_1"),
    config=MinerUPipelineConfig(),
    document_id="chinese_fifth_1",
    metadata={
        "subject": "语文",
        "grade": 5,
        "semester": 1,
        "edition": "人教版",
    },
)
```

## 测试

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m unittest discover -s tests -v
```

单元测试不会加载 MinerU 模型，主要覆盖去拼音、文本块过滤、ZIP 路径安全和 JSONL
生成。`doc/test/test_compared.ipynb` 继续承担 16 页回归评测，`final_test.ipynb` 用于人工
观察完整教材结果。
