# 关系方向与轴单位的原材料复核

先阅读指定原始论文、原表、图注或原图。独立记录材料所支持的主体、受体、方向、关系类型、条件；对数据图查看实际标题、单位说明和表格注记。按任务要求处理不确定性，保留明确的来源定位。以纯绘图美化为目的的参数不参与科学复核。

`case_id`、`mode` 要和实际绘图规格一致。记录实际 `reviewer` 与 `source_first:true`。原始文本可用 `source: {file,locator,excerpt}`；例如 `locator: "L3"` 并附短摘录，程序会在对应原始行验证摘录。PDF、原表或草图标明页码、图号、单元格或原图区域，打开原件确认后才能填 `verified_in_source:true`。科学含义由实际复核者判断。

- **关系图**提供 `edges`，按 ID 对齐绘图边。每项需给 `id,kind,origin,target,source`；有时还应给 `condition,certainty`。方向取原料支持的主客体，`associates` 无方向，交换两端同义。程序会拒绝漏边、多边、反向、错关系类型或漏掉限定条件。
- **源表图**提供 `units: {x:{value,source},y:{value,source}}`。直读原表时轴标签单位须与实际数值的源单位一致；无单位写 `null`。如任务要求换算，记录原表值、源单位、公式、换算值和目标单位，使用明确支持该转换的流程并另验实值。这个接口用于核验原值直绘。
- **局部改图**使用原件、指定更改说明和原图比对证明范围，见 [保留原件的编辑](method.md#保留原件的编辑)。

```bash
python3 "$skill/scripts/figure.py" /app/work/spec.json --input /input \
  --out /app/output --review /app/work/source-review.json
```

有冲突时在绘图前退出。也可以先独立运行 `python3 "$skill/scripts/review.py" SPEC.json REVIEW.json --input /input`。原生生成器会给成功检查写入源文件哈希、复核文件哈希及检查数量。画完仍要打开成图，核查箭头终点、轴标和图例。自定义 SVG 需要把同样的检查落到实际图元。
