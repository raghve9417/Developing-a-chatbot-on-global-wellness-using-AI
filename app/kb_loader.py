# app/kb_loader.py
import json
import unicodedata
from pathlib import Path


def normalize_text(txt: str) -> str:
    """Normalize text for consistent comparison (handles Hindi variations)."""
    return unicodedata.normalize("NFC", txt or "").strip().lower()


class HealthKB:
    def __init__(self, kb_path: str = None):
        base = Path(__file__).resolve().parent
        self.kb_file = kb_path or str(base / "health_kb.json")

        with open(self.kb_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.entries = data
        self.lookup = {}
        self.conditions = []  # ✅ store all conditions (en + hi)

        for entry in data:
            cond_en = normalize_text(entry.get("condition_en", ""))
            cond_hi = normalize_text(entry.get("condition_hi", ""))

            if cond_en:
                self.lookup[cond_en] = entry
                self.conditions.append(cond_en)
            if cond_hi:
                self.lookup[cond_hi] = entry
                self.conditions.append(cond_hi)

        print(f"[HealthKB] Loaded {len(data)} entries ({len(self.conditions)} conditions) from {self.kb_file}")

    def detect_lang(self, text: str) -> str:
        """Detects Hindi if Devanagari characters found, else English"""
        if any("\u0900" <= ch <= "\u097F" for ch in text):
            return "hi"
        return "en"

    def get_entry(self, condition: str, lang: str = "en"):
        """Fetch a KB entry by condition (English or Hindi)."""
        if not condition:
            return None
        condition = normalize_text(condition)
        return self.lookup.get(condition)

    def all_conditions(self):
        """Return all English + Hindi condition phrases for pattern matching."""
        return self.conditions
