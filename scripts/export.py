"""Render SVG previews and record measured export properties."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from xml.etree import ElementTree as ET

ET.register_namespace("", "http://www.w3.org/2000/svg")


def run(command, *, stderr=False):
    proc = subprocess.run(command, capture_output=True, text=True, timeout=65)
    if proc.returncode:
        raise RuntimeError(f"{Path(command[0]).name}: {proc.stderr.strip()[-800:]}")
    return proc.stderr if stderr else proc.stdout


def inches(value):
    match = re.fullmatch(r"\s*([\d.]+)\s*(mm|cm|in|pt|px)?\s*", value)
    if not match:
        raise ValueError(f"Unsupported dimension {value!r}. Specify explicit physical units.")
    magnitude, unit = match.groups()
    return float(magnitude)/{"mm":25.4, "cm":2.54, "in":1, "pt":72, "px":96, None:96}[unit]


def png_info(path):
    with path.open("rb") as source:
        if source.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Invalid PNG signature")
        resolution = None
        profile = None
        while len(header := source.read(8)) == 8:
            length, key = struct.unpack(">I4s", header)
            if key == b"IHDR":
                w, h, depth, color, _, _, _ = struct.unpack(">IIBBBBB", source.read(length))
            elif key == b"pHYs":
                px, py, known = struct.unpack(">IIB", source.read(length))
                resolution = [round(px*.0254, 2), round(py*.0254, 2)] if known else None
            elif key in {b"sRGB", b"iCCP"}:
                profile = key.decode()
                source.seek(length, 1)
            elif key == b"IEND":
                break
            else:
                source.seek(length, 1)
            source.seek(4, 1)
    return {"pixels": [w,h], "bit_depth": depth, "color": {2:"RGB", 6:"RGBA", 3:"indexed RGB", 0:"grayscale", 4:"grayscale+alpha"}.get(color),
            "dpi_metadata": resolution, "color_profile_chunk": profile}


def render(svg, folder, size, dpi, chrome_override):
    png, pdf = folder/"figure.png", folder/"figure.pdf"
    if inkscape := shutil.which("inkscape"):
        for path in (pdf, png):
            run([inkscape, str(svg), f"--export-dpi={dpi}", f"--export-filename={path}"])
        return "inkscape"
    if rsvg := shutil.which("rsvg-convert"):
        for path in (pdf, png):
            resolution = dpi if path == png else 96
            run([rsvg, "-f", path.suffix[1:], "-d", str(resolution), "-p", str(resolution),
                 "-o", str(path), str(svg)])
        return "rsvg-convert"
    if not chrome_override:
        try:
            import cairosvg
        except (ImportError, OSError):
            pass
        else:
            cairosvg.svg2pdf(url=str(svg), write_to=str(pdf))
            if gs := shutil.which("gs"):
                run([gs, "-q", "-dBATCH", "-dNOPAUSE", "-dSAFER", "-sDEVICE=pngalpha",
                     f"-r{dpi}", f"-sOutputFile={png}", str(pdf)])
            else:
                cairosvg.svg2png(url=str(svg), write_to=str(png), dpi=dpi,
                                 output_width=round(size[0]*dpi), output_height=round(size[1]*dpi))
            return f"CairoSVG {cairosvg.__version__}"
    chrome = chrome_override or next((p for key in ("chromium", "chromium-browser", "google-chrome", "chrome") if (p := shutil.which(key))), None)
    gs = shutil.which("gs")
    if not chrome or not gs:
        raise RuntimeError("SVG render requires Inkscape, rsvg-convert, CairoSVG, or Chrome + Ghostscript")
    root = ET.fromstring(svg.read_bytes())
    root.set("width", "100%")
    root.set("height", "100%")
    with tempfile.TemporaryDirectory(prefix="scientific-figure-") as temp:
        home = Path(temp)
        page = home/"figure.html"
        w, h = size
        page.write_text(f"""<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy"
content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:">
<style>@page{{size:{w}in {h}in;margin:0}}html,body{{margin:0;width:{w}in;height:{h}in}}
body>svg{{display:block}}</style>""" + ET.tostring(root, encoding="unicode"), encoding="utf-8")
        run([chrome, "--headless", "--disable-gpu", "--disable-background-networking",
             "--no-pdf-header-footer", f"--user-data-dir={home/'browser'}", f"--print-to-pdf={pdf}",
             page.as_uri()])
    run([gs, "-q", "-dBATCH", "-dNOPAUSE", "-dSAFER", "-sDEVICE=pngalpha",
         f"-r{dpi}", f"-sOutputFile={png}", str(pdf)])
    return "Chrome PDF + Ghostscript PNG"


def pdf_checks(pdf):
    if not pdf.read_bytes().startswith(b"%PDF-"):
        raise ValueError("Invalid PDF signature")
    result = {"page_size_pt": None, "fonts": None, "color_space": "unverified", "nonblank_single_page": None}
    if info := shutil.which("pdfinfo"):
        output = run([info, str(pdf)])
        size = re.search(r"Page size:\s+([\d.]+) x ([\d.]+) pts", output)
        if size:
            result["page_size_pt"] = list(map(float, size.groups()))
    else:
        data = pdf.read_bytes()
        box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", data)
        if box:
            result["page_size_pt"] = list(map(float, box.groups()))
    if gs := shutil.which("gs"):
        output = run([gs, "-q", "-dBATCH", "-dNOPAUSE", "-dSAFER", "-sDEVICE=bbox", str(pdf)], stderr=True)
        boxes = re.findall(r"%%BoundingBox:\s+(-?\d+) (-?\d+) (-?\d+) (-?\d+)", output)
        result["nonblank_single_page"] = len(boxes) == 1 and int(boxes[0][2]) > int(boxes[0][0]) and int(boxes[0][3]) > int(boxes[0][1])
    if pdffonts := shutil.which("pdffonts"):
        result["fonts"] = run([pdffonts, str(pdf)]).splitlines()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--width-mm", type=float, help="Physical output width specified by the case")
    parser.add_argument("--height-mm", type=float, help="Physical output height specified by the case")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--chrome", help="Optional path to Chromium/Chrome")
    args = parser.parse_args()
    if not 72 <= args.dpi <= 2400:
        raise ValueError("DPI outside supported range (72–2400)")
    source = args.svg.resolve()
    source_bytes = source.read_bytes()
    root = ET.fromstring(source_bytes)
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Expected an SVG document")
    declared = [root.get(key, "") for key in ("width", "height")]
    overrides = [args.width_mm, args.height_mm]
    dimensions = []
    for value, override in zip(declared, overrides):
        try:
            dimensions.append(override / 25.4 if override is not None else inches(value))
        except ValueError:
            dimensions.append(None)
    if any(v is None for v in dimensions):
        viewbox = [float(v) for v in re.split(r"[ ,]+", root.get("viewBox", "").strip()) if v]
        if len(viewbox) != 4 or not all(math.isfinite(v) for v in viewbox) or min(viewbox[2:]) <= 0:
            raise ValueError("An SVG with relative or absent dimensions needs a valid viewBox and physical size")
        if all(v is None for v in dimensions):
            raise ValueError("Set --width-mm or --height-mm from the case constraints")
        w, h = viewbox[2:]
        dimensions = [dimensions[1]*w/h if dimensions[0] is None else dimensions[0],
                      dimensions[0]*h/w if dimensions[1] is None else dimensions[1]]
    size = dimensions
    if min(size) <= 0 or not math.isfinite(size[0]*size[1]) or size[0]*size[1]*args.dpi**2 > 90_000_000:
        raise ValueError("Export dimensions invalid or exceed 90 megapixels")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="svg-export-", dir=out) as temp:
        stage = Path(temp)
        render_source = source
        needs_dimensions = any(not value or "%" in value for value in declared) or any(v is not None for v in overrides)
        if needs_dimensions:
            for key, dimension in zip(("width", "height"), size):
                root.set(key, f"{dimension*25.4:.10g}mm")
            render_source = stage / "render-source.svg"
            render_source.write_bytes(ET.tostring(root, encoding="utf-8"))
        engine = render(render_source, stage, size, args.dpi, args.chrome)
        png, pdf = png_info(stage/"figure.png"), pdf_checks(stage/"figure.pdf")
        measured = png["pixels"]
        wanted = [round(n*args.dpi) for n in size]
        checks = {"pdf_nonblank_single_page": pdf["nonblank_single_page"],
                  "pixel_dimensions_match": all(abs(a-b) <= 2 for a,b in zip(measured,wanted)),
                  "dpi_metadata_match": all(abs(n-args.dpi) <= .1 for n in png["dpi_metadata"]) if png["dpi_metadata"] else None,
                  "pdf_dimensions_match": all(abs(a-b) <= 1 for a,b in zip(pdf["page_size_pt"],[n*72 for n in size])) if pdf["page_size_pt"] else None}
        digests = {name: hashlib.sha256((stage/name).read_bytes()).hexdigest()
                   for name in ("figure.png", "figure.pdf")}
        report = {"source_svg_sha256": hashlib.sha256(source_bytes).hexdigest(),
                  "preview_sha256": digests, "renderer": engine, "requested_dpi": args.dpi, "svg_size_mm": [round(n*25.4, 4) for n in size],
                  "svg_live_text_elements": sum(node.tag.endswith(("}text", "}tspan")) for node in root.iter()),
                  "png": png, "pdf": pdf, "checks": checks}
        (stage/"export-checks.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        for name in ("figure.png", "figure.pdf", "export-checks.json"):
            (stage/name).replace(out/name)
    if False in checks.values():
        raise SystemExit("Export exists, but size/DPI checks failed. See export-checks.json.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"Export failed: {exc}") from None
