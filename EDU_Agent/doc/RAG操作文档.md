# 当前文件夹资料 RAG 操作手册

## 1 文档目的

本文用于指导在当前 `doc` 文件夹上建设一个可追溯的本地 RAG 系统。目标不是简单把文件上传给大模型，而是建立一条可重复执行的数据流水线：解析原始文件、清洗和切分内容、建立检索索引、召回证据、生成带来源的回答，并通过测试集持续验证效果。

首版建议优先保证以下三点：

1. 回答只能依据本文件夹资料，不确定时明确说明“资料中未找到”。
2. 每条回答必须返回文件名、PDF 页码或 DOCX 记录标识，便于人工核验。
3. 原始文件保持只读，派生数据、索引和日志放在独立目录，可随时删除并重建。

## 2 当前资料盘点

截至 2026 年 9 月 20 日，当前文件夹包含 3 个可纳入知识库的文件：

| 文件 | 类型 | 大小 | 检查结果 | 建议解析方式 |
|---|---:|---:|---|---|
| `教材/Chinese(fifth_1).pdf` | PDF | 约 16.9 MB | 131 页；绝大多数页面具有可用文本层，仅 1 页文本少于 50 字符 | PyMuPDF 按页、文本块提取，低文本页触发 OCR |
| `教材/Maths(ninth_2).pdf` | PDF | 约 8.7 MB | 122 页；绝大多数页面具有可用文本层，仅 2 页文本少于 50 字符 | PyMuPDF 按页、文本块提取，低文本页触发 OCR；保留公式和题号上下文 |
| `教育部官网信息/2026年度教育部大中小学课程教材研究项目.docx` | DOCX | 约 37.8 KB | 约 4750 字符；4 个普通段落、1 个主表格 | `python-docx` 同时读取段落与表格；每个项目记录单独建块 |

结论：首版不需要对两本 PDF 全量 OCR。应先读取原生文本，只对空页、乱码页或文本过少的页面进行 OCR。DOCX 的核心内容位于表格内，只处理 `document.paragraphs` 会漏掉项目名单。

## 3 推荐技术路线

### 3.1 首版组件

| 环节 | 推荐组件 | 选择理由 |
|---|---|---|
| PDF 解析 | PyMuPDF | 可按页、文本块和坐标提取，便于保留页码、阅读顺序和版面元数据 |
| DOCX 解析 | python-docx | 可读取段落、表格、行和单元格，适合当前项目名单 |
| OCR 兜底 | PaddleOCR 或 Tesseract `chi_sim` | 仅处理低文本页，避免全量 OCR 带来的耗时和错误 |
| 中文分词 | jieba | 用于 BM25 关键词检索；必须加入教材、课程、项目批准号等领域词 |
| 稠密向量 | `BAAI/bge-m3` | 支持中文和多语言检索；可在本地运行，资料无需上传给嵌入服务 |
| 向量库 | Qdrant Local | 当前语料较小，可磁盘持久化且无需单独启动服务；以后可迁移到 Qdrant Server |
| 关键词检索 | BM25 | 对批准号、章节名、课文名、数学术语和人名等精确词更可靠 |
| 融合排序 | RRF | 合并稠密检索与 BM25 排名，不直接混加不同量纲的原始分数 |
| 可选重排 | `BAAI/bge-reranker-v2-m3` | 对融合后的前 20 条候选做二次排序，提高前 5 条证据相关性 |
| 回答模型 | 可配置的本地或云端 LLM | 检索层与生成层解耦，后续可按隐私、成本和速度切换 |
| 演示界面 | Streamlit | 适合快速完成本地问答、来源展示和反馈收集 |

当前只有 3 个文件，不建议首版引入复杂 Agent、知识图谱或分布式服务。先完成稳定的解析、混合检索、引用和评估，再根据失败案例升级。

### 3.2 总体流程

```text
原始 PDF 和 DOCX
        |
        v
文件发现与哈希去重
        |
        v
按格式解析 + 低文本页 OCR
        |
        v
规范化文档 JSONL
        |
        v
结构感知切分 + 元数据补全
        |
        +-------------------+
        |                   |
        v                   v
 BGE-M3 稠密向量       jieba + BM25
        |                   |
        +--------+----------+
                 v
              RRF 融合
                 |
                 v
          可选 Cross-Encoder 重排
                 |
                 v
       Top-K 证据 + 严格回答提示词
                 |
                 v
      答案 + 文件名 + 页码或记录编号
```

## 4 建议目录结构

不要修改或移动现有资料。后续实现代码时，在当前目录新增以下结构：

```text
doc/
├─ 教材/
├─ 教育部官网信息/
├─ RAG操作文档.md
└─ rag/
   ├─ README.md
   ├─ requirements.txt
   ├─ .env.example
   ├─ config.yaml
   ├─ src/
   │  ├─ discover.py
   │  ├─ parse_pdf.py
   │  ├─ parse_docx.py
   │  ├─ normalize.py
   │  ├─ chunk.py
   │  ├─ index.py
   │  ├─ retrieve.py
   │  ├─ answer.py
   │  └─ app.py
   ├─ data/
   │  ├─ parsed/
   │  │  └─ documents.jsonl
   │  ├─ chunks/
   │  │  └─ chunks.jsonl
   │  ├─ qdrant/
   │  ├─ bm25/
   │  └─ manifest.json
   ├─ eval/
   │  ├─ questions.jsonl
   │  └─ results/
   └─ logs/
```

`data/parsed`、`data/chunks`、索引目录和日志都是可重建数据，不应与原始资料混放，也不应作为人工编辑的权威来源。

## 5 环境准备

以下命令以 Windows PowerShell 为例，在当前 `doc` 文件夹执行。

```powershell
mkdir rag
cd rag
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

首版依赖建议写入 `requirements.txt`，安装时固定经过验证的版本，不要在生产环境长期使用无版本上限的依赖。

```text
pymupdf
python-docx
sentence-transformers
qdrant-client
rank-bm25
jieba
numpy
pyyaml
python-dotenv
tqdm
streamlit
```

安装：

```powershell
python -m pip install -r requirements.txt
```

如启用 OCR，再单独安装 PaddleOCR，或安装 Tesseract 并准备 `chi_sim` 中文语言包。OCR 应设计成可选依赖，不能因为本机未安装 OCR 而阻塞已有文本层页面的入库。

模型首次运行通常需要联网下载。若运行环境不能联网，应提前下载模型到本地目录，并在配置中填写本地模型路径。

## 6 配置建议

`config.yaml` 可采用以下初始配置：

```yaml
source_root: ".."
include_extensions: [".pdf", ".docx"]
exclude_dirs: ["rag/data", "rag/logs", ".venv"]

parsing:
  pdf_engine: "pymupdf"
  sort_by_position: true
  ocr_enabled: false
  ocr_language: "chi_sim"
  ocr_trigger_chars: 50

chunking:
  textbook_target_chars: 600
  textbook_max_chars: 900
  overlap_chars: 100
  keep_heading_with_body: true
  docx_table_mode: "one_record_per_chunk"

embedding:
  model: "BAAI/bge-m3"
  normalize_embeddings: true
  batch_size: 16

retrieval:
  dense_top_k: 20
  sparse_top_k: 20
  fused_top_k: 12
  rerank_enabled: false
  rerank_model: "BAAI/bge-reranker-v2-m3"
  final_top_k: 5
  adjacent_chunk_expansion: 1

vector_store:
  provider: "qdrant_local"
  path: "data/qdrant"
  collection: "edu_documents"

answering:
  max_context_chars: 12000
  require_citations: true
  refuse_without_evidence: true
```

这些参数是起点，不是最终答案。调整参数必须以评估集结果为依据。

## 7 数据解析

### 7.1 文件发现与版本控制

扫描 `source_root` 下的 `.pdf` 和 `.docx`，跳过 `rag/data`、日志和虚拟环境。每个文件至少记录：

```json
{
  "source_id": "sha256:...",
  "relative_path": "教材/Chinese(fifth_1).pdf",
  "file_name": "Chinese(fifth_1).pdf",
  "extension": ".pdf",
  "size": 16916249,
  "modified_at": "...",
  "sha256": "...",
  "parser_version": "1"
}
```

使用 SHA-256 判断文件是否改变。文件未改变且解析配置未改变时跳过；文件改变时删除该 `source_id` 的旧块并重新入库，避免重复内容。

### 7.2 PDF 解析规则

建议使用 `page.get_text("blocks", sort=True)`，按页保存文本块和坐标。不要一开始把整本教材合成一个字符串，否则会丢失页码和局部结构。

每页执行以下检查：

1. 抽取文本并去除首尾空白。
2. 若有效字符少于 50，或出现明显乱码比例过高，则标记为 `needs_ocr`。
3. 如 OCR 可用，渲染该页并执行中文 OCR；否则保留页级告警，不能静默丢页。
4. 保留原始页码 `page_number`，从 1 开始，与阅读器显示一致。
5. 对教材中重复的页眉、页脚、书名和页码做频次检测；只删除跨多页重复且位于页边缘的内容。
6. 数学教材不要删除题号、公式附近文字、例题和小结标题。公式抽取不完整时，保留页码并在元数据中标记 `has_formula=true`，后续可升级为版面或多模态解析。

当前两本 PDF 的原生文本抽样可正确还原中文，说明可以先走直接抽取路线。但仍需在第一次正式入库后随机核对每本至少 10 页，尤其检查目录、双栏页面、公式页和图片说明。

### 7.3 DOCX 解析规则

必须同时遍历段落和表格。当前项目名单建议把表头映射成结构化字段：

```json
{
  "序号": "1",
  "项目批准号": "26AG0001",
  "项目类型": "重大项目",
  "项目名称": "习近平总书记关于哲学社会科学的重要论述有机融入教材的数据库建设研究",
  "负责人": "汤志伟",
  "所在单位": "电子科技大学"
}
```

每一行项目记录形成一个独立知识块，同时生成便于语义检索的自然语言文本：

```text
项目批准号：26AG0001。项目类型：重大项目。项目名称：……。负责人：汤志伟。所在单位：电子科技大学。
```

如果表格跨页重复表头，应识别并跳过重复表头，不能把表头当作项目记录。对单元格内换行做规范化，但不要误删单位名称中的有效内容。

## 8 文本规范化与切分

### 8.1 通用清洗

只做可逆、保守的清洗：

- 统一 `\r\n` 和多余空白。
- 合并 PDF 行尾造成的错误断行，但保留标题、列表、题号和自然段边界。
- 统一全角空格和异常连续空格。
- 保留中文标点、数学符号、批准号、章节号、姓名和机构名称。
- 不做繁简转换，不擅自改写原文，不让大模型“润色”入库内容。
- 同时保存 `raw_text` 与 `clean_text`，便于问题追踪。

### 8.2 教材切分

教材采用“结构边界优先、字符数兜底”的切分方式：

1. 先识别章、节、单元、课文、例题、练习、小结等标题。
2. 在自然段、题目或小节边界切分，目标约 600 个中文字符，最大约 900 个字符。
3. 相邻块重叠约 100 字符，避免答案跨块丢失。
4. 标题复制到其下每个子块的 `section_path`，使单独召回的块仍有上下文。
5. 块不能跨文件；原则上不跨大章节。跨页内容可以合并，但必须记录 `page_start` 和 `page_end`。
6. 表格、例题和题干与答案不要机械拆开。过长时按题号或行切分。

### 8.3 项目名单切分

项目名单不按字符数切分，固定一条项目记录一个块。这样可以准确回答：

- 某批准号对应什么项目；
- 某负责人或单位承担哪些项目；
- “重大项目”有哪些；
- 与人工智能、数字教材相关的项目有哪些。

### 8.4 块数据结构

建议每个块保存为一行 JSONL：

```json
{
  "chunk_id": "稳定哈希",
  "source_id": "文件哈希",
  "relative_path": "教材/Maths(ninth_2).pdf",
  "file_name": "Maths(ninth_2).pdf",
  "document_type": "textbook_pdf",
  "subject": "数学",
  "grade": "九年级",
  "volume": "下册",
  "section_path": ["第二十八章", "28.1 锐角三角函数"],
  "page_start": 61,
  "page_end": 62,
  "record_id": null,
  "text": "...",
  "char_count": 642,
  "has_formula": true,
  "parser_version": "1",
  "chunker_version": "1"
}
```

`chunk_id` 应由 `source_id + 页码或记录号 + 块序号 + clean_text` 计算稳定哈希，保证重复运行结果可比较。

## 9 建立索引

### 9.1 稠密向量索引

用同一个嵌入模型分别编码文档块和查询。该场景属于“短问题检索较长段落”的非对称语义检索；若所用模型支持专用接口，应分别调用 `encode_document` 和 `encode_query`。

向量入 Qdrant 时，payload 至少包含：

- `chunk_id`
- `relative_path`
- `document_type`
- `subject`
- `grade`
- `section_path`
- `page_start` 和 `page_end`
- `record_id` 或 `项目批准号`
- `text`

当前语料规模很小，可使用 `QdrantClient(path="data/qdrant")` 的本地持久化方式。需要多人并发或服务化时，再迁移到 Docker 或服务器部署，调用接口基本不变。

### 9.2 BM25 索引

对每个块的 `text` 使用 jieba 分词并建立 BM25。增加用户词典，至少涵盖：

- 教材、课程、课文、单元、章节名称；
- 人名、学校、出版社；
- 项目批准号，如 `26AG0001`；
- 数学术语，如锐角三角函数、投影、三视图；
- 可能被错误切开的固定短语。

查询批准号、人名、原句、题号时，关键词检索通常比纯向量更稳定。

### 9.3 混合召回与重排

推荐初始流程：

1. 稠密向量召回前 20 条。
2. BM25 召回前 20 条。
3. 使用 RRF 合并为前 12 条。
4. 可选：用 reranker 对 12 条重排，保留前 5 条。
5. 对入选块补充同章节的前后各 1 块，但应受上下文总长度限制。
6. 对完全重复或高度重叠的块去重。

没有评估集时不要凭感觉调整稠密与关键词权重。RRF 是安全起点；建立评估集后再比较纯稠密、纯 BM25、RRF 和重排方案。

## 10 问答生成

### 10.1 回答提示词

系统提示词建议包含以下约束：

```text
你是教育资料问答助手。只能依据“检索证据”回答。

规则：
1. 不使用证据之外的事实补全答案。
2. 证据不足时明确回答“当前资料中未找到足够依据”。
3. 每个关键结论后标注来源，格式为 [文件名，第 X 页]；DOCX 表格记录使用 [文件名，项目批准号]。
4. 多份证据冲突时分别陈述，不自行判定未被资料支持的结论。
5. 保留项目名称、负责人、单位、批准号、章节名和数学术语的原始写法。
6. 不把目录页当成正文证据；若只有目录证据，应说明只能确认目录信息。
```

上下文中的每个块用明确边界包裹：

```text
<evidence id="E1" source="Maths(ninth_2).pdf" pages="61-62">
……原文……
</evidence>
```

### 10.2 引用规则

- PDF 引用显示文件名与真实页码，例如 `[Maths(ninth_2).pdf，第 61 页]`。
- DOCX 项目记录显示文件名与批准号，例如 `[2026年度教育部大中小学课程教材研究项目.docx，26AG0001]`。
- 回答末尾可列“证据来源”，但关键结论处仍应就近引用。
- 前端应允许展开原文片段，后续可增加“打开文件并定位到页”的功能。

### 10.3 防止幻觉

除提示词外，程序层还应做以下控制：

- 无召回结果或最高相关性低于经评估确定的阈值时，不调用回答模型，直接返回未找到。
- 让模型输出结构化引用 ID，程序检查引用 ID 是否真实存在于本次证据集合。
- 引用不存在、批准号不匹配或页码越界时，将回答标记为失败。
- 不把聊天历史直接混入知识证据；历史只用于改写当前问题。

## 11 执行命令约定

实现代码后，建议统一成以下命令，方便重复操作：

```powershell
# 1. 扫描和解析
python -m src.discover --config config.yaml
python -m src.parse --config config.yaml

# 2. 切分和质量检查
python -m src.chunk --config config.yaml
python -m src.validate_chunks --config config.yaml

# 3. 建立或增量更新索引
python -m src.index --config config.yaml

# 4. 命令行检索检查，不生成答案
python -m src.retrieve "人工智能通识教育课程教材建设有哪些项目"

# 5. 命令行问答
python -m src.answer "锐角三角函数这一章包含哪些内容"

# 6. 启动本地界面
streamlit run src/app.py

# 7. 运行评估
python -m src.evaluate --questions eval/questions.jsonl
```

首次正式运行前应提供 `--dry-run` 或解析预览模式，只输出预计处理文件和统计信息，不写索引。

## 12 质量验收

### 12.1 入库验收

每次入库后自动生成报告，至少包含：

- 发现、成功、跳过、失败的文件数量；
- 每个 PDF 的总页数、空文本页、OCR 页、乱码告警页；
- DOCX 表格数量、表头、有效记录数和异常行数；
- 总块数、平均字符数、过短块和过长块数量；
- 无页码块、无来源块、重复 `chunk_id` 数量；
- 索引点数是否与有效块数一致。

硬性要求：所有块必须有 `chunk_id`、`source_id`、`relative_path` 和 `text`；PDF 块必须有合法页码；项目记录必须有批准号或明确的记录标识。

### 12.2 检索评估集

先人工编写 30 至 50 个问题，覆盖四类：

1. 精确查询：批准号、负责人、单位、章节、课文名。
2. 语义查询：不用原文措辞描述同一概念。
3. 跨块查询：答案需要相邻段落或多个记录。
4. 无答案问题：资料中不存在答案，系统必须拒答。

`eval/questions.jsonl` 示例：

```json
{"id":"q001","question":"26AG0002是什么项目","expected_sources":["26AG0002"],"answerable":true}
{"id":"q002","question":"哪些项目与人工智能教材有关","expected_keywords":["人工智能"],"answerable":true}
{"id":"q003","question":"九年级数学教材中锐角三角函数在哪一章","expected_sources":["Maths(ninth_2).pdf"],"answerable":true}
{"id":"q004","question":"该文件夹说明了2027年的项目经费吗","answerable":false}
```

### 12.3 指标

首版建议跟踪：

- `Recall@5`：正确证据是否出现在前 5 条；目标不低于 85%。
- `MRR@10`：第一条正确证据排名。
- 引用准确率：引用是否确实支持该结论；目标 100%。
- 无答案拒答准确率：无答案问题是否拒答；目标不低于 95%。
- 解析覆盖率：应解析页和记录是否进入规范化数据；目标 100%，异常必须有日志。
- 人工忠实度评分：答案是否完全由证据支持。

先优化检索召回，再优化生成措辞。若正确证据没有进入 Top-K，更换回答模型通常解决不了问题。

## 13 增量更新与运维

### 13.1 更新流程

每次运行扫描全部源文件，比较文件哈希：

- 新增文件：解析、切分并新增索引。
- 内容变更：删除旧 `source_id` 下的块，再写入新版。
- 文件删除：默认只在报告中标记；使用显式 `--prune` 才删除对应索引，防止误删。
- 配置或模型变化：更新 `parser_version`、`chunker_version`、`embedding_model`；嵌入模型变化时必须重建整个向量集合。

### 13.2 日志与可复现性

每次运行记录：时间、Git 提交号或代码版本、配置快照、依赖版本、模型名、输入文件哈希、块数量、索引数量、异常和耗时。

不要在日志中记录 API Key。密钥只放 `.env`，并将 `.env`、模型缓存、索引和原始资料的权限按实际数据敏感性配置。

### 13.3 备份

必须备份原始资料和评估集。解析结果和索引原则上可重建，但在模型或依赖可能变化时，建议同时保留 `manifest.json`、`config.yaml`、`requirements` 锁定文件和评估结果。

## 14 常见问题与处理

| 问题 | 常见原因 | 处理方式 |
|---|---|---|
| PDF 中文乱码 | 字体缺少 Unicode 映射 | 对该页启用 OCR；不要把乱码写入索引 |
| 回答只找到目录 | 目录词频高且与正文重复 | 标记目录页、检索后降权或排除；保留正文块 |
| 项目名单缺记录 | 只读取了普通段落 | 遍历表格行和单元格，按表头映射字段 |
| 批准号查不到 | 分词拆分或纯向量检索 | 批准号正则规范化，使用 BM25/精确过滤 |
| 数学公式丢失 | 普通文本解析无法表达公式 | 标记公式页；先依赖周边文本，必要时升级到版面或多模态解析 |
| 答案引用错误 | 模型自由生成页码 | 页码由程序从块元数据注入，模型只选择证据 ID |
| 重复回答 | 块重叠过大或多次入库 | 稳定哈希去重，更新前按 `source_id` 清理旧块 |
| 召回内容太碎 | 固定长度切分破坏语义 | 按章节、自然段、题号切分，并扩展相邻块 |
| 模型下载失败 | 网络受限或代理问题 | 预下载到本地并配置本地路径，记录模型文件校验信息 |
| 本地运行慢 | 模型过大或无 GPU | 降低 batch size；先禁用 reranker；选择更小的中文嵌入模型做基线 |

## 15 实施顺序

建议分四个里程碑推进：

### 里程碑一 可检索数据

- 完成 PDF、DOCX 解析和 `documents.jsonl`。
- 完成结构化切分和 `chunks.jsonl`。
- 输出入库质量报告并人工抽查。

验收条件：3 个文件全部覆盖，页码和项目记录可追溯，无静默丢页。

### 里程碑二 混合检索

- 建立 BGE-M3/Qdrant 稠密索引。
- 建立 jieba/BM25 索引。
- 完成 RRF 融合和元数据过滤。
- 建立至少 30 个评估问题。

验收条件：`Recall@5` 达到约定目标，精确编号查询稳定命中。

### 里程碑三 带引用问答

- 接入可配置回答模型。
- 强制证据引用和无依据拒答。
- 增加命令行和 Streamlit 页面。

验收条件：引用准确率 100%，无答案测试达到目标。

### 里程碑四 增量更新和发布

- 文件哈希检测、更新、显式清理和运行报告。
- 锁定依赖与模型版本。
- 按部署环境补充访问控制、日志脱敏和备份。

验收条件：重复执行不产生重复块，单个文件替换后只更新对应索引。

## 16 本项目的关键决策

1. 当前 PDF 有文本层，采用直接解析加少量 OCR 兜底，不做全量 OCR。
2. DOCX 主体是表格，按项目行建立结构化记录，不做普通字符切块。
3. 当前语料小，先使用 Qdrant Local，避免不必要的服务运维。
4. 中文资料同时需要语义检索和精确关键词检索，首版采用 BGE-M3、BM25 和 RRF。
5. 页码、章节、批准号等元数据与正文同等重要，必须从解析阶段贯穿到最终引用。
6. 先构建评估集再调参数；不以“看起来能回答几个问题”作为完成标准。

## 17 参考资料

- [PyMuPDF 文本块与阅读顺序说明](https://pymupdf.readthedocs.io/en/latest/app1.html)
- [PyMuPDF 文本提取实践](https://pymupdf.readthedocs.io/en/latest/recipes-text.html)
- [python-docx 表格 API](https://python-docx.readthedocs.io/en/latest/api/table.html)
- [Sentence Transformers 语义检索指南](https://www.sbert.net/examples/sentence_transformer/applications/semantic-search/README.html)
- [BAAI bge-m3 模型说明](https://huggingface.co/BAAI/bge-m3)
- [BAAI bge-reranker-v2-m3 模型说明](https://huggingface.co/BAAI/bge-reranker-v2-m3)
- [Qdrant 本地模式示例](https://qdrant.tech/documentation/frameworks/langchain/#local-mode)
- [Qdrant 混合检索与 RRF](https://qdrant.tech/documentation/search/hybrid-queries/)

