"""Regresjonstest for laboratorierapporter med prøvenummer per avsnitt."""
from pathlib import Path
import unittest
from unittest.mock import patch

from loraedge import prepare

EXAMPLES = Path(__file__).resolve().parents[1] / "dropBox" / "syntetic"


class LabLayoutTest(unittest.TestCase):
    def prepare_report(self, filename):
        with patch("loraedge.model_extract", side_effect=AssertionError("Uventet modellkall")):
            _, review = prepare(EXAMPLES / filename, "unused")
        self.assertEqual(review["issues"], [])
        self.assertIsNotNone(review["payload"])
        return review

    def test_melk_med_prøveopplysninger_i_spalter(self):
        review = self.prepare_report("Rapport_P261107_1_syntetisk_layout.pdf")
        payload = review["payload"]
        self.assertEqual(payload["report_id"], "DEMO0002")
        self.assertEqual([row["material"] for row in payload["samples"]],
                         ["Melk og melkeprodukter", "Melk og melkeprodukter"])
        self.assertEqual(
            [(row["sample"], row["period"], row["operator"], row["value"], row["unit"], row["uncertainty"])
             for row in payload["fields"]],
            [(1, "2030-05-08", "<", 21, "Bq/kg", None), (2, "2030-05-10", "=", 76, "Bq/kg", "±11")],
        )

    def test_geitemelk_med_fotnotetall(self):
        review = self.prepare_report("Rapport_P2609482_1_syntetisk_layout.pdf")
        self.assertEqual(
            [(row["field"], row["operator"], row["value"], row["accredited"])
             for row in review["payload"]["fields"]],
            [("Cesium 137", "<", 18, False), ("Cesium 137", "=", 27, False)],
        )

    def test_prøveavsnitt_over_flere_sider(self):
        review = self.prepare_report("Rapport_P2610835_1_syntetisk_layout.pdf")
        self.assertEqual([row["sample"] for row in review["payload"]["fields"]], list(range(1, 23)))
        self.assertEqual(sorted({row["page"] for row in review["sources"]}), list(range(1, 9)))
        self.assertIsNone(review["requires_check"])  # Prøve-ID står ved hver enkelt tabell.


if __name__ == "__main__":
    unittest.main()
