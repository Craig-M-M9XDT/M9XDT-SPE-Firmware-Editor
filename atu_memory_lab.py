"""Offline ATU memory namespace experiment; no firmware or device access."""
from dataclasses import dataclass, asdict
from pathlib import Path
import argparse
import json


@dataclass(frozen=True)
class Profile:
    contexts: tuple[str, ...]
    antennas: int
    evidence: str


PROFILES = {
    "1K-FA": Profile(("IN1", "IN2"), 4, "manual; firmware layout unverified"),
    "2K-FA": Profile(("IN1", "IN2"), 6, "manual; one revision researched"),
    "1.3K-FA": Profile(("A", "B"), 4, "third-series manual; earlier revisions unverified"),
    "1.5K-FA": Profile(("A", "B"), 4, "first/third-series manuals; layout unverified"),
    "Taurus": Profile(("A", "B"), 4, "manual; firmware layout unverified"),
}
PACKAGE_FAMILIES = {"pk1": "2K-FA", "pk2": "1.3K-FA", "pk3": "1.5K-FA"}
BANDS = ("10m", "11m")


@dataclass(frozen=True, order=True)
class MemoryKey:
    model: str
    context: str
    antenna: int
    band: str
    slot: str

    def __post_init__(self):
        profile = PROFILES.get(self.model)
        if profile is None or self.context not in profile.contexts:
            raise ValueError("Unknown model or memory context")
        if type(self.antenna) is not int or not 1 <= self.antenna <= profile.antennas:
            raise ValueError("Unknown antenna")
        if self.band not in BANDS:
            raise ValueError("Unknown display band")
        if type(self.slot) is not str or not self.slot or len(self.slot) > 40:
            raise ValueError("Slot must be a non-empty synthetic identifier")


class MemoryLab:
    """Stores only synthetic annotations, never relay states or tuning values."""

    def __init__(self):
        self._entries = {}

    def remember(self, key: MemoryKey, annotation: str):
        if not isinstance(key, MemoryKey):
            raise TypeError("Expected MemoryKey")
        if type(annotation) is not str or not annotation or len(annotation) > 200:
            raise ValueError("Expected a short, non-empty annotation")
        self._entries[key] = annotation

    def recall(self, key: MemoryKey):
        return self._entries.get(key)

    def forget(self, key: MemoryKey):
        self._entries.pop(key, None)

    def to_json(self):
        return json.dumps({
            "format": "spe-offline-memory-lab",
            "version": 1,
            "entries": [{"key": asdict(k), "annotation": v}
                        for k, v in sorted(self._entries.items())],
        }, indent=2, sort_keys=True)

    @classmethod
    def from_json(cls, raw):
        doc = json.loads(raw)
        if (not isinstance(doc, dict)
                or set(doc) != {"format", "version", "entries"}
                or doc["format"] != "spe-offline-memory-lab"
                or type(doc["version"]) is not int or doc["version"] != 1
                or not isinstance(doc["entries"], list)):
            raise ValueError("Unsupported laboratory document")
        lab = cls()
        for entry in doc["entries"]:
            if not isinstance(entry, dict) or set(entry) != {"key", "annotation"}:
                raise ValueError("Invalid entry")
            try:
                key = MemoryKey(**entry["key"])
            except TypeError as exc:
                raise ValueError("Invalid key") from exc
            if key in lab._entries:
                raise ValueError("Duplicate memory key")
            lab.remember(key, entry["annotation"])
        return lab


def display_label(key: MemoryKey) -> str:
    """An application-side label only; never a device status or permission."""
    return key.band


def catalogue_report(document):
    """Classifies catalogue metadata only; does not read firmware packages."""
    result = []
    for entry in document["packages"]:
        suffix = entry["filename"].rsplit(".", 1)[-1].lower()
        family = PACKAGE_FAMILIES.get(suffix)
        result.append({
            "filename": entry["filename"],
            "model": family or "unknown",
            "source_class": entry.get("source_class", "unknown"),
            "lab_profile": family in PROFILES,
            "hardware_verified": False,
        })
    return result


def demo():
    report = {}
    for model, profile in PROFILES.items():
        lab = MemoryLab()
        ten = MemoryKey(model, profile.contexts[0], 1, "10m", "example")
        eleven = MemoryKey(model, profile.contexts[0], 1, "11m", "example")
        lab.remember(ten, "original 10m example")
        before = lab.recall(ten)
        lab.remember(eleven, "independent 11m example")
        restored = MemoryLab.from_json(lab.to_json())
        report[model] = {
            "display_labels": [display_label(ten), display_label(eleven)],
            "10m_unchanged": restored.recall(ten) == before,
            "11m_independent": restored.recall(eleven) == "independent 11m example",
            "evidence": profile.evidence,
            "hardware_verified": False,
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", type=Path, help="Read firmware_index.json metadata")
    args = parser.parse_args()
    report = (catalogue_report(json.loads(args.catalogue.read_text(encoding="utf-8")))
              if args.catalogue else demo())
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
