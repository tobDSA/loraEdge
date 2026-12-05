"""Kildekontroll for uttrekk foreslått av språkmodellen."""
from pathlib import Path
import unittest
from unittest.mock import patch

from loraedge import normalize, prepare
from model_first import verified_payload


class ModelFirstTest(unittest.TestCase):
    def setUp(self):
        self.lines = {
            1: {"page": 1, "raw": "Rapportnummer P73100"},
            2: {"page": 1, "raw": "Uttaksdato: 21.07.2030"},
            3: {"page": 1, "raw": "1 Felt-A Blåbær"},
            4: {"page": 1, "raw": "1 Jod-131 <12 Bq/kg"},
        }
        self.reply = {
            "report_id": "P73100", "report_source": 1,
            "samples": [{"sample": 1, "source": 3, "label": "Felt-A", "material": "Blåbær", "note": None,
                         "date": "21.07.2030", "date_source": 2}],
            "results": [{"sample": 1, "source": 4, "analyte": "Jod-131", "raw": "<12",
                         "unit": "Bq/kg", "method": None}],
        }

    def test_new_layout_has_verifiable_source(self):
        payload, rows, _ = verified_payload(self.reply, self.lines, normalize)
        self.assertEqual(payload["fields"][0]["operator"], "<")
        self.assertEqual(payload["fields"][0]["value"], 12)
        self.assertEqual(rows[0]["source"], 4)

    def test_wrong_line_number_can_be_resolved_from_unique_text(self):
        self.reply["report_source"] = 1
        self.lines[1] = {"page": 1, "raw": "Kontrollrapport"}
        self.lines[5] = {"page": 1, "raw": "Rapportnummer P73100"}
        self.reply["samples"][0]["source"] = 4
        _, _, sample_sources = verified_payload(self.reply, self.lines, normalize)
        self.assertEqual(sample_sources[1]["raw"], "1 Felt-A Blåbær")

    def test_missing_operator_is_rejected(self):
        self.reply["results"][0]["raw"] = "12"
        with self.assertRaisesRegex(ValueError, "målegrense"):
            verified_payload(self.reply, self.lines, normalize)

    def test_missing_measurement_is_rejected(self):
        self.lines[5] = {"page": 1, "raw": "1 Kobolt-60 32 Bq/kg"}
        with self.assertRaisesRegex(ValueError, "mulig måleresultat"):
            verified_payload(self.reply, self.lines, normalize)

    def test_known_layout_can_use_rules_after_model_failure(self):
        pdf = Path(__file__).resolve().parents[1] / "dropBox" / "syntetic" / "Rapport_P261107_1_syntetisk_layout.pdf"
        with patch("model_first.request_model", side_effect=ValueError("Testede regler trengs")):
            _, review = prepare(pdf, "unused", "model-first")
        self.assertEqual(review["extraction_path"], "Regler etter modellforsøk")
        self.assertEqual(review["model_first_issue"], "Testede regler trengs")
        self.assertEqual(review["payload"]["fields"][1]["value"], 76)
