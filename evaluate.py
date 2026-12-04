"""Sammenlign lokale modellkjøringer med manuelt kontrollert fasit."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from loraedge import extract, model_extract, normalize, validate, ROOT


def evaluate(model, gold):
    reports = {}
    for filename, expected in gold.items():
        start = time.monotonic()
        _, candidates, metadata, issues = extract(ROOT / "dropBox" / "syntetic" / filename)
        result = model_extract(model, metadata, candidates)
        payload, findings, _ = validate(result, metadata, candidates, issues)
        source_by_sample = {row["sample"]: row["source"] for row in candidates}
        valid_object = isinstance(result, dict) and isinstance(result.get("fields"), list)
        rows = result["fields"] if valid_object else []
        comparisons = {}
        for sample, raw, value, unit, operator in expected["rows"]:
            source = source_by_sample.get(sample)
            matches = [row for row in rows if isinstance(row, dict) and row.get("source") == source]
            desired = {
                "sample": sample, "raw": raw, "value": value, "unit": unit,
                "operator": operator, "period": expected["period"], "page": expected["page"],
                "field": expected["analyte"], "status": "missing" if value is None else "reported",
            }
            actual = {}
            if len(matches) == 1:
                actual = {key: matches[0].get(key) for key in desired}
                if isinstance(actual["raw"], str):
                    try:
                        normalized = normalize(actual["raw"])
                        actual.update(value=normalized["value"], operator=normalized["operator"])
                    except ValueError:
                        pass
            differences = {key: {"expected": val, "actual": actual.get(key)}
                           for key, val in desired.items() if key not in actual or actual[key] != val}
            if not valid_object or result.get("report_id") != expected["report_id"]:
                differences["report_id"] = {
                    "expected": expected["report_id"], "actual": result.get("report_id") if valid_object else None,
                }
            comparisons[sample] = {
                "correct": not differences, "differences": differences,
                "review": source in findings or payload is None,
            }
        totals = Counter("correct" if row["correct"] else "wrong" for row in comparisons.values())
        reports[filename] = {
            "correct": totals["correct"], "wrong": totals["wrong"],
            "seconds": round(time.monotonic() - start, 1), "issues": issues,
            "findings": findings, "samples": comparisons,
        }
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("models", nargs="+")
    args = parser.parse_args()
    gold = json.loads((ROOT / "evaluation" / "gold.v1.json").read_text())
    evaluations = {}
    for model in args.models:
        evaluations[model] = evaluate(model, gold)
        args.output.write_text(json.dumps(evaluations, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
        print(model, {name: (result["correct"], result["wrong"], result["issues"])
                      for name, result in evaluations[model].items()}, flush=True)


if __name__ == "__main__":
    main()
