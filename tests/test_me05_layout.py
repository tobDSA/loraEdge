"""Regresjoner for prøvelister og resultatrader uten cellekanter."""
from pathlib import Path
import unittest
from unittest.mock import patch

from loraedge import extract

EXAMPLES = Path(__file__).resolve().parents[1] / "dropBox" / "syntetic"


class ME05LayoutTest(unittest.TestCase):
    def extract_report(self, filename):
        with patch("loraedge.ocr", side_effect=AssertionError("Uventet OCR-kall")):
            _, rows, metadata, issues = extract(EXAMPLES / filename)
        self.assertEqual(issues, [])
        return rows, metadata

    def test_tomme_resultatceller_og_rapportreferanse(self):
        rows, metadata = self.extract_report("708878_syntetisk_layout.pdf")
        self.assertEqual(metadata["report_ids"], ["DEMO-0005"])
        self.assertEqual(metadata["sampling_dates"], ["16.05.2030"])
        self.assertEqual(list(metadata["sample_details"]), list(range(1, 11)))
        self.assertEqual([row["raw"] for row in rows],
                         ["<24 Bq/kg vv", "", "<62 Bq/kg vv", "<26 Bq/kg vv", "",
                          "Ikke analysert", "Ikke analysert", "168 ± 17 Bq/kg vv",
                          "282 ± 24 Bq/kg vv", "<19 Bq/kg vv"])

    def test_måleusikkerhet_i_egen_kolonne(self):
        rows, metadata = self.extract_report("VI_PS_2026_21_135_syntetisk_layout.pdf")
        self.assertEqual(metadata["report_ids"], ["DEMO-0004"])
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["raw"], "193 Bq/kg")
        self.assertEqual(rows[0]["cells"][3], "17")
