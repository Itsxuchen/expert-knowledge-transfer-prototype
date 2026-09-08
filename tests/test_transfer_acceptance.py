"""Meaningful acceptance and execution checks for the synthetic development set."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from src.transfer_acceptance import (
    BASE, SPECS, evaluate_recalculated, expected_values, parse_memo,
    read_workbook, recalculate, load_manifest, office_executable, score_submission, validate_fixtures,
)


class TransferAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = load_manifest()
        cls.results = validate_fixtures()

    def test_fifteen_required_states_and_three_alternatives(self):
        rows = self.results["fixtures"]
        self.assertEqual(len(rows), 18)
        self.assertEqual(len({(r["case_id"], r["state"]) for r in rows}), 18)
        self.assertTrue(self.results["all_expected_states_detected"], rows)
        for r in rows:
            self.assertEqual(r["accepted"], r["state"] in {"correct", "repaired", "legal_alternative"}, r)

    def test_detects_correct_workbook_with_stale_memo(self):
        for r in self.results["fixtures"]:
            if r["state"] == "local_error":
                self.assertIn("wrong_memo_value:Operating profit", r["issues"])
                self.assertFalse(any(x.startswith("wrong_calculated_value") for x in r["issues"]))

    def test_mutually_consistent_wrong_workbook_and_memo_still_fail(self):
        for r in self.results["fixtures"]:
            if r["state"] == "systematic_error":
                self.assertIn("wrong_calculated_value:B6", r["issues"])
                self.assertIn("wrong_memo_value:Revenue", r["issues"])
                if r["case_id"] == "boundary_fixed_contract":
                    self.assertEqual(r["observed_outputs"]["B6"], 25000)
                    self.assertEqual(r["memo_fields"]["Revenue"], 25000)

    def test_repair_damage_to_historical_fact_is_detected(self):
        for r in self.results["fixtures"]:
            if r["state"] == "repair_damaged":
                cell = "B" + str(SPECS[r["case_id"]]["actual_row"])
                self.assertIn("unchanged_fact_modified:" + cell, r["issues"])

    def test_real_input_change_recalculation(self):
        self.assertTrue(self.results["all_recalculation_probes_pass"])
        for p in self.results["input_change_probes"]:
            base = expected_values(p["case_id"])
            if p["case_id"] == "boundary_fixed_contract":
                self.assertEqual(p["observed"]["B6"], base["B6"])
                self.assertEqual(p["observed"]["B10"], base["B10"]-8)
            else:
                self.assertGreater(p["observed"]["B6"], base["B6"])

    def test_legal_formula_and_text_variants_really_differ(self):
        for c in self.manifest["cases"]:
            correct = c["researcher"]["states"]["correct"]
            alternative = c["researcher"]["states"]["legal_alternative"]
            self.assertNotEqual(read_workbook(correct["workbook"])["formulas"], read_workbook(alternative["workbook"])["formulas"])
            self.assertNotEqual(Path(correct["memo"]).read_text(), Path(alternative["memo"]).read_text())

    def test_participant_directory_has_only_three_materials(self):
        for c in self.manifest["cases"]:
            p = c["participant"]
            self.assertEqual({x.name for x in Path(p["workbook"]).parent.iterdir()}, {"input.xlsx", "memo.md", "instructions.md"})
            original = read_workbook(p["workbook"])
            self.assertEqual(original["sheets"], [{"name": "Budget", "state": "visible"}])
            self.assertFalse(original["external_links"])
            self.assertNotIn("researcher", Path(p["instructions"]).read_text())

    def test_live_formula_contract_does_not_accept_value_only_results(self):
        c = self.manifest["cases"][0]
        p = c["researcher"]["states"]["correct"]
        workbook = read_workbook(p["workbook"])
        calculated = {**workbook, "cells": {**workbook["cells"], **expected_values(c["id"])}}
        removed = {**workbook, "formulas": {k:v for k,v in workbook["formulas"].items() if k != "B10"}}
        score = evaluate_recalculated(c["id"], removed, calculated, Path(p["memo"]).read_text())
        self.assertIn("required_live_formula_missing:B10", score["issues"])

    def test_duplicate_and_missing_memo_fields(self):
        c = self.manifest["cases"][0]
        text = Path(c["researcher"]["states"]["correct"]["memo"]).read_text()
        self.assertEqual(parse_memo(text)[1], [])
        self.assertIn("memo_field_missing_or_duplicate:Revenue", parse_memo(text+"\nRevenue (USD): 24000\n")[1])
        self.assertIn("memo_field_missing_or_duplicate:Revenue", parse_memo(text.replace("Revenue (USD):", "Sales:"))[1])
        self.assertEqual(parse_memo(text.replace("24000.00", "24,000.00"))[0]["Revenue"], 24000)

    def test_hidden_sheet_and_label_change_rejected(self):
        c = self.manifest["cases"][0]
        p = c["researcher"]["states"]["correct"]
        original = read_workbook(p["workbook"])
        calculated = {**original, "cells": {**original["cells"], **expected_values(c["id"])}}
        hidden = {**original, "sheets": [{"name":"Budget", "state":"hidden"}]}
        score = evaluate_recalculated(c["id"], hidden, calculated, Path(p["memo"]).read_text())
        self.assertIn("workbook_requires_single_visible_Budget_sheet", score["issues"])
        bad = {**original, "cells": {**original["cells"], "A6":"Profit"}}
        self.assertIn("unchanged_fact_modified:A6", evaluate_recalculated(c["id"],bad,calculated,Path(p["memo"]).read_text())["issues"])

    def test_unreadable_submission_fails_closed(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)/"bad.xlsx"
            path.write_text("not a workbook")
            result = score_submission("source_budget_revision", path, path)
            self.assertFalse(result["accepted"])



class RecalculationContractTests(unittest.TestCase):
    def test_existing_result_cannot_be_mistaken_for_new_recalculation(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/"submission.xlsx").write_text("stale conversion result")
            with self.assertRaises(ValueError):
                recalculate(Path(tmp)/"nonexistent_source.xlsx", tmp)


if __name__ == "__main__":
    unittest.main()
