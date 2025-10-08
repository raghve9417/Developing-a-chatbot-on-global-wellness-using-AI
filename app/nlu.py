# app/nlu.py
from typing import List, Optional, Dict, Any
import re
import os
import unicodedata
from difflib import get_close_matches
from transformers import pipeline
import torch

# ✅ DB connection
from app.database import save_chat

# ✅ Import KB loader
from app.kb_loader import HealthKB


def normalize_text(txt: str) -> str:
    """Normalize text for consistent comparison (handles Hindi variations)."""
    return unicodedata.normalize("NFC", txt or "").strip().lower()


class NLU:
    def __init__(self, model_name: str = None):
        preferred = model_name or os.getenv("NLU_MODEL", "typeform/distilbert-base-uncased-mnli")
        self.device = 0 if torch.cuda.is_available() else -1
        try:
            self.clf = pipeline("zero-shot-classification", model=preferred, device=self.device)
        except Exception:
            # fallback model
            self.clf = pipeline("zero-shot-classification", model="facebook/bart-large-mnli", device=self.device)

        self.intents = ["ask_about_symptom", "greet", "goodbye", "thank_you", "other"]

        # Load Knowledge Base (and build normalized symptom list + patterns)
        self.kb = HealthKB()
        self._build_symptom_index()

    def _build_symptom_index(self):
        """Build normalized symptom list + compiled regex patterns (matches against normalized input)."""
        # raw conditions from KB (could be en + hi phrases)
        raw_conditions = self.kb.all_conditions() or []
        # normalize each condition for consistent matching
        self.symptoms = [normalize_text(s) for s in raw_conditions]
        # mapping normalized -> original (first occurrence)
        self._norm_to_raw = {}
        for raw, norm in zip(raw_conditions, self.symptoms):
            if norm not in self._norm_to_raw:
                self._norm_to_raw[norm] = raw

        # compile patterns using the normalized text and match against the normalized user input
        # avoid \b since it does not behave consistently with Devanagari; simple substring/escape is used
        self.symptom_patterns = [re.compile(re.escape(s), flags=re.I) for s in self.symptoms]

    def reload_kb(self):
        """Reload Knowledge Base from disk and rebuild indexes (call this after admin KB edits)."""
        self.kb = HealthKB()
        self._build_symptom_index()
        print("[NLU] Knowledge Base reloaded and symptom index rebuilt.")

    def extract_entities(self, text: str) -> List[str]:
        """
        Detect entities (conditions, greetings, etc.) by:
         - direct KB lookup of the full (normalized) utterance
         - substring / regex matching of normalized KB phrases against normalized input
         - fuzzy matching fallback
        Returns a list of normalized KB keys (matching how KB lookup expects them).
        """
        text = text or ""
        norm_text = normalize_text(text)
        found: List[str] = []

        # 1) direct KB lookup for whole utterance (use normalized text)
        # HealthKB.get_entry expects normalized keys (kb_loader should have normalized them)
        if self.kb.get_entry(norm_text):
            found.append(norm_text)

        # 2) substring/regex search against normalized input
        # iterate compiled patterns linked to normalized symptom strings
        for pat, norm_sym in zip(self.symptom_patterns, self.symptoms):
            if pat.search(norm_text):
                found.append(norm_sym)

        # 3) fuzzy match (only if nothing found) - helpful for small typos
        if not found and norm_text:
            # use the normalized symptom list
            close = get_close_matches(norm_text, self.symptoms, n=1, cutoff=0.7)
            if close:
                found.append(close[0])

        # ensure unique and keep order
        unique_found = []
        for f in found:
            if f not in unique_found:
                unique_found.append(f)
        return unique_found

    def classify_intent(self, text: str) -> Dict[str, Any]:
        """Classify high-level intent (for logging/analytics). Non-blocking — returns default on failure."""
        try:
            res = self.clf(text, self.intents, multi_label=False)
            return {"intent": res["labels"][0], "score": float(res["scores"][0])}
        except Exception:
            return {"intent": "other", "score": 0.4}

    def build_response(self, entities: List[str], lang: str) -> Dict[str, Any]:
        """
        Build response from KB.
        - entities: list of normalized kb keys (strings)
        - lang: "en" or "hi"
        Returns: {"text": ..., "kb_key": <matched normalized key or None>}
        """
        kb_key = None

        if entities:
            parts = []
            for ent_norm in entities:
                # fetch entry using normalized key (kb_loader stores lookup keys normalized)
                entry = self.kb.get_entry(ent_norm, lang=lang)
                if entry:
                    kb_key = ent_norm
                    # direct small responses (greeting / emergency / fallback-like entries) stored as response_{lang}
                    if entry.get(f"response_{lang}"):
                        parts.append(entry.get(f"response_{lang}"))
                    else:
                        # structured health condition response
                        parts.append(
                            f"**{entry.get(f'condition_{lang}') or self._norm_to_raw.get(ent_norm) or ent_norm}**\n\n"
                            f"**Description:** {entry.get(f'description_{lang}', '')}\n\n"
                            f"**Symptoms:** {', '.join(entry.get(f'symptoms_{lang}', []))}\n\n"
                            f"**First Aid:** {entry.get(f'first_aid_{lang}', '')}\n\n"
                            f"**Prevention:** {entry.get(f'prevention_{lang}', '')}\n\n"
                            f"**Note:** {entry.get(f'disclaimer_{lang}', '')}"
                        )
                else:
                    # Entity string looked like a KB key but no entry found (unlikely) -> safe fallback text
                    parts.append(f"I found '{ent_norm}', but I don’t have detailed info. Please consult a healthcare professional if needed.")
            return {"text": "\n\n---\n\n".join(parts), "kb_key": kb_key}

        # No entities found -> use fallback response from KB but mark as failed query by returning kb_key=None
        fallback_entry = self.kb.get_entry("__fallback_1__")
        if fallback_entry:
            fallback_msg = fallback_entry.get(f"response_{lang}", "Sorry, I didn’t understand your query.")
        else:
            fallback_msg = "Sorry, I didn’t understand your query."
        # kb_key None => saved as failed query for later analysis
        return {"text": fallback_msg, "kb_key": None}

    def analyze(self, text: str, user_email: Optional[str] = None) -> Dict[str, Any]:
        """Analyze input, detect intent + entities, fetch KB response, and persist the chat."""
        text = (text or "").strip()
        if not text:
            return {"error": "No text provided."}

        # Auto-detect language
        lang = self.kb.detect_lang(text)

        # Intent classification (used for analytics; not required for KB lookup)
        intent_res = self.classify_intent(text)

        # Entity extraction (returns normalized KB keys)
        entities = self.extract_entities(text)

        # Build response from KB (kb_key will be normalized key or None)
        response_obj = self.build_response(entities, lang)
        response_text = response_obj["text"]
        kb_key = response_obj["kb_key"]

        # Save chat (kb_key None means failed query)
        try:
            save_chat(
                user_message=text,
                bot_response=response_text,
                user_email=user_email,
                metadata={"intent": intent_res.get("intent"), "intent_score": intent_res.get("score")},
                language=lang,
                kb_key=kb_key,
            )
        except Exception as e:
            print(f"[DB ERROR] Could not save chat: {e}")

        return {
            "message": text,
            "intent": intent_res.get("intent"),
            "intent_score": intent_res.get("score"),
            "entities": entities,
            "response": response_text,
            "kb_key": kb_key,
            "language": lang,
        }
