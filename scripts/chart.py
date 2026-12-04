"""Render the original tabular values as points, lines or grouped bars, with exact row binding."""
import math
import re


def draw(spec, root, evidence, width, height):
    from figure import PALETTE, check, label, layer, number, tag
    from tables import points
    table_path = evidence.file(spec["table"])
    mode = spec["chart_type"]
    check(mode in {"line", "point", "bar"}, f"Unsupported chart type: {mode}")
    categorical = spec.get("x_type", "number") == "category"
    xkey = spec["x"]["column"]
    show_series = bool(spec.get("series_column") or spec.get("wide_columns"))
    decoded = set()
    groups = {}
    categories = {}
    for index, (x_raw, y_raw, s, ykey, cells) in enumerate(points(table_path, spec), 1):
        x = categories.setdefault(x_raw, len(categories)) if categorical else number(x_raw)
        y = number(y_raw)
        check(mode == "point" or (s, x) not in decoded, f"Duplicate series+x at {cells['x']}")
        decoded.add((s, x))
        ident = f"datum-{index}"
        evidence.cite(ident, {"file": spec["table"], "locator": cells["y"]},
                      kind="datum", series=s, source_cells=cells, x_column=xkey, x_raw=x_raw,
                      y_column=ykey, y_raw=y_raw, x=x if not categorical else x_raw, y=y,
                      x_unit=spec["x"].get("unit"), y_unit=spec["y"].get("unit"))
        groups.setdefault(s, []).append((x, y, ident))
    check(groups, "No valid CSV records")
    order = spec.get("series_order", list(groups))
    check(len(order) == len(groups) and set(order) == set(groups) and len(order) <= len(PALETTE), "Series order mismatch or more than six series")
    styles = spec.get("colors", dict(zip(order, PALETTE)))
    check(set(styles) == set(groups) and all(re.fullmatch(r"#[\da-fA-F]{6}", c) for c in styles.values()), "Color keys must match observed data series")
    for axis in ("x", "y"):
        if spec[axis].get("source"):
            evidence.cite(f"axis-{axis}", spec[axis]["source"], kind="axis",
                          label=spec[axis]["label"], unit=spec[axis].get("unit"))
    rows = [row for group in groups.values() for row in group]
    xvalues = sorted({x for x, _, _ in rows})
    yvalues = [y for _, y, _ in rows]
    xl, xr = xvalues[0], xvalues[-1]
    if categorical or mode == "bar" or xl == xr:
        spacing = min((b-a for a, b in zip(xvalues, xvalues[1:])), default=1)
        xl, xr = xl-spacing*.6, xr+spacing*.6
    yl, yr = min(yvalues), max(yvalues)
    if mode == "bar":
        yl, yr = min(yl, 0), max(yr, 0)
    if yl == yr:
        yr += max(abs(yl)*.1, 1)
        if mode != "bar":
            yl -= max(abs(yl)*.1, 1)
    if "limits" in spec["x"]:
        xl, xr = map(number, spec["x"]["limits"])
    if "limits" in spec["y"]:
        yl, yr = map(number, spec["y"]["limits"])
    else:
        step = tick_step(yr-yl)
        yl, yr = math.floor(yl/step)*step, math.ceil(yr/step)*step
    check(xl < xr and yl < yr and xl <= min(xvalues) and max(xvalues) <= xr and
          yl <= min(yvalues) and max(yvalues) <= yr and (mode != "bar" or yl <= 0 <= yr), "Axis bounds clip source data or bar zero")
    left, top, right, bottom = 108, 74, width-(210 if show_series else 38), height-82
    check(right-left > 140 and bottom-top > 110, "Canvas too small")
    X = lambda n: left+(right-left)*(n-xl)/(xr-xl)
    Y = lambda n: bottom-(bottom-top)*(n-yl)/(yr-yl)
    axes = layer(root, "Axes and grid", "axes")
    data = layer(root, "Data marks", "data")
    legend = layer(root, "Series legend", "series-legend") if show_series else None
    for y in ticks(yl, yr):
        tag(axes, "line", x1=left, x2=right, y1=Y(y), y2=Y(y), stroke="#d2dce2", stroke_width=0.8)
        label(axes, left-12, Y(y)+5, f"{y:.6g}", 14, "end")
    xticks = [(value, key) for key,value in categories.items()] if categorical else [(x, f"{x:.6g}") for x in ticks(xl, xr)]
    for x, text in xticks:
        tag(axes, "line", x1=X(x), x2=X(x), y1=bottom, y2=bottom+6, stroke="#415668")
        label(axes, X(x), bottom+24, text, 14, "middle")
    tag(axes, "path", d=f"M {left},{top} V {bottom} H {right}", fill="none", stroke="#415668", stroke_width=1.3)
    for axis, x, y, attrs in (("x", (left+right)/2, bottom+55, {}),
                               ("y", 26, (top+bottom)/2, {"transform": f"rotate(-90 26 {(top+bottom)/2})"})):
        config = spec[axis]
        unit = config.get("unit")
        text = f"{config['label']} ({unit})" if unit else config["label"]
        label(axes, x, y, text, 16, "middle", "bold", id=f"axis-{axis}", **attrs)
    for i, series in enumerate(order):
        color = styles[series]
        group = tag(data, "g", id=f"series-{i+1}", data_category=series)
        pts = sorted(groups[series])
        dash = ("none", "7 3", "2 3", "9 3 2 3", "13 3", "5 3 2 3")[i]
        if mode == "line" and len(pts) > 1:
            tag(group, "polyline", points=" ".join(f"{X(x):g},{Y(y):g}" for x,y,_ in pts), fill="none",
                stroke=color, stroke_width=2.4, stroke_dasharray=dash)
        for x, y, ident in pts:
            if mode == "bar":
                bar_width = (X(spacing)-X(0))*.77/len(order)
                bx = X(x)+(i-len(order)/2)*bar_width
                check(left <= bx and bx+bar_width <= right, "X bounds clip bar width")
                tag(group, "rect", id=ident, x=bx, y=min(Y(0),Y(y)), width=bar_width*.9, height=abs(Y(0)-Y(y)),
                    fill=color, data_x=x, data_y=y)
            else:
                mark(group, X(x), Y(y), color, i, ident)
        if legend is not None:
            ly = top+18+26*i
            if mode == "bar":
                tag(legend, "rect", x=right+21, y=ly-6, width=12, height=12, fill=color)
            else:
                if mode == "line":
                    tag(legend, "line", x1=right+14, x2=right+40, y1=ly, y2=ly,
                        stroke=color, stroke_width=2.4, stroke_dasharray=dash)
                mark(legend, right+27, ly, color, i, f"legend-{i+1}")
            label(legend, right+43, ly+5, series, 14)
    for entry in evidence.elements:
        if entry["kind"] == "datum":
            entry["color"] = styles[entry["series"]]


def mark(parent, x, y, color, index, ident):
    from figure import tag
    if index == 0:
        tag(parent, "circle", id=ident, cx=x, cy=y, r=4.5, fill=color)
        return
    corners = (4, 4, 3, 6, 5, 8)[index]
    offset = (0, math.pi/4, -math.pi/2, 0, -math.pi/2, 0)[index]
    coordinates = []
    for j in range(corners):
        theta = offset+2*math.pi*j/corners
        coordinates.append(f"{x+5*math.cos(theta):g},{y+5*math.sin(theta):g}")
    tag(parent, "polygon", id=ident, points=" ".join(coordinates), fill=color)


def tick_step(span):
    order = 10**math.floor(math.log10(span/5))
    return next(m*order for m in (1,2,2.5,5,10) if m*order >= span/5)


def ticks(lo, hi):
    step = tick_step(hi-lo)
    return [i*step for i in range(math.ceil(lo/step-1e-9), math.floor(hi/step+1e-9)+1)]
