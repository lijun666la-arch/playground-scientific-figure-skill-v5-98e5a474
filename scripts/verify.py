"""Verify the case output contract and the provenance chain of figure deliverables."""
import argparse
import hashlib
import json
import math
from xml.etree import ElementTree as ET
from pathlib import Path

from figure import check


TYPES = {"object": dict, "array": list, "string": str, "boolean": bool,
         "integer": int, "number": (int, float), "null": type(None)}


def invalid_number(value):
    raise ValueError(f"Invalid JSON number: {value}")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=invalid_number)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contract_fields(contract):
    if isinstance(contract, dict) and "fields" in contract:
        contract = contract["fields"]
    if isinstance(contract, dict):
        return contract
    check(isinstance(contract, list), "Expected a field list, field map or JSON Schema")
    fields = {}
    for entry in contract:
        name = entry if isinstance(entry, str) else entry.get("name") or entry.get("field")
        check(isinstance(name, str) and name and name not in fields, "Invalid/duplicate contract field")
        fields[name] = entry if isinstance(entry, dict) else {}
    return fields


def basic_schema(value, schema, loc):
    """Validate a useful subset offline and fail closed on other schema keywords."""
    if isinstance(schema, bool):
        check(schema, f"Disallowed value at {loc}")
        return
    supported = {"type", "properties", "required", "items", "enum", "const", "additionalProperties",
                 "minItems", "maxItems", "minLength", "maxLength", "minimum", "maximum",
                 "$schema", "$id", "title", "description", "examples", "default", "$comment"}
    extra = schema.keys() - supported
    check(not extra, f"Install jsonschema for keywords at {loc}: {', '.join(sorted(extra))}")
    types = schema.get("type", [])
    types = [types] if isinstance(types, str) else types
    if types:
        check(all(t in TYPES for t in types), f"Unknown schema type at {loc}")
        check(any(type(value) in (TYPES[t] if isinstance(TYPES[t], tuple) else (TYPES[t],)) for t in types),
              f"Type mismatch at {loc}, expected {types}")
    if "enum" in schema:
        check(json.dumps(value, sort_keys=True) in {json.dumps(v, sort_keys=True) for v in schema["enum"]},
              f"Value outside enum at {loc}")
    if "const" in schema:
        check(json.dumps(value, sort_keys=True) == json.dumps(schema["const"], sort_keys=True),
              f"Incorrect const at {loc}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            check(key in value, f"Missing field {loc}.{key}")
        properties = schema.get("properties", {})
        for key, item in value.items():
            rule = properties.get(key, schema.get("additionalProperties", True))
            basic_schema(item, rule, f"{loc}.{key}")
    if isinstance(value, list):
        check(schema.get("minItems",0) <= len(value) <= schema.get("maxItems",math.inf), f"Invalid item count at {loc}")
        if "items" in schema:
            for i, item in enumerate(value):
                basic_schema(item, schema["items"], f"{loc}[{i}]")
    if isinstance(value, str):
        check(schema.get("minLength",0) <= len(value) <= schema.get("maxLength",math.inf), f"Invalid length at {loc}")
    if type(value) in (int, float):
        check(schema.get("minimum",-math.inf) <= value <= schema.get("maximum",math.inf), f"Number out of range at {loc}")


def verify_contract(case, result):
    check(isinstance(result, dict), "result.json must be an object")
    check("case_id" in case and result.get("case_id") == case["case_id"], "Incorrect or missing case_id")
    contract = case["output_contract"]
    if isinstance(contract, dict) and ("properties" in contract or "$schema" in contract):
        try:
            from jsonschema import validators
        except ImportError:
            basic_schema(result, contract, "$")
        else:
            validator = validators.validator_for(contract)
            validator.check_schema(contract)
            errors = list(validator(contract).iter_errors(result))
            check(not errors, " | ".join(f"{err.json_path}: {err.message}" for err in errors))
        for name in contract.get("properties", {}):
            check(name in result, f"Missing declared output field: {name}")
        return sorted(contract.get("properties", {}))
    fields = contract_fields(contract)
    for name, spec in fields.items():
        if isinstance(spec, dict) and spec.get("required") is False:
            continue
        check(name in result, f"Missing output field: {name}")
    for name, spec in fields.items():
        if name not in result:
            continue
        if isinstance(spec, str) and spec in TYPES:
            basic_schema(result[name], {"type": spec}, name)
        if isinstance(spec, dict):
            keywords = {"type", "items", "properties", "enum", "const", "additionalProperties",
                        "minItems", "maxItems", "minLength", "maxLength", "minimum", "maximum"}
            shape = {key: val for key,val in spec.items() if key in keywords}
            if isinstance(spec.get("required"), list):
                shape["required"] = spec["required"]
            basic_schema(result[name], shape, name)
    return sorted(fields)


def safe_file(root, name):
    path = (root/name).resolve()
    check(path.is_relative_to(root) and path.is_file() and path.stat().st_size > 0, f"Missing or invalid file: {name}")
    return path


def check_delivery_file(root, name):
    check(isinstance(name,str) and bool(name) and not Path(name).is_absolute(),f"Expected a relative file path: {name!r}")
    path=safe_file(root,name)
    if path.suffix.lower()==".svg":
        try:
            element=ET.parse(path).getroot()
        except ET.ParseError:
            raise ValueError(f"Invalid SVG: {name}") from None
        check(element.tag=="{http://www.w3.org/2000/svg}svg",f"Invalid SVG: {name}")
    signatures={
        ".pdf":(b"%PDF-",),".png":(b"\x89PNG\r\n\x1a\n",),
        ".tif":(b"II*\0",b"MM\0*"),".tiff":(b"II*\0",b"MM\0*"),
        ".eps":(b"%!PS-Adobe",),
    }
    expected=signatures.get(path.suffix.lower())
    if expected:
        with path.open("rb") as handle:
            check(handle.read(16).startswith(expected),f"Invalid {path.suffix} signature: {name}")
    return path


def check_figure(root, relative, case_id, source_root):
    directory = (root/relative).resolve()
    check(directory.is_relative_to(root) and directory.is_dir(), f"Invalid figure directory: {relative}")
    audit = read(safe_file(directory, "figure-audit.json"))
    checks = read(safe_file(directory, "export-checks.json"))
    svg = safe_file(directory, "figure.svg")
    check(audit["case_id"] == case_id, f"{relative}: figure audit belongs to another case")
    check(sha(svg) == audit["svg_sha256"] == checks["source_svg_sha256"], f"{relative}: SVG versions disagree")
    for name, signature in (("figure.png", b"\x89PNG\r\n\x1a\n"), ("figure.pdf", b"%PDF-")):
        path = safe_file(directory, name)
        with path.open("rb") as f:
            check(f.read(len(signature)) == signature, f"{relative}: invalid {name} signature")
        check(sha(path) == checks["preview_sha256"][name], f"{relative}: stale or changed {name}")
    bad = [key for key,val in checks["checks"].items() if val is False]
    unknown = [key for key,val in checks["checks"].items() if val is None]
    check(not bad, f"{relative}: export checks failed: {', '.join(bad)}")
    check(audit["evidence"], f"{relative}: no per-element evidence")
    if audit["mode"] == "edit":
        check(audit["changes"] and audit["edit_outside_declared_targets_preserved"] is True,
              f"{relative}: missing source-preservation audit")
    for name, digest in audit["input_sha256"].items():
        check(sha(safe_file(source_root,name)) == digest, f"{relative}: input changed since rendering: {name}")
    return {"directory": str(relative), "unknown_export_checks": unknown,
            "evidence_count": len(audit["evidence"])}


def walk(result, path):
    for item in path.strip("/").split("/"):
        key = item.replace("~1","/").replace("~0","~")
        result = result[int(key)] if isinstance(result, list) else result[key]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, help="Actual case JSON")
    parser.add_argument("result", type=Path, help="Final result.json")
    parser.add_argument("--input", type=Path, help="Root for verified source paths")
    parser.add_argument("--figure-dir", action="append", default=[], help="Figure directories relative to result, repeatable")
    parser.add_argument("--file-field", action="append", default=[], help="JSON pointer to a string or list of output paths, repeatable")
    parser.add_argument("--required-file", action="append", default=[], help="An exact filename required by the case, relative to result.json")
    args = parser.parse_args()
    case, result = read(args.case), read(args.result)
    fields = verify_contract(case, result)
    output = args.result.resolve().parent
    source = (args.input or args.case.parent).resolve()
    pointers=list(dict.fromkeys(args.file_field))
    declarations=result.get("artifacts")
    if ("/artifacts" not in pointers and
            (isinstance(declarations,str) or isinstance(declarations,list)
             and all(isinstance(item,str) for item in declarations))):
        pointers.append("/artifacts")
    paths=list(args.required_file)
    for pointer in pointers:
        values = walk(result, pointer)
        paths.extend(values if isinstance(values,list) else [values])
    for value in paths:
        check_delivery_file(output,value)
    figures = [check_figure(output, p, case["case_id"], source) for p in args.figure_dir]
    if result.get("status") in ("complete","completed","success"):
        check(bool(paths or figures),"Complete result has no verifiable figure file paths")
    print(json.dumps({"case_id":case["case_id"],"checked_fields":fields,
                      "checked_file_fields":pointers,"checked_file_count":len(set(paths)),"figures":figures,
                      "scientific_semantics":"requires separate evidence review"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, TypeError, IndexError, AttributeError, OSError) as exc:
        raise SystemExit(f"Delivery verification failed: {exc}") from None
