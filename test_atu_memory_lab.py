import json
import unittest
from pathlib import Path
from dataclasses import replace

from atu_memory_lab import (
    PROFILES, MemoryKey, MemoryLab, catalogue_report, demo, display_label,
)


class ATUMemoryLabTests(unittest.TestCase):
    def test_model_context_and_antenna_isolation(self):
        for model, p in PROFILES.items():
            with self.subTest(model=model):
                lab = MemoryLab()
                keys = [MemoryKey(model, ctx, ant, band, slot)
                        for ctx in p.contexts
                        for ant in range(1, p.antennas + 1)
                        for band in ("10m", "11m")
                        for slot in ("first", "last")]
                for i, key in enumerate(keys):
                    lab.remember(key, str(i))
                restored = MemoryLab.from_json(lab.to_json())
                for i, key in enumerate(keys):
                    self.assertEqual(restored.recall(key), str(i))
                self.assertEqual(restored.to_json(), lab.to_json())

    def test_10m_unchanged_after_11m_edits(self):
        for model, p in PROFILES.items():
            with self.subTest(model=model):
                lab = MemoryLab()
                ten = MemoryKey(model, p.contexts[0], 1, "10m", "example")
                eleven = replace(ten, band="11m")
                lab.remember(ten, "existing")
                self.assertIsNone(lab.recall(eleven))
                for value in ("first", "updated"):
                    lab.remember(eleven, value)
                    self.assertEqual(lab.recall(ten), "existing")
                lab.forget(eleven)
                self.assertEqual(lab.recall(ten), "existing")
                self.assertIsNone(lab.recall(eleven))
                self.assertEqual((display_label(ten), display_label(eleven)), ("10m", "11m"))

    def test_models_never_share_memory(self):
        lab = MemoryLab()
        for model, p in PROFILES.items():
            lab.remember(MemoryKey(model, p.contexts[0], 1, "10m", "example"), model)
        for model, p in PROFILES.items():
            self.assertEqual(lab.recall(MemoryKey(model, p.contexts[0], 1, "10m", "example")), model)

    def test_invalid_keys(self):
        fields = dict(model="2K-FA", context="IN1", antenna=1, band="10m", slot="a")
        for name, value in (("model", "unknown"), ("context", "A"), ("antenna", 0),
                            ("antenna", 7), ("antenna", True), ("band", "12m"),
                            ("slot", ""), ("slot", 1)):
            with self.subTest(field=name, value=value), self.assertRaises(ValueError):
                MemoryKey(**(fields | {name: value}))

    def test_invalid_annotation(self):
        lab = MemoryLab()
        key = MemoryKey("2K-FA", "IN1", 1, "10m", "example")
        for value in (None, [], "", "x" * 201):
            with self.subTest(value=value), self.assertRaises(ValueError):
                lab.remember(key, value)

    def test_duplicate_keys_rejected(self):
        lab = MemoryLab()
        lab.remember(MemoryKey("2K-FA", "IN1", 1, "10m", "example"), "one")
        doc = json.loads(lab.to_json())
        doc["entries"].append(doc["entries"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            MemoryLab.from_json(json.dumps(doc))

    def test_invalid_documents_rejected(self):
        for raw in ("[]", "{}", '{"format":"spe-offline-memory-lab","version":2,"entries":[]}',
                    '{"format":"spe-offline-memory-lab","version":true,"entries":[]}',
                    '{"format":"spe-offline-memory-lab","version":1,"entries":[{}]}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                MemoryLab.from_json(raw)

    def test_catalogue_all_entries(self):
        doc = json.loads(Path(__file__).with_name("firmware_index.json").read_text(encoding="utf-8"))
        result = catalogue_report(doc)
        self.assertEqual(len(result), len(doc["packages"]))
        self.assertEqual(len(result), 27)
        for record in result:
            self.assertTrue(record["lab_profile"])
            self.assertFalse(record["hardware_verified"])
        counts = {model: sum(row["model"] == model for row in result) for model in PROFILES}
        self.assertEqual(counts, {"1K-FA": 0, "2K-FA": 7, "1.3K-FA": 13, "1.5K-FA": 7, "Taurus": 0})

    def test_unknown_package_not_verified(self):
        row = catalogue_report({"packages": [{"filename": "unknown.pk5"}]})[0]
        self.assertFalse(row["lab_profile"])
        self.assertFalse(row["hardware_verified"])

    def test_demo(self):
        result = demo()
        self.assertEqual(set(result), set(PROFILES))
        for row in result.values():
            self.assertTrue(row["10m_unchanged"])
            self.assertTrue(row["11m_independent"])
            self.assertFalse(row["hardware_verified"])


if __name__ == "__main__":
    unittest.main()
