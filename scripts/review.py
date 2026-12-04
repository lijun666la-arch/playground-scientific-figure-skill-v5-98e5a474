"""Compare a native drawing specification with source-first scientific decisions."""
import argparse
import json
import re
from pathlib import Path

from figure import RELATIONS, Sources, check


def decision_source(sources, ident, decision):
    source=decision["source"]
    check(isinstance(source,dict) and bool(source.get("excerpt") or source.get("verified_in_source") is True),
          f"{ident}: cite a short excerpt or an inspected original table/visual location")
    if not re.fullmatch(r"L[1-9][0-9]*(?:-L[1-9][0-9]*)?",source.get("locator","")):
        check(source.get("verified_in_source") is True,
              f"{ident}: confirm a non-line locator on the actual original page, table or figure")
    sources.cite(ident,source)


def by_id(rows):
    result={}
    for row in rows:
        ident=row["id"]
        check(isinstance(ident,str) and ident and ident not in result,f"Duplicate or missing review ID: {ident}")
        result[ident]=row
    return result


def verify(spec,review,input_root):
    mode=spec["mode"]
    check(mode in ("relationship","chart"),"Science review applies to relationship and chart specifications")
    check(review["case_id"]==spec["case_id"] and review["mode"]==mode,"Review belongs to another case or drawing mode")
    check(review.get("source_first") is True and bool(review.get("reviewer","").strip()),
          "Record who checked the original materials before comparing the proposed figure")
    sources=Sources(input_root)
    if mode=="relationship":
        drawn=by_id(spec.get("edges",[]))
        decisions=by_id(review.get("edges",[]))
        check(set(drawn)==set(decisions),f"Relation IDs differ from reviewed evidence: {sorted(set(drawn)^set(decisions))}")
        for ident,decision in decisions.items():
            decision_source(sources,ident,decision)
            edge=drawn[ident]
            kind=decision["kind"]
            a,b=decision["origin"],decision["target"]
            check(kind in RELATIONS and edge["kind"]==kind,f"{ident}: relation type differs from original-source review")
            targets=(edge["from"],edge["to"])
            if kind=="associates":
                order_matches=sorted(targets)==sorted((a,b))
            else:
                order_matches=targets==(a,b)
            check(order_matches,f"{ident}: direction differs from original-source review ({a} → {b})")
            check(decision.get("condition")==edge.get("label") and decision.get("certainty")==edge.get("certainty"),
                  f"{ident}: condition or certainty differs from original-source review")
        return {"checked_edges":len(drawn),"source_sha256":sources.files}
    units=review["units"]
    check(set(units)=={"x","y"},"Supply reviewed source units for both axes; use null when no unit applies")
    for axis,decision in units.items():
        decision_source(sources,f"{axis} unit",decision)
        unit=decision["value"]
        check(unit is None or isinstance(unit,str) and bool(unit.strip()),f"{axis}: invalid reviewed unit")
        check(spec[axis].get("unit")==unit,f"{axis}: axis unit differs from source ({unit!r}); an explicit conversion is needed")
    return {"checked_units":{axis:decision["value"] for axis,decision in units.items()},
            "source_sha256":sources.files}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec",type=Path)
    p.add_argument("review",type=Path)
    p.add_argument("--input",required=True,type=Path)
    args=p.parse_args()
    load=lambda p:json.loads(p.read_text(encoding="utf-8"))
    response=verify(load(args.spec),load(args.review),args.input)
    print(json.dumps(response,ensure_ascii=False,indent=2))


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:
        raise SystemExit(f"Source review failed: {e}") from None
