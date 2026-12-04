"""Build or make an ID-targeted edit to an editable SVG; write a source audit."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from xml.dom import minidom
from xml.etree import ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
INK = "http://www.inkscape.org/namespaces/inkscape"
PALETTE = ("#006b73", "#b44d27", "#564682", "#55772c", "#375f96", "#8e386b")
RELATIONS = {
    "activates": ("Activation", "arrow", ""),
    "inhibits": ("Inhibition", "bar", ""),
    "flows_to": ("Flow", "arrow", ""),
    "precedes": ("Sequence", "arrow", "5 3"),
    "causes": ("Causal effect", "arrow", ""),
    "associates": ("Association", "", "5 3"),
    "uncertain": ("Proposed direction", "open", "5 3"),
}
ET.register_namespace("", SVG)
ET.register_namespace("inkscape", INK)


def tag(parent, name, **attrs):
    return ET.SubElement(parent, f"{{{SVG}}}{name}", {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def layer(parent, name, ident):
    group = tag(parent, "g", id=ident)
    group.set(f"{{{INK}}}groupmode", "layer")
    group.set(f"{{{INK}}}label", name)
    return group


def label(parent, x, y, value, size=15, anchor="start", weight="normal", **attrs):
    node = tag(parent, "text", x=x, y=y, font_size=size, text_anchor=anchor,
               font_weight=weight, **attrs)
    node.text = str(value)
    return node


def check(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    n = float(value)
    check(math.isfinite(n), f"Non-finite number: {value}")
    return n


class Sources:
    def __init__(self, base):
        self.base = base.resolve()
        self.files = {}
        self.elements = []

    def file(self, name):
        path = (self.base / name).resolve()
        check(path.is_relative_to(self.base) and path.is_file(), f"Missing/invalid source: {name}")
        if name not in self.files:
            self.files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        return path

    def cite(self, ident, source, **fields):
        check(source["locator"].strip(), f"Missing source locator for {ident}")
        path = self.file(source["file"])
        loc = source["locator"]
        match = re.fullmatch(r"L(\d+)(?:-L(\d+))?", loc)
        if match:
            start, end = int(match[1]), int(match[2] or match[1])
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            check(1 <= start <= end <= len(lines), f"Line locator out of bounds for {ident}")
            if "excerpt" in source:
                excerpt = " ".join(source["excerpt"].split())
                actual = " ".join(" ".join(lines[start-1:end]).split())
                check(excerpt and excerpt in actual, f"Source excerpt mismatch for {ident}")
        self.elements.append({"id": ident, "source": source, **fields})


def point(value):
    x, y = value
    return number(x), number(y)


def rectangle(item, width, height):
    x, y, w, h = (number(item[k]) for k in ("x", "y", "w", "h"))
    check(x >= 0 and y >= 0 and w > 0 and h > 0 and x+w <= width and y+h <= height,
          f"Box outside drawing area: {item['id']}")
    return x, y, w, h


def inset_path(a, b, box):
    x, y, w, h = box
    dx, dy = b[0]-a[0], b[1]-a[1]
    check(dx or dy, "Coincident connector points. Supply distinct route points.")
    t = min(w / (2*abs(dx)) if dx else math.inf, h / (2*abs(dy)) if dy else math.inf)
    check(t < 1, "Connector waypoint lies inside its endpoint box")
    return a[0]+t*dx, a[1]+t*dy


def crosses_box(a, b, box):
    x, y, w, h = box
    low, high = 0.0, 1.0
    for start, end, minimum, maximum in zip(a, b, (x+2, y+2), (x+w-2, y+h-2)):
        if start == end:
            if not minimum < start < maximum:
                return False
            continue
        t1, t2 = sorted(((minimum-start)/(end-start), (maximum-start)/(end-start)))
        low, high = max(low, t1), min(high, t2)
    return low < high


def relationship(spec, root, evidence, width, height):
    groups = layer(root, "Compartments", "compartments")
    connectors = layer(root, "Relationships", "relationships")
    entities = layer(root, "Entities", "entities")
    boxes = {}
    for parent in spec.get("groups", []):
        ident = parent["id"]
        check(ident not in boxes, f"Duplicate ID: {ident}")
        boxes[ident] = rectangle(parent, width, height)
        evidence.cite(ident, parent["source"], kind="compartment", label=parent["label"])
        x, y, w, h = boxes[ident]
        g = tag(groups, "g", id=ident)
        tag(g, "rect", x=x, y=y, width=w, height=h, rx=11, fill="#f3f7fa", stroke="#92aab6", stroke_width=1.2)
        label(g, x+13, y+23, parent["label"], 14, weight="bold")
    group_ids = set(boxes)
    drawn = {}
    for node in spec["nodes"]:
        ident = node["id"]
        check(ident not in boxes, f"Duplicate ID: {ident}")
        x, y, w, h = rectangle(node, width, height)
        boxes[ident] = (x, y, w, h)
        for other, (ox, oy, ow, oh) in drawn.items():
            check(x+w <= ox or ox+ow <= x or y+h <= oy or oy+oh <= y, f"Overlap: {ident}, {other}")
        drawn[ident] = boxes[ident]
        if node.get("group"):
            parent = node["group"]
            check(parent in group_ids, f"Undefined compartment: {parent}")
            gx, gy, gw, gh = boxes[parent]
            check(x > gx and y >= gy+31 and x+w < gx+gw and y+h < gy+gh, f"{ident} lies outside {parent}")
        evidence.cite(ident, node["source"], kind="entity", label=node["label"], group=node.get("group"))
        g = tag(entities, "g", id=ident)
        tag(g, "rect", x=x, y=y, width=w, height=h, rx=8, fill="#ffffff", stroke="#19747a", stroke_width=1.6)
        lines = node["label"].splitlines()
        size = number(node.get("font_size", 16))
        check(lines and size > 0 and len(lines)*size*1.23 <= h-8, f"Label too tall: {ident}")
        for i, line in enumerate(lines):
            label(g, x+w/2, y+h/2+(i-(len(lines)-1)/2)*size*1.23+size*.34, line, size, "middle")
    seen = set()
    styles = {}
    for edge in spec.get("edges", []):
        kind, ident, start, end = (edge[k] for k in ("kind", "id", "from", "to"))
        check(start in drawn and end in drawn and ident not in boxes and ident not in seen,
              f"Unknown endpoint or duplicate edge ID: {ident}")
        seen.add(ident)
        relation_name, tip, dash = RELATIONS[kind]
        styles[kind] = (relation_name, tip, dash)
        evidence.cite(ident, edge["source"], kind=kind, origin=start, target=end,
                      condition=edge.get("label"), certainty=edge.get("certainty"))
        ax, ay, aw, ah = drawn[start]
        bx, by, bw, bh = drawn[end]
        a, b = (ax+aw/2, ay+ah/2), (bx+bw/2, by+bh/2)
        path = [a, *(point(p) for p in edge.get("via", [])), b]
        check(all(0 <= x <= width and 0 <= y <= height for x,y in path), f"Route out of bounds: {ident}")
        path[0] = inset_path(a, path[1], drawn[start])
        path[-1] = inset_path(b, path[-2], drawn[end])
        for first, last in zip(path, path[1:]):
            for other, box in drawn.items():
                check(not crosses_box(first, last, box), f"{ident} crosses {other}. Adjust via points.")
        g = tag(connectors, "g", id=ident)
        stroke(g, path, tip, dash)
        if edge.get("label"):
            check("label_at" in edge, f"Supply label_at for {ident}")
            x, y = point(edge["label_at"])
            check(0 <= x <= width and 0 <= y <= height, f"Edge label out of bounds: {ident}")
            label(g, x, y, edge["label"], 13, "middle")
    if spec.get("legend_at") is not None:
        x, y = point(spec["legend_at"])
        legend = layer(root, "Relationship legend", "relationship-legend")
        for name, tip, dash in styles.values():
            check(4 <= x <= width-180 and 16 <= y <= height-4, "Relation legend outside frame")
            stroke(legend, [(x, y-4), (x+30, y-4)], tip, dash)
            label(legend, x+40, y, name, 13)
            y += 22


def stroke(group, path, tip, dash):
    attrs = {"marker_end": f"url(#tip-{tip})"} if tip else {}
    if dash:
        attrs["stroke_dasharray"] = dash
    tag(group, "polyline", points=" ".join(f"{x:g},{y:g}" for x, y in path),
        fill="none", stroke="#384f63", stroke_width=1.75, **attrs)


def make_root(spec):
    width, height = point(spec.get("canvas", [960, 600]))
    mm = number(spec.get("width_mm", 178))
    check(width > 0 and height > 0 and 0 < mm <= 1000, "Invalid canvas")
    root = ET.Element(f"{{{SVG}}}svg", {"width": f"{mm:g}mm", "height": f"{mm*height/width:.8g}mm",
                      "viewBox": f"0 0 {width:g} {height:g}", "font-family": spec.get("font", "DejaVu Sans"),
                      "fill": "#182d3a", "version": "1.1"})
    if spec.get("title"):
        tag(root, "title").text = spec["title"]
    defs = tag(root, "defs")
    for key, d in (("arrow", "M 0 0 L 9 4.5 L 0 9 Z"), ("bar", "M 5 0.5 L 5 8.5"),
                   ("open", "M 0 0 L 9 4.5 L 0 9")):
        marker = tag(defs, "marker", id=f"tip-{key}", viewBox="0 0 10 9", refX="8.8",
                     refY=4.5, markerWidth=7, markerHeight=7, orient="auto", markerUnits="strokeWidth")
        tag(marker, "path", d=d, fill="#384f63" if key == "arrow" else "none", stroke="#384f63", stroke_width=1.1)
    if spec.get("background", "#ffffff"):
        tag(layer(root, "Background", "background"), "rect", width=width, height=height, fill=spec.get("background", "#ffffff"))
    if spec.get("title") or spec.get("panel"):
        text = layer(root, "Figure labels", "figure-labels")
        if spec.get("panel"):
            label(text, 23, 32, spec["panel"], 23, weight="bold")
        if spec.get("title"):
            label(text, width/2, 35, spec["title"], 22, "middle", "bold")
    return root, width, height


def source_chart(spec, root, evidence, width, height):
    from chart import draw
    draw(spec, root, evidence, width, height)


def local_edit(spec, evidence):
    src = spec["original"]
    path = evidence.file(src)
    doc = minidom.parse(str(path))
    check(doc.documentElement.namespaceURI == SVG, "Original is not a namespaced SVG")
    by_id = {}
    for element in doc.getElementsByTagName("*"):
        if element.hasAttribute("id"):
            ident = element.getAttribute("id")
            check(ident not in by_id, f"Ambiguous original SVG ID: {ident}")
            by_id[ident] = element
    original_dom = doc.toxml()
    operations = []
    updates = []
    touched = set()

    def leaves(element):
        items = [n for n in element.childNodes if n.nodeType == n.TEXT_NODE and n.data.strip()]
        valid = (element.namespaceURI == SVG and element.localName in {"text", "tspan"}
                 and len(items) == 1 and not any(n.nodeType == n.ELEMENT_NODE for n in element.childNodes))
        return items[0] if valid else None

    def element_children(element):
        return [child for child in element.childNodes if child.nodeType == child.ELEMENT_NODE]

    def locator(element):
        indices = []
        while element is not doc.documentElement:
            parent = element.parentNode
            indices.append(str(element_children(parent).index(element)))
            element = parent
        return "/" + "/".join(reversed(indices))
    for change in spec["edits"]:
        prop, before, after = (change[key] for key in ("property", "before", "after"))
        check(isinstance(before, str) and isinstance(after, str) and before != after,
              "Edit old/new values must be distinct strings")
        kinds = set(change) & {"id", "element_path", "unique_text"}
        check(len(kinds) == 1, "Choose exactly one selector: id, element_path, unique_text")
        if "id" in change:
            ident = change["id"]
            check(ident in by_id, f"Original SVG target ID missing: {ident}")
            node = by_id[ident]
        elif "element_path" in change:
            node = doc.documentElement
            path = change["element_path"]
            check(re.fullmatch(r"/(?:[0-9]+(?:/[0-9]+)*)?", path), f"Invalid SVG element path: {path}")
            for item in path.strip("/").split("/") if path != "/" else []:
                children = element_children(node)
                check(int(item) < len(children), f"Original SVG element path missing: {path}")
                node = children[int(item)]
            ident = node.getAttribute("id") or path
        else:
            value = change["unique_text"]
            check(prop == "text" and value == before, "Unique text selector must match the old text")
            candidates = [element for element in doc.getElementsByTagName("*")
                          if (leaf := leaves(element)) is not None and leaf.data == value]
            check(len(candidates) == 1, f"Original SVG text matches {len(candidates)} leaf objects")
            node = candidates[0]
            ident = node.getAttribute("id") or locator(node)
        path = locator(node)
        check((path, prop) not in touched, f"Duplicate edit for {ident}.{prop}")
        touched.add((path, prop))
        if prop == "text":
            leaf = leaves(node)
            check(leaf is not None, f"Target a leaf text/tspan: {ident}")
            check(leaf.data == before, f"Unexpected original text: {ident}")
            operations.append((leaf, "text", before))
            leaf.data = after
        else:
            check(prop in {"fill", "stroke", "stroke-width", "stroke-dasharray", "opacity", "transform",
                           "x", "y", "cx", "cy", "r", "width", "height", "d", "points",
                           "font-family", "font-size", "font-weight", "marker-start", "marker-end"},
                  f"Unsupported attribute: {prop}")
            check(node.hasAttribute(prop) and node.getAttribute(prop) == before, f"Unexpected original attribute: {ident}.{prop}")
            if "url(" in after:
                check(re.fullmatch(r"url\(#[\w.:-]+\)", after) is not None
                      and after[5:-1] in by_id, f"Unresolved local URL: {ident}.{prop}")
            operations.append((node, prop, before))
            node.setAttribute(prop, after)
        evidence.cite(ident, change["source"], kind="edit", property=prop, before=before, after=after,
                      original={"file": src, "locator": f"SVG element path {path}"})
        updates.append({"id": ident, "element_path": path, "property": prop, "before": before, "after": after})
    check(updates, "No edits requested")
    edited = doc.toxml(encoding="utf-8")
    for node, prop, before in reversed(operations):
        if prop == "text":
            node.data = before
        else:
            node.setAttribute(prop, before)
    check(doc.toxml() == original_dom, "Edit altered the SVG DOM outside the declared properties")
    return edited, updates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--input", required=True, type=Path, help="Root of original case inputs")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--review", type=Path, help="Decisions from the original material for direction/units")
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    evidence = Sources(args.input)
    mode = spec["mode"]
    review = None
    if args.review:
        from review import verify
        review_bytes = args.review.read_bytes()
        review = verify(spec,json.loads(review_bytes.decode("utf-8")),args.input)
        for name, digest in review["source_sha256"].items():
            evidence.file(name)
            check(evidence.files[name] == digest, f"Review source changed while drawing: {name}")
    changes = []
    if mode == "edit":
        xml, changes = local_edit(spec, evidence)
    else:
        root, width, height = make_root(spec)
        {"relationship": relationship, "chart": source_chart}[mode](spec, root, evidence, width, height)
        xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    ids = [node.get("id") for node in ET.fromstring(xml).iter() if node.get("id")]
    check(len(set(ids)) == len(ids), "Duplicated SVG IDs")
    check(all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]*", ident) for ident in ids), "Invalid SVG ID")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "figure.svg").write_bytes(xml)
    audit = {"case_id": spec["case_id"], "mode": mode, "input_sha256": evidence.files,
             "evidence": evidence.elements, "changes": changes, "uncertainty": spec.get("uncertainty", []),
             "edit_outside_declared_targets_preserved": True if mode == "edit" else None,
             "source_version": spec.get("source_version"),
             "svg_sha256": hashlib.sha256(xml).hexdigest(), "validation_scope": "structural_and_input_binding"}
    if review is not None:
        audit["source_review"] = review
        audit["source_review"]["review_sha256"] = hashlib.sha256(review_bytes).hexdigest()
    (args.out / "figure-audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, TypeError, ArithmeticError, OSError) as exc:
        raise SystemExit(f"Figure build failed: {exc}") from None
