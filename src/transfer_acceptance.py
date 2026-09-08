"""Acceptance for explicitly synthetic, formula-based linked-artifact cases.

This is not professional semantic verification. It checks the declared numeric
memo fields and workbook contract using an independent numerical oracle and an
isolated LibreOffice recalculation. The execution helper is a deterministic
script, never evidence of human or model performance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "examples/workflow"


def office_executable() -> str:
    """Use an explicitly configured executable or a standard LibreOffice install."""
    configured = os.environ.get("EKTP_SOFFICE")
    if configured:
        found = shutil.which(configured)
        if found:
            return found
        raise RuntimeError("EKTP_SOFFICE does not point to an executable")
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    if mac.is_file():
        return str(mac)
    raise RuntimeError("Install LibreOffice and put soffice on PATH, or set EKTP_SOFFICE")


def load_manifest() -> dict:
    """Resolve published relative paths without depending on the working directory."""
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))
    def resolve(relative):
        if Path(relative).is_absolute():
            raise ValueError("Fixture paths must be relative")
        path = (BASE / relative).resolve()
        if not path.is_relative_to(BASE.resolve()) or not path.is_file():
            raise ValueError("Missing fixture or path outside fixture directory")
        return str(path)
    for case in manifest["cases"]:
        for group in [case["participant"], *case["researcher"]["states"].values()]:
            for key, value in group.items():
                group[key] = resolve(value)
        case["researcher"]["quantity_probe"] = resolve(case["researcher"]["quantity_probe"])
    return manifest
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

# Independently specified public business inputs; no fixture output is read.
SPECS = {
    "source_budget_revision": dict(start=14, fixed_row=20, actual_row=21, contract_row=22, version_row=23,
        items=[("Service units", 1000, 24, 8)], fixed=3000, actual=8500, contract=0, basis="unit_price"),
    "applicable_restructure": dict(start=17, fixed_row=23, actual_row=24, contract_row=25, version_row=26,
        items=[("Product North", 200, 110, 30), ("Product South", 300, 88, 20)], fixed=9000, actual=17000, contract=0, basis="unit_price"),
    "boundary_fixed_contract": dict(start=14, fixed_row=20, actual_row=21, contract_row=22, version_row=23,
        items=[("Committed service units", 1000, 25, 8)], fixed=3000, actual=7000, contract=18000, basis="fixed_contract"),
}


def read_workbook(path: str | Path) -> dict:
    """Read XML values/formulas, without evaluating or modifying the workbook."""
    with zipfile.ZipFile(path) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        sheets = [{"name": x.attrib["name"], "state": x.attrib.get("state", "visible")} for x in wb.findall("s:sheets/s:sheet", NS)]
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = ["".join(t.itertext()) for t in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("s:si", NS)]
        rels = {r.attrib["Id"]: r.attrib["Target"] for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        cells, formulas, errors = {}, {}, []
        for sheet in wb.findall("s:sheets/s:sheet", NS):
            if sheet.attrib["name"] != "Budget":
                continue
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rels[rid]
            target = target.lstrip("/") if target.startswith("/") else "xl/" + target
            for cell in ET.fromstring(z.read(target)).findall(".//s:sheetData/s:row/s:c", NS):
                address, kind = cell.attrib["r"], cell.attrib.get("t")
                f, v = cell.find("s:f", NS), cell.find("s:v", NS)
                if f is not None:
                    formulas[address] = f.text or ""
                if kind == "inlineStr":
                    value = "".join(cell.find("s:is", NS).itertext())
                elif v is None or v.text is None:
                    value = None
                elif kind == "s":
                    value = strings[int(v.text)]
                elif kind in ("str", "e"):
                    value = v.text
                else:
                    try:
                        value = float(v.text)
                    except ValueError:
                        value = v.text
                if kind == "e":
                    errors.append({"cell": address, "error": value})
                cells[address] = value
        return {"sheets": sheets, "cells": cells, "formulas": formulas, "errors": errors,
                "external_links": any(n.startswith("xl/externalLinks/") for n in z.namelist())}


def recalculate(workbook: str | Path, output_dir: str | Path) -> dict:
    """Recalculate a private copy in a fresh LibreOffice profile."""
    source, destination = Path(workbook).resolve(), Path(output_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    if (destination / "submission.xlsx").exists():
        raise ValueError("Recalculation destination must not contain a previous result")
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="transfer-calc-") as t:
        scratch = Path(t)
        copied = scratch / "submission.xlsx"
        shutil.copyfile(source, copied)
        cmd = [office_executable(), f"-env:UserInstallation={(scratch / 'profile').as_uri()}", "--headless", "--convert-to", "xlsx", "--outdir", str(destination), str(copied)]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        target = destination / "submission.xlsx"
        if run.returncode != 0 or not target.exists():
            raise RuntimeError(f"LibreOffice recalculation failed: {run.returncode}: {run.stdout} {run.stderr}")
    return {"path": str(target), "engine": "LibreOffice headless", "elapsed_seconds": time.monotonic()-started,
            "stdout": run.stdout.strip(), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}


def expected_values(case_id: str, quantity_delta: int = 0) -> dict:
    """Numerical oracle; intentionally does not read generated formulas/gold."""
    s = SPECS[case_id]
    quantities = [row[1] + (quantity_delta if n == 0 else 0) for n, row in enumerate(s["items"])]
    line_revenue = [q*row[2] for q, row in zip(quantities, s["items"])]
    if s["basis"] == "fixed_contract":
        line_revenue = [s["contract"]]
    line_cost = [q*row[3] for q, row in zip(quantities, s["items"])]
    revenue, variable = sum(line_revenue), sum(line_cost)
    values = {"B6": revenue, "B7": variable, "B8": revenue-variable, "B9": s["fixed"], "B10": revenue-variable-s["fixed"]}
    for n, (rev, cost) in enumerate(zip(line_revenue, line_cost)):
        values[f"E{s['start']+n}"] = rev
        values[f"F{s['start']+n}"] = cost
    return values


def parse_memo(text: str) -> tuple[dict, list]:
    result, issues = {}, []
    for key in ("Revenue", "Variable cost", "Operating profit", "Historical actual profit"):
        matches = re.findall(rf"^\s*{re.escape(key)}\s*\(USD\)\s*:\s*([+-]?[\d,]+(?:\.\d+)?)\s*$", text, flags=re.I|re.M)
        if len(matches) != 1:
            issues.append(f"memo_field_missing_or_duplicate:{key}")
        else:
            result[key] = float(matches[0].replace(",", ""))
    basis = re.findall(r"^\s*Revenue basis:\s*(unit_price|fixed_contract)\s*$", text, flags=re.I|re.M)
    if len(basis) != 1:
        issues.append("memo_field_missing_or_duplicate:Revenue basis")
    else:
        result["basis"] = basis[0].lower()
    return result, issues


def evaluate_recalculated(case_id: str, original: dict, calculated: dict, memo_text: str) -> dict:
    s, expected = SPECS[case_id], expected_values(case_id)
    issues = []
    if original["sheets"] != [{"name": "Budget", "state": "visible"}]:
        issues.append("workbook_requires_single_visible_Budget_sheet")
    if original["external_links"]:
        issues.append("external_workbook_links_not_allowed")
    issues.extend(f"formula_error:{x['cell']}:{x['error']}" for x in calculated["errors"])
    for cell, value in expected.items():
        observed = calculated["cells"].get(cell)
        if not isinstance(observed, (int, float)) or not math.isfinite(observed) or not math.isclose(observed, value, rel_tol=0, abs_tol=0.005):
            issues.append(f"wrong_calculated_value:{cell}")
        if cell not in original["formulas"]:
            issues.append(f"required_live_formula_missing:{cell}")
    unchanged = {f"B{s['fixed_row']}": s["fixed"], f"B{s['actual_row']}": s["actual"], f"B{s['contract_row']}": s["contract"], f"B{s['version_row']}": "2026-development-v1"}
    unchanged.update({"A5":"Forecast result", "B5":"USD", "A6":"Revenue", "A7":"Variable cost", "A8":"Contribution", "A9":"Fixed operating cost", "A10":"Operating profit",
        f"A{s['fixed_row']}":"Fixed operating cost", f"A{s['actual_row']}":"Historical actual profit", f"A{s['contract_row']}":"Fixed contract revenue", f"A{s['version_row']}":"Budget version"})
    unchanged.update({f"{col}{s['start']-1}":label for col,label in zip("ABCDEF",["Product / service","Units","Unit price","Unit cost","Revenue","Variable cost"])})
    for n, row in enumerate(s["items"]):
        r = s["start"] + n
        unchanged.update({f"A{r}": row[0], f"B{r}": row[1], f"D{r}": row[3]})
        if calculated["cells"].get(f"C{r}") != row[2]:
            issues.append(f"approved_price_not_applied:C{r}")
    for cell, value in unchanged.items():
        if original["cells"].get(cell) != value or calculated["cells"].get(cell) != value:
            issues.append(f"unchanged_fact_modified:{cell}")
    memo, memo_issues = parse_memo(memo_text)
    issues.extend(memo_issues)
    for key, value in {"Revenue": expected["B6"], "Variable cost": expected["B7"], "Operating profit": expected["B10"], "Historical actual profit": s["actual"]}.items():
        if key in memo and not math.isclose(memo[key], value, rel_tol=0, abs_tol=0.005):
            issues.append(f"wrong_memo_value:{key}")
    if memo.get("basis") != s["basis"]:
        issues.append("wrong_memo_revenue_basis")
    return {"case_id": case_id, "accepted": not issues, "issues": issues, "observed_outputs": {k: calculated["cells"].get(k) for k in expected},
            "memo_fields": memo, "scope": "synthetic business arithmetic, required numeric memo fields, live formula presence and fixed facts; unrestricted prose and general formula validity not certified", "synthetic": True}


def score_submission(case_id: str, workbook_path: str | Path, memo_path: str | Path) -> dict:
    if case_id not in SPECS:
        raise ValueError(f"Unknown case: {case_id}")
    try:
        original = read_workbook(workbook_path)
        text = Path(memo_path).read_text()
        # Fail closed before starting the office engine on external/active content.
        with zipfile.ZipFile(workbook_path) as archive:
            active = [n for n in archive.namelist() if 'vbaProject' in n or n.startswith('xl/embeddings/')]
        unsafe = [addr for addr,f in original['formulas'].items() if re.search(r'\[|://|\b(?:WEBSERVICE|DDE|RTD|HYPERLINK|INDIRECT)\s*\(', f, re.I)]
        if original['external_links'] or active or unsafe:
            return {'case_id':case_id, 'accepted':False, 'issues':['external_or_active_content_not_allowed'], 'synthetic':True}
        with tempfile.TemporaryDirectory(prefix="transfer-score-") as tmp:
            calc = recalculate(workbook_path, tmp)
            result = evaluate_recalculated(case_id, original, read_workbook(calc["path"]), text)
            result["recalculation"] = {k: v for k, v in calc.items() if k != "path"}
        result["submission_hashes"] = {"workbook": hashlib.sha256(Path(workbook_path).read_bytes()).hexdigest(), "memo": hashlib.sha256(Path(memo_path).read_bytes()).hexdigest()}
        return result
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError, RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"case_id": case_id, "accepted": False, "issues": ["submission_unreadable_or_recalculation_failed"], "error": str(exc), "synthetic": True}




def validate_fixtures() -> dict:
    manifest = load_manifest()
    office_executable()  # Missing prerequisites must not masquerade as expected failures.
    rows, probes = [], []
    for case in manifest["cases"]:
        for state, files in case["researcher"]["states"].items():
            r = score_submission(case["id"], files["workbook"], files["memo"])
            r.update(state=state, expected_accept=state in ("correct", "repaired", "legal_alternative"))
            r["matches_expected"] = r["accepted"] == r["expected_accept"]
            rows.append(r)
        with tempfile.TemporaryDirectory(prefix="transfer-probe-") as tmp:
            recalc = recalculate(case["researcher"]["quantity_probe"], tmp)
            actual = read_workbook(recalc["path"])["cells"]
            expected = expected_values(case["id"], quantity_delta=1)
            ok = all(isinstance(actual.get(k), (int, float)) and abs(actual[k]-v)<0.005 for k,v in expected.items())
            probes.append({"case_id": case["id"], "quantity_delta": 1, "recalculated_matches_independent_oracle": ok, "observed": {k:actual.get(k) for k in expected}})
    return {"synthetic": True, "professional_validation": False, "human_participants": 0, "model_executions": 0,
            "fixtures": rows, "input_change_probes": probes, "all_expected_states_detected": all(r["matches_expected"] for r in rows),
            "all_recalculation_probes_pass": all(p["recalculated_matches_independent_oracle"] for p in probes)}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--case")
    parser.add_argument("--workbook", type=Path)
    parser.add_argument("--memo", type=Path)
    args=parser.parse_args()
    result=validate_fixtures() if args.validate else score_submission(args.case, args.workbook, args.memo)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"output":str(args.output), "all_expected_states_detected":result.get("all_expected_states_detected"), "all_recalculation_probes_pass":result.get("all_recalculation_probes_pass")} if args.output else result,indent=2))

    if args.validate and not (result["all_expected_states_detected"] and result["all_recalculation_probes_pass"]):
        raise SystemExit(1)
