# EDUagent · 教育行业助手

更新日期：2026-11-17。EDUagent 面向教材问答、教育政策、教育数字化和智慧校园研究，提供本地知识库、网络深度研究、会话历史、教育资讯及数据库问数。

## 文档入口

- [启动与功能操作手册](启动与功能操作手册.md)：安装、配置、页面操作、排错与备份。
- [目录结构说明](目录结构说明.md)：模块分工与调用链。
- [架构与功能说明](docs/架构与功能说明.md)：当前运行契约及能力边界。
- [实验与复现指南](docs/comp5511/03-实验与复现指南.md)：检查命令、当前结果和评价方法。
- [文档与数据维护](docs/文档与数据维护.md)：资料、索引与运行数据管理。
- [独立教材处理管道](EDU_Agent/DATA_PIPELINE.md)：MinerU 的单独运行方式。

## 当前功能

| 入口 | 行为 |
|---|---|
| 普通聊天 | 不选搜索模式，通过 DeepSeek 回答并读取同一会话上下文 |
| 仅本地知识库 | 选择自己的知识库，依据已完成入库的文档直接回答，提供原文切片引用 |
| 网络深度研究 | 勾选网络，执行规划、检索、分析、图表、写作和审查 |
| 全部搜索 | 网络与本地同时勾选，V2 研究结合所选文档与网络资料 |
| 对话历史 | 保存问答；完成的 V2 研究保存搜索、图谱、图表、章节和报告快照 |
| 知识库 | 创建、改名、上传和切片浏览，集合关联独立于显示名称 |
| 数据库 | 浏览表及自然语言问数；教育样例为明确标注的虚构数据 |
| 教育资讯与采购 | 查看资讯、招投标信息并按配置采集 |
| 长期记忆 | `/memory` 页面与接口可用；侧栏提示“暂未开放”，自动保存/召回未完整接通 |

回答支持 Markdown 表格、宽表格滚动与切片来源跳转。网页知识库使用 DocMind 解析；聊天附件主要读取文本，PDF/Word/图片的“就绪”状态不等于正文已解析。

## 配置

前端使用 React 19、TypeScript、Vite、Ant Design、Valtio 和 ECharts；后端使用 FastAPI、SQLAlchemy、PostgreSQL、Redis、Milvus。文本模型入口为 `backend/app/config/llm_config.py`。

将 `backend/.env.example` 复制为本地 `backend/.env`，填写自己的配置：

```dotenv
DEEPSEEK_API_KEY=自己的DeepSeek密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_THINKING=disabled
DASHSCOPE_API_KEY=自己的向量服务密钥
EMBEDDING_MODEL=text-embedding-v4
DOCMIND_ACCESS_KEY_ID=自己的DocMind访问密钥ID
DOCMIND_ACCESS_KEY_SECRET=自己的DocMind访问密钥Secret
BOCHA_API_KEY=自己的博查密钥
```

`deepseek-flash` 是当前代码与模板默认值，实际可调用模型以服务端及账号支持范围为准。文本生成共用 `DEEPSEEK_MODEL`，修改后重启后端。Embedding、重排、DocMind、博查使用独立凭据，不能以 DeepSeek 密钥替代。Milvus 默认向量维度为 1024；更换 embedding 模型需核对维度并重新索引。本地 `.env` 不提交到 Git。

## 快速启动

准备 Docker Desktop、Python 3.11 环境、Node.js 22/npm。后端存在两份依赖清单，尚无统一锁文件；首次安装见[操作手册](启动与功能操作手册.md#installation)。已配置环境使用三个终端，每个终端从项目根目录开始：

```bash
# 终端一
docker compose up -d
docker compose ps
```

```bash
# 终端二
conda activate eduagent
cd backend
python app/app_main.py
```

```bash
# 终端三
cd frontend
npm ci --legacy-peer-deps --ignore-scripts  # 首次安装或锁文件变化时
npm run dev
```

Conda 不提供 npm，前端需单独安装 Node。Apple Silicon Homebrew 的 Node 22 若未在 PATH，可使用 `export PATH="/opt/homebrew/opt/node@22/bin:$PATH"`。启动后端时会初始化资讯调度，可能尝试联网采集。

| 服务 | 默认地址 |
|---|---|
| 网站 | http://localhost:5184 |
| 后端检查 / 接口文档 | http://localhost:8100/hello 、http://localhost:8100/docs |
| PostgreSQL | localhost:15432，数据库 `eduagent` |
| Redis | localhost:16379 |
| Milvus | localhost:29530，健康端口 19091 |
| MinIO | 对象接口 19000，控制台 19001 |
| Elasticsearch | localhost:11200，部分全文检索路径使用 |

前端端口由 `VITE_PORT` 覆盖；API 前缀默认 `/api`，代理到 8100 并移除前缀。后端端口由 `APP_PORT` 控制。中间件统一使用根 `docker-compose.yml`。首次运行需注册账号、上传文档，演示数据需显式初始化。

## 检查与边界

```bash
# 根目录、已安装后端依赖的环境
python -m unittest discover -s backend/tests -v
# 前端目录
cd frontend
npm run build
```

2026-11-17：后端 65 项测试通过、前端构建通过；完整 TypeScript 检查仍有错误，独立教材管道 5 项测试中有 1 项失败。详见[实验指南](docs/comp5511/03-实验与复现指南.md)。构建通过不等于外部服务和模型效果通过验收。

停止接收后后台研究仍可能继续；检查点与历史快照不等于可靠的精确续跑。知识库删除尚不能保证同步清理全部向量；独立教材管道不自动入网页知识库。

保留源码版权声明，按相应许可使用第三方模型、框架和资料。课程交付如实记录实现、数据来源、评价及 AI 辅助范围，不将演示数据或模型自评分当作真实统计及效果证明。
