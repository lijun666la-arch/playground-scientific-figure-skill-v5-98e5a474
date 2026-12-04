# 运行与交付

## 调用

需要 Python 3.10+。基本制图和局部编辑仅用标准库，原 XLSX 读取需要 openpyxl。脚本为本 Skill 自编资源，版本 5.0。先把案例实际资料转换为工作规格，规格文件可以保存为辅助编辑源。运行：

```bash
python3 "$skill/scripts/figure.py" /app/work/figure-spec.json --input /input --out /app/output
python3 "$skill/scripts/export.py" /app/output/figure.svg --out /app/output --dpi 300
```

案例有多个独立图件时使用各自子目录或按题面要求放置。脚本创建 `figure.svg`、`figure-audit.json`、`figure.pdf`、`figure.png` 和 `export-checks.json`。生成模式的 SVG 带编辑器图层、真实文字和稳定图元 ID；外部输入如字体或链接应随要求交付或本地嵌入。审计记录输入 SHA-256、映射和修改，文本 `L15-L19` 形式的行号会校验范围；其他定位和科学语义需人工或 Agent 复核。保留报错，修完再执行，失败时按案例状态区分部分结果和失败。

## 导出工具和验收

先查案例 `environment/resources.yaml` 与本机工具。脚本使用已安装的 Inkscape、rsvg-convert、CairoSVG，或 Chrome / Chromium 加 Ghostscript。后两者可用时支持 `--chrome` 指向浏览器。独立安装时可从系统软件包安装 Inkscape 或 librsvg、Poppler 和字体（如 DejaVu Sans、Noto Sans CJK）；通过 `fc-match` 检查实际字体和可覆盖字形。可选 Poppler `pdfinfo` 和 `pdffonts` 用于真实页尺寸、嵌入与子集检查。工具缺失时相应报告标为未知，以已装原生工具或人工检查补足。保留准确的物理宽高、viewBox、比例、位图像素及 pHYs 元数据。原稿只有 viewBox 时，按题面给 `--width-mm` 或 `--height-mm`，另一维从 viewBox 的比例计算。原稿与编辑源文件保留原尺寸声明，只有用于渲染的副本改尺寸。若 SVG 使用外链资源，先按题面保留它，并为预览制作能正确解析原资源的自包含副本并记录区别。软件栈能否支持指定 ICC、CMYK、字体嵌入及期刊最小线宽需单独查看；PDF 的色彩空间字段默认未核验。装有 Ghostscript 时，附加检查导出仅有一页且非空。脚本核心交付为 SVG/PDF/PNG。TIFF 或 EPS 按题面用 Ghostscript 或 Inkscape 等工具从真实矢量/高分辨率产物转换，并通过实际元数据、色彩和尺寸复核。

打开 PNG/PDF 全页，检查文字、线端、路径、边距、字体替换和裁切；打开 SVG 检查图层和文字选取，原图有数据层时验证单独编辑数据并重绘。PDF 线稿的 DPI 以有无嵌入栅格及其有效分辨率分别说明。输出状态取决于实测；生成了文件、通过结构检查或检查了像素尺寸都不构成科学判断或期刊合规证明。

## 案例结构化交付

```bash
python3 "$skill/scripts/verify.py" /input/case.json /app/output/result.json \
  --input /input --figure-dir . --file-field /artifacts
```

`--file-field` 是示例参数。请按实际契约的路径字段传入 JSON Pointer，可重复指定，目标可以是路径或路径列表。字符串或字符串数组类型的 `artifacts` 会自动校验。对任务指定的固定相对路径，可重复传 `--required-file`，即使该路径未列在 JSON 中也要检查。完整状态必须有可验证的路径或产物目录。SVG 检查 XML 根元素，PDF、PNG、EPS 和 TIFF 检查格式签名。对脚本生成的各个图稿目录重复传 `--figure-dir`，检查 SVG、PDF、PNG、输入源和两份审计文件的哈希。使用外部工具制作的图仍需按契约检查路径，并另附签名、实际格式及渲染检查。校验器支持字段列表/字段表及常见 JSON Schema；复杂 Schema 需环境提供 jsonschema 库，可用环境的标准包安装方式补齐。仅用自然语言描述字段时，程序核对其存在，由 Agent 核对文本要求。测量项缺少工具会记录未知，由题面约束决定是否可交付。校验结果不代替逐项科学复核。

逐个匹配实际 `output_contract` 键、嵌套结构、字段类型、状态枚举及指定路径。至少保留 `case_id`、主结果或交付路径、证据、实际运行状态、不确定性和修改记录；字段名以案例为准。为每个科学判断关联源文件和定位，为每个导出文件附实际检查结果。检查所有声明输出存在，JSON 能解析，路径在最终输出目录内，完整结果与缺项各有明确的可复核依据。对照组与正式提升幅度由平台评定。
