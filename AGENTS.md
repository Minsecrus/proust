# 《追忆似水年华》全七卷中文文学译本 — 工作区核心约定

本项目在 `d:\Projects\proust` 下进行马塞尔·普鲁斯特《追忆似水年华》全七卷中文翻译，目标是译出**极高文学水准的中文译本**。

## 不可动摇的项目边界

1. **只做高质量译本与双排版**：不做双语精读器/交互应用；未来基于同一份结构化 JSON 译文做 **XeLaTeX（印刷级 PDF）+ VitePress（Markdown）** 双排版导出。
2. **非商业开源（CC BY-NC-SA 4.0）**：公版法文底本为 BeQ 整理的 Gallimard 1946–47（已规范化重组为标准 7 卷 27 单元存于 `corpus/`）；后置静默语义复核与初始词表借鉴 `QriDoki/in-search-of-lost-time-translation-project`（已于 `README.md` / `LICENSE.md` 规范署名）。
3. **直接由 Antigravity 编排翻译**：**绝不要求用户配置外部 API Key**。统一通过 `run_workflow` 工具执行 `scripts/translate_workflow.py`（`model="inherit"`）。
4. **“前松后严”极简原则**：绝不向翻译 Prompt 堆砌繁琐条条框框、禁止清单或复杂前置填表，留出充分空间让模型发挥文学智力；质量兜底完全由后置静默语义复核、整场朗读润色与 3 项零误报硬校验承担。
5. **审美与目录标杆**：整体文风追求清朗、克制、信实、保留长句张力与人物声口（贴近徐和瑾译本的书卷气与克制感）；全书七卷及分部标题以 `config/titles.json` 为准（如《地方的名称：名称》《地方的名称：地方》《盖尔芒特那边》《所多玛和蛾摩拉》）。

## 所有已持久化的配置资产（由 `scripts/translate_workflow.py` 自动读取）

- `config/prompts.json`：极简 4 原则翻译总纲 + 2 段定调样张 + 静默三源语义复核 Prompt + 整场朗读润色 Prompt（含剔除中文同义叠词、保留原文诗意复沓规则）。
- `config/glossary.json` & `config/overrides.json`：3,522 条级联同步的硬专名锁表（核心锁定：**吉尔贝特、凡特伊、栋西埃尔、佩尔斯皮埃、马丁维尔、贡布雷、姑祖母、叔外祖父**等）。修改核心专名后必须运行 `python scripts/build_corpus.py --glossary-only` 级联同步。
- `config/soft_items.json`：1,222 条低歧义 19 世纪器物与意象**非强制参考**表（每块只附本段命中，不绑死文风）。
- `config/errata.json`：46–47 底本 vs 七星/手稿公认误印补丁表（仅在命中段附单行校勘提示；**开译第 5–7 卷遗作前须按卷扩充该表**）。
- `config/titles.json`：标准 7 卷与 27 单元中文目录树。

## 新开对话接续翻译的标准操作流

1. **查实时进度**：先运行 `python scripts/status.py`，查看 27 个单元已落盘的 chunks/sessions 及下一波待跑的 `session_indices`。
2. **派发翻译**：通过 `run_workflow` 调用 `d:\Projects\proust\scripts\translate_workflow.py`（`Cwd: "d:\\Projects\\proust"`）：
   - **跨章节多开**：同时启动 3–4 个独立 `run_workflow` 任务（各自负责不同 `unit_id`，互不牵连）；
   - **章内串行、分波推进**：同一 `unit_id` 按每波 5 场传 `session_indices`（如 `[0,1,2,3,4]`、`[5,6,7,8,9]`），每块与每场即时落盘至 `translations/chunks/` 与 `translations/sessions/`，天然断点续传并自动衔接上一波定稿的最后两段中法上文。
   - 切勿绕过 `translate_workflow.py` 手工随意派发未带配置的裸子代理。
3. **验收与组装**：每完成一波或整章，运行：
   - `python scripts/sanity_check.py <unit_id>`（3 项零误报硬校验：专名零漂移、字数无暴跌、中文弯引号与格式洁净）
   - `python scripts/assemble_book.py <unit_id>`（输出至 `translations/book/`）
