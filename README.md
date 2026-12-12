# 《追忆似水年华》中文文学新译工程

马塞尔·普鲁斯特（Marcel Proust）《追忆似水年华》（*À la recherche du temps perdu*）全七卷中文文学译本。

## 翻译理念：前松后严，让模型发挥全部文学智力

1. **创作端极简约束**：仅保留 4 条核心审美原则 + 2 段定调样张 + 本段实际命中的极薄专名表，90% 以上上下文留给普鲁斯特原著与真实上文译稿，避免“合规模式”扼杀语感。
2. **场景内连贯翻译**：先将公版法文重组成标准七卷与场景，以 550–850 法语词为块，由同一持久会话连续翻译整场戏（4–6 块），天然延续呼吸感与人物声口；跨场次并行推进。
3. **物理隔离初译 + 静默语义兜底**：初译绝不看任何已有中文译文（防锚定）；初译落盘后，另由独立核查员对照「法文原著 × 我们的初译 × QriDoki 译文」仅抓实质性语义硬伤（漏译、体貌、指代、旧义、史实），严禁修改文风。
4. **整场通读润色 + 3 项零误报硬校验**：一场戏译完后顺读中文微调气口，脚本仅校验专名零漂移、字数无暴跌、标点格式无错乱。

## 在线阅读与双排版

- **在线阅读站（VitePress）**：https://minsecrus.github.io/proust/
- **瑞士网格紧凑双栏 PDF（XeLaTeX）**：单卷与全七卷合订本均由同一套结构化 JSON 译文一键生成：
  - 单卷编译：`python scripts/export_latex.py --all --compile`
  - 全七卷合订本：`python scripts/export_omnibus.py --compile`
  - 在线阅读站导出：`python scripts/export_vitepress.py`

## 许可与署名

- 本项目译文与整理内容采用 **CC BY-NC-SA 4.0**（署名-非商业性使用-相同方式共享 4.0 国际许可协议），非商业用途。
- 法文原著正文已进入公有领域，采用 **BeQ**（Bibliothèque électronique du Québec）整理的 Gallimard 1946–47 公版文本。
- 致谢开源项目 [QriDoki/in-search-of-lost-time-translation-project](https://github.com/QriDoki/in-search-of-lost-time-translation-project)（孙齐宏 with AI，CC BY-NC-SA 4.0）：本项目复用了其整理的 BeQ Markdown 法文底本、七卷编排映射与专名基础表，并将其译文作为初译隔离后的独立语义交叉校验基线。
