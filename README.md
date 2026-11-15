# EDUagent · 教育行业助手

EDUagent 是从原行业信息助手复制出的 COMP5511 课程版本，唯一主题为教育行业。前后端统一使用 `education`，涵盖教育政策、教育数字化、智慧校园、人工智能教育和职业教育研究。

日常使用请阅读 [启动与功能操作手册](docs/启动与功能操作手册.md)：包含 macOS 启动、密钥配置、各页面操作、常见报错和当前功能限制。


## 代码结构

先阅读 [目录结构说明](目录结构说明.md)：包含清理后的目录树、逐文件作用、三条主要调用链和修改功能速查表。
## 版本位置

- 当前开发目录：`F:\POLYU COURSES\Semester1\COMP5511\project\EDUagent`
- 后续源代码改造均在该目录进行。
- 原目录保留为基础版本。复制时跳过 node_modules、.venv、.mineru、缓存、旧 dist 和 tmp；资料、源码、配置、学习文档已保留。
- 原作者版权声明保留。已有 `docs/comp5511`、导学和面经反映改造前的源码阅读快照；本次改造说明以本 README 为准。

## 本次改造

首页只有教育助手入口；侧栏不再提供行业切换。新对话推荐、教育资讯、教育采购、数据库查询示例、普通聊天及研究角色提示均围绕教育主题。旧浏览器行业值会归一到 education；资讯采集、列表和统计也只使用教育分类。历史材料不会被伪装成教育数据。

数据库问数的教育样例明确标注为虚构演示，不能用作真实教育行业统计。知识库、聊天、研究、图表等原有功能继续保留；它们原有的实现局限见学习文档。

## 独立运行配置

为避免误连原项目，复制版使用独立的 Compose 项目、容器、卷、数据库和宿主机端口。复制的本地环境配置已同步连接参数，API 密钥保留在本地配置中，不写入说明。

| 服务 | 复制版地址/名称 |
|---|---|
| 前端 | http://localhost:5184 |
| 后端 | http://localhost:8100 |
| PostgreSQL | localhost:15432，数据库 eduagent |
| Redis | localhost:16379 |
| Milvus | localhost:29530；健康检查 19091 |
| MinIO | 19000 / 控制台 19001 |
| Elasticsearch（可选） | localhost:11200 |

首次启动不会导入原数据库记录；原数据库与向量集合没有迁移或删除。教育知识库需要自行上传；教育教材与原始资料保留在 `EDU_Agent/doc/`。

## DeepSeek 模型配置

所有文本生成（普通/附件聊天、V1/V2 研究、六个研究角色、长期记忆摘要、Text2SQL）统一使用 DeepSeek 官方 OpenAI 兼容接口，配置入口是 `backend/app/config/llm_config.py`。在 `backend/.env` 填写：

```dotenv
DEEPSEEK_API_KEY=填写你自己的DeepSeek官方密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_THINKING=disabled
```

`deepseek-flash` 是 [DeepSeek 官方当前模型名](https://api-docs.deepseek.com/quick_start)，也可将 `DEEPSEEK_MODEL` 改为 `deepseek-v4-pro`，所有文本生成角色会一同切换。思考模式可设为 `enabled`；默认关闭，以配合现有 JSON 输出流程并控制等待时间。`OPENAI_MODEL`、`DASHSCOPE_MODEL`、`OPENAI_BASE_URL` 和 `LLM_BASE_URL` 不再控制文本生成。修改后需重启后端；已有进程不会自动重新加载 `.env`。

向量化与重排是独立配置，不能将 DeepSeek 生成模型名填入 embedding 接口。本次保留原 DashScope `text-embedding-v4`（1024 维）及重排服务，以兼容现有 Milvus 集合：

```dotenv
DASHSCOPE_API_KEY=原有百炼密钥
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v4
```

也可用 `EMBEDDING_API_KEY`、`EMBEDDING_BASE_URL` 单独配置 OpenAI 兼容的向量服务；`RERANK_API_KEY` 单独配置 DashScope 重排密钥。两个密钥留空时仅回退到 `DASHSCOPE_API_KEY`，不会使用 DeepSeek 密钥。不要直接更换已有向量库的 embedding 模型；更换需核对维度并重新建库。若完全停用百炼且未提供其他向量服务，知识库和长期记忆的向量检索将不可用；普通聊天仍可独立使用 DeepSeek。

离线检查（不会调用付费 API）：`python -m unittest discover -s backend/tests -v`。`backend/app/scripts/test_deep_research_v2.py` 是需要有效 DeepSeek/Bocha 配置的在线烟测，需显式执行。

## 启动

在根目录启动中间件：

```powershell
docker compose up -d
```

后端需要单独的 Python 环境和有效模型/搜索配置。项目原有两份 requirements 清单尚需按使用功能核对；本次没有重新安装全部 Python 依赖。

```powershell
Set-Location backend
python app/app_main.py
```

前端：

```powershell
Set-Location frontend
npm ci --legacy-peer-deps --ignore-scripts
npm run dev
```

原锁文件中的 ahooks 3.8.4 peer 声明尚未覆盖 React 19，因此安装使用 `--legacy-peer-deps`；未变更依赖版本。默认前端端口 5184（VITE_PORT 可覆盖）；`/api` 代理到 8100 并移除前缀。后端端口由 APP_PORT 控制。统一使用根目录的 `docker-compose.yml` 启动中间件。

### macOS 提示 command not found: npm

前端需要独立安装 Node.js 和 npm；激活 Python/Conda 环境不会提供 npm。Apple Silicon Mac 可使用已有 Homebrew 安装项目兼容的 Node.js 22：

```bash
brew install node@22
export PATH="/opt/homebrew/opt/node@22/bin:$PATH"
node --version
npm --version
```

将上面的 `export PATH=...` 一行加入 `~/.zshrc`，后续新开的 zsh 终端即可使用。然后在 `frontend` 目录执行 `npm ci --legacy-peer-deps --ignore-scripts` 和 `npm run dev`。

### MinIO 镜像拉取失败

原配置的 `minio/minio:RELEASE.2023-03-20T20-16-18Z` 已无法从 Docker Hub 匿名拉取；旧 Quay 地址也可能返回 401。当前改用 [Milvus 官方 Compose 配置](https://github.com/milvus-io/milvus/blob/master/deployments/docker/standalone/docker-compose.yml) 采用的 `milvusdb/minio:RELEASE.2024-12-18T13-15-44Z`，支持 linux/arm64 和 linux/amd64，并同步使用 `mc ready local` 健康检查。

在项目根目录重试：

```bash
docker compose pull minio
docker compose up -d
docker compose ps
```

同一轮拉取中其他服务显示 `Interrupted` / `No such image`，应先重试拉取，不能据此判断其他仓库也已删除。此修复保留原端口、服务名、访问凭据和数据卷；无需删除数据卷或执行 `docker compose down -v`。

### 后端提示 No module named 'psycopg'

SQLAlchemy 2.1 将 `postgresql://` 的默认驱动改为 psycopg 3，而本项目两份依赖清单安装的是 `psycopg2-binary`。应用主连接与数据库问数默认连接已显式指定 `postgresql+psycopg2://`，无需为此额外安装 psycopg 3。若自行设置 `DATABASE_URL`，也应明确指定驱动。相关行为见 [SQLAlchemy 2.1 迁移说明](https://docs.sqlalchemy.org/en/21/changelog/migration_21.html)。

在已激活的后端 Python 环境中重试 `python app/app_main.py`。可用 `python -c "import psycopg2; print(psycopg2.__version__)"` 检查驱动；若缺失，执行 `python -m pip install 'psycopg2-binary>=2.9.9'`。

教育演示数据需在已配置的复制版数据库中显式初始化：

```powershell
Set-Location backend
python app/scripts/init_industry_data.py
```

`seed_industry_data.py` 是重置演示数据的脚本，请先阅读它的行为。本次改造没有启动外部采集或执行数据库写入。

## 检查

```powershell
python -m unittest discover -s backend/tests -p "test_education*.py"
Set-Location frontend
node scripts/check-education-theme.mjs
npm run build
```

主题改造的离线检查、构建结果和限制记录于 `docs/EDUagent-改造记录.md`。

## 目录清理

已删除旧求职资料、非教育行业 PDF、历史手工测试文件、停用 mock、旧构建、未引用的模板资源和重复解压文件。教育源码、课程学习资料、教材原件、标注/指标、实验 ZIP 和运行依赖均保留。详见 [清理记录](docs/EDUagent-清理记录.md)。
