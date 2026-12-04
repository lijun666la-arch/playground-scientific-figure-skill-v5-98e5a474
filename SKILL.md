---
name: source-bound-scientific-figures
description: Generate or edit editable scientific schematics and data charts from supplied primary materials, with source-first direction and unit checks, and verified SVG, PNG and PDF delivery. Use for mechanism and relationship diagrams, research workflows, data-driven chart revisions, and localized edits to an existing figure.
---

# 有来源证据的科研图稿

1. 先在 `/input` 找到 `case.json`、`task.md` 和实际源文件。读取任务原文与 `output_contract`，记下 `case_id`、必交路径和字段、素材版本、目标尺寸及编辑约束。用 `/app/work` 保存中间文件，最终产物写入 `/app/output`。相对脚本路径以本文件所在目录为根，平台通常安装到 `/skills/weekly-skill`。
2. 按 [来源与分支方法](references/method.md) 建立简短证据表。以原始论文、图注、补充材料、真实数据表和原始图件为依据。逐项核对方向、单位、上下文和证据层级，关键文本关系在证据表记录短摘录。同一个案例可能有多个子图或同时要求编辑与新绘。所有决策以实际输入为准。
3. 根据任务执行下列分支。对可预先确定的布局先写草稿，以真实导出尽早核对并迭代。
   - **关系图、机制图、流程图**。先从原始材料提取实体与受条件限定的关系，然后按证据排布，明确区分抑制、激活、时序、相关、推测和包含。简单节点连线用 `scripts/figure.py` 的 relationship 模式。复杂分区、组合箭头、多面板或非矩形实体可用原生 SVG 元素创建，并保留同等证据对应。
   - **实际表驱动的图表**。先检查原表头、数值、单位和缺失值，用 chart 模式直接读取原 CSV、TSV 或 XLSX（长表或宽表） 并生成坐标和图例。指定原工作表、表头行与列名；脚本记录每个点的 X、Y、系列单元格。转换复杂源表时保留原件和可重放的转换及映射。正式图稿按任务指定使用误差线、对数轴、区间或多面板；简版脚本缺项时用原生 SVG 或 Matplotlib 直接读取原表实现并核对。
   - **已有源文件的局部改图**。先打开原件及真实渲染，定位 ID、图层或数据系列，记录旧值，只修改许可范围。SVG 单一文字节点或属性用 edit 模式。复合文字选相应 tspan，CSS 控制的样式在其生效位置做限定修改。无 ID 时用严格唯一的旧文本或 SVG 元素索引路径定位，Office、矢量设计源或嵌入数据按其原生结构编辑。验证修改范围外的结构、样式、数据和渲染。
4. 输出真正分层且保留活文字的源文件，以及任务要求的真实导出件。对 SVG 运行 `scripts/export.py`，仅有 viewBox 时用题面物理尺寸参数导出，随后检查成图，必要时用原生工具补足目标格式。细则见 [导出与交付](references/delivery.md)。渲染后核对可读性、文本溢出、箭头端点、面板和图例、科学语义、数据映射、导出尺寸与字体。存在原稿时同时对照原始渲染。
5. 写 `/app/output/result.json`，保留实际 `case_id` 和 `output_contract` 的所有字段及类型。用真实相对路径连接源文件、预览、来源与修改记录。分别记录材料缺失、证据不确定、运行失败。只有独立复核后才声明已核验；记录实际确认者或待确认项。使用 `scripts/verify.py` 检查约定、输出路径和来源到导出件的哈希链，命令见交付说明。对自定义渲染产物也要完成契约、签名和实际视觉复核。工具或资料缺失时尽早交付可用部分与确切缺口。


## 两项交付前检查

- **方向与单位**。从原材料单独整理复核表。关系图和源表图在制图时传 `figure.py --review /app/work/source-review.json`，让绘图规格与复核表逐项比对。发现差异先回查原材料。自定义图形检查相同科学语义，另外比对成图中可见的端点、轴标和数值。局部 SVG 编辑仍用原文件对照。见 [来源复核接口](references/source-review.md)。
- **必交文件**。先照任务要求放置实际输出，再运行 `verify.py`。常见的 `artifacts` 文件字段会自动校验。其余路径字段传 `--file-field`，题面指定的每个固定路径传 `--required-file`。按实际检查结果报告完成状态和未完成项。见 [交付接口](references/delivery.md)。

[最小可复跑示例](examples/README.md)覆盖三条分支。脚本接口及依赖见[交付说明](references/delivery.md)。
