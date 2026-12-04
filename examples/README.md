# 自建工程示例

使用虚构的光学测量训练素材，覆盖分区和抑制关系、源表图例、局部文字替换。三个例子用于检验接口。

在 Skill 根目录运行：

```bash
for mode in relationship chart edit; do
  python3 scripts/figure.py "examples/$mode.json" --input examples --out "/tmp/figure-example/$mode"
  python3 scripts/export.py "/tmp/figure-example/$mode/figure.svg" --out "/tmp/figure-example/$mode"
done
```

示例预期：关系图有 4 个实体、3 条有来源的关系，其中 Adjustment 指向 Light source 的抑制边用平端；图表含 6 条数据记录，图例来自 Reference、Trial 两组源数据，轴分别标注 s、mV；改图后 `sensor-name` 为 Detector，原框的属性保持一致。三支均生成带可选中文字的 SVG、来源记录和实际 PNG/PDF。预览和报告由运行产生。

将 `edit.json` 的 `before` 临时改为 `Unmatched` 后复跑，预期非零返回且不产生新的 SVG。可复制源表并改变其中一个 signal 值，重跑 chart 后比较该记录与点坐标。

仅有 viewBox 的 SVG 可用 `--width-mm 110` 从题面给定的物理宽度导出。将局部编辑规格的 `id` 换为 `unique_text: "Sensor"` 时，脚本要求原图恰有一个符合的叶级文字。将图表换为 XLSX 宽表时，可将两列原列名映射成所需系列名，并检查审计记录包含对应 `'Sheet'!A2` 单元格。交付校验的参数以实际案例约定为准，见上级 `references/delivery.md`。

V5 的单位复核示例：

```bash
python3 scripts/review.py examples/chart.json examples/chart-review.json --input examples
```

将示例规格中的 mV 改为 V，并保持原始 CSV 与复核表，命令应提示单位不符。
