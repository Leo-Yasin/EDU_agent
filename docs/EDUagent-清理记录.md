# EDUagent 文件清理记录

清理范围仅为当前课程副本。教育助手源码、配置、依赖、教育资料和课程学习文档保留；原项目未改动。

本次删除 396 个文件，合计 72.81 MiB（按文件逻辑大小统计）。

## 已删除项目

| 相对路径 | 文件数 | 字节数 |
|---|---:|---:|
| `career-claim-ledger.json` | 1 | 13668 |
| `output` | 3 | 327114 |
| `data` | 4 | 2856369 |
| `backend\test` | 6 | 6594355 |
| `backend\README.md` | 1 | 2725 |
| `backend\docker-compose-base.yml` | 1 | 2481 |
| `frontend\README.md` | 1 | 822 |
| `frontend\dist` | 5 | 2556028 |
| `frontend\mock` | 3 | 375455 |
| `frontend\public\vite.svg` | 1 | 1497 |
| `frontend\src\assets\logo.png` | 1 | 13568 |
| `frontend\src\assets\react.svg` | 1 | 4126 |
| `frontend\src\assets\chat\avatar.svg` | 1 | 1899 |
| `frontend\src\assets\chat\copy.svg` | 1 | 2107 |
| `frontend\src\assets\chat\edit.svg` | 1 | 964 |
| `frontend\src\assets\chat\filter.svg` | 1 | 1131 |
| `frontend\src\assets\chat\more.svg` | 1 | 1255 |
| `frontend\src\assets\chat\object.svg` | 1 | 1180 |
| `frontend\src\assets\chat\object@active.svg` | 1 | 370 |
| `frontend\src\assets\chat\question.svg` | 1 | 515 |
| `frontend\src\assets\chat\refresh.svg` | 1 | 438 |
| `frontend\src\assets\chat\share.svg` | 1 | 1619 |
| `frontend\src\assets\chat\tip.svg` | 1 | 330 |
| `frontend\src\assets\chat\views.png` | 1 | 425 |
| `frontend\src\assets\component\recorder.svg` | 1 | 847 |
| `frontend\src\assets\layout\career.svg` | 1 | 655 |
| `frontend\src\assets\layout\edit.svg` | 1 | 934 |
| `frontend\src\assets\layout\message.svg` | 1 | 607 |
| `frontend\src\assets\layout\policy.svg` | 1 | 1203 |
| `EDU_Agent\分科目种类RAG.txt` | 1 | 0 |
| `EDU_Agent\doc\.pipeline_fix.patch` | 1 | 1000 |
| `EDU_Agent\doc\.pipeline_module.patch` | 1 | 25684 |
| `EDU_Agent\doc\.pipeline_scaffold.patch` | 1 | 824 |
| `EDU_Agent\doc\.pipeline_tests.patch` | 1 | 7431 |
| `EDU_Agent\doc\test\final_output\basic_raw` | 111 | 21790208 |
| `EDU_Agent\doc\test\outputs\basic` | 11 | 1510558 |
| `EDU_Agent\doc\test\outputs\flash` | 25 | 8243815 |
| `EDU_Agent\doc\test\results\page_text` | 32 | 34738 |
| `EDU_Agent\doc\rag\data\mineru\Chinese(fifth_1)\images` | 163 | 12892042 |
| `EDU_Agent\doc\rag\data\mineru\Chinese(fifth_1)\markdown.md` | 1 | 140441 |
| `EDU_Agent\doc\rag\data\mineru\Chinese(fifth_1)\middle_json.json` | 1 | 576271 |
| `EDU_Agent\doc\rag\data\mineru\Chinese(fifth_1)\model_output.json` | 1 | 17948589 |
| `EDU_Agent\doc\rag\data\mineru\Chinese(fifth_1)\structured_content.json` | 1 | 409913 |

## 保留与恢复说明

- 保留 frontend/node_modules、两份用途不同的 requirements、后端与教育管道测试、Husky 配置，以及所有仍被导入的服务模块。
- 保留教材/教育部原始资料、评测 dataset、notebook、指标、清洗结果和原始 ZIP。删除的教材解压文件已逐文件验证与保留的 ZIP 一致；page_text 与保留的 page_text_clean 一致。
- EDU_Agent/doc/rag/data/mineru/Chinese(fifth_1)/extraction_manifest.json 属于额外元数据，已保留。
- 若要复查实验原始解压文件，可从各目录中保留的 ZIP 重新解压。frontend/dist 通过 npm run build 重建，本次验证时构建到外部临时目录，以保持项目内没有旧产物。
- 旧 backend/README、frontend/README 与备用 compose 已删除，启动方式统一见根 README；默认 Vite 图标引用同步清除。
- 求职材料和非教育行业 PDF 在原项目中有相同副本，本次只删除课程目录中的副本。
- 课程 docs/comp5511 是改造前学习快照；保留其历史索引，不将它视为当前教育版文件清单。
- 教材实验 notebook 是历史实验资产，部分路径仍指向原项目；运行前应确认输入/输出路径指向课程副本。本次未执行 notebook。

## 清理后验证（2026-10-19）

| 检查 | 结果 |
|---|---|
| 后端教育主题测试 | 8 项通过 |
| 前端教育主题脚本 | 通过 |
| 根 Compose 配置解析 | 通过，未启动容器 |
| 前端生产构建 | 通过，输出在项目外的验证目录；EDUagent 内未重新生成 dist |
| 教材管道测试 | 4 项通过、1 项既有失败，详见下文 |

教材管道失败用例为 `PinyinCleaningTests.test_removes_standalone_and_inline_pinyin`：测试期望首句“我们的新花生。”，实际清洗结果保留了原中文“我们要尝尝我们的新花生。”。该测试文件与 mineru_extractor.py 均已计算 SHA-256，确认与原项目内容完全一致；本次清理未修改这两个文件。此项作为既有测试断言问题记录，未借文件清理改变其逻辑。

本次未调用外部模型、搜索服务或执行数据库数据修改。构建仍有原有的大 chunk 提示。