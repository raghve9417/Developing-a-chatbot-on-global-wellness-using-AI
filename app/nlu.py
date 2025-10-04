# app/nlu.py
from typing import List, Optional, Dict, Any
import re
import os
import unicodedata
from difflib import get_close_matches

# transformers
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
            self.clf = pipeline("zero-shot-classification", model="facebook/bart-large-mnli", device=self.device)

        # Candidate intents (for logging/analytics)
        self.intents = [
            "ask_about_symptom",
            "greet",
            "goodbye",
            "thank_you",
            "other"
        ]

        # Load Knowledge Base
        self.kb = HealthKB()

        # Symptom/entity list (from JSON)
        self.symptoms = self.kb.all_conditions()
        self.symptom_patterns = [re.compile(re.escape(s), flags=re.I) for s in self.symptoms]

    def extract_entities(self, text: str) -> List[str]:
        """Detect entities (conditions, greetings, etc.) from text by matching JSON keys + fuzzy match."""
        text = text or ""
        norm_text = normalize_text(text)
        found = []

        # ✅ Direct KB lookup
        if self.kb.get_entry(norm_text):
            found.append(norm_text)

        # ✅ Regex search
        for pat, name in zip(self.symptom_patterns, self.symptoms):
            if pat.search(text):
                found.append(name)

        # ✅ Fuzzy matching if nothing found
        if not found:
            close = get_close_matches(norm_text, self.kb.all_conditions(), n=1, cutoff=0.8)
            if close:
                found.append(close[0])

        return list(set(found))  # remove duplicates

    def classify_intent(self, text: str) -> Dict[str, Any]:
        """Classify high-level intent (for logging/analytics)."""
        try:
            res = self.clf(text, self.intents, multi_label=False)
            return {"intent": res["labels"][0], "score": float(res["scores"][0])}
        except Exception:
            return {"intent": "other", "score": 0.4}

    def build_response(self, entities: List[str], lang: str) -> Dict[str, Any]:
        """
        Build response directly from KB.
        Supports both health conditions and direct responses (greetings/thanks/fallbacks).
        """
        kb_key = None

        if entities:
            parts = []
            for ent in entities:
                entry = self.kb.get_entry(ent, lang=lang)
                if entry:
                    kb_key = ent
                    # Case 1: Greeting/thanks/fallback → direct response
                    if entry.get(f"response_{lang}"):
                        parts.append(entry.get(f"response_{lang}"))
                    # Case 2: Health condition → detailed structured answer
                    else:
                        parts.append(
                            f"**{entry.get(f'condition_{lang}') or ent}**\n\n"
                            f"**Description:** {entry.get(f'description_{lang}', '')}\n\n"
                            f"**Symptoms:** {', '.join(entry.get(f'symptoms_{lang}', []))}\n\n"
                            f"**First Aid:** {entry.get(f'first_aid_{lang}', '')}\n\n"
                            f"**Prevention:** {entry.get(f'prevention_{lang}', '')}\n\n"
                            f"**Note:** {entry.get(f'disclaimer_{lang}', '')}"
                        )
                else:
                    parts.append(f"I found {ent}, but I don’t have detailed info. Please consult a doctor if needed.")
            return {"text": "\n\n---\n\n".join(parts), "kb_key": kb_key}

        # If no entity found → fallback 1 from KB
        fallback_entry = self.kb.get_entry("__fallback_1__", lang=lang)
        return {"text": fallback_entry.get(f"response_{lang}", "Sorry, I didn’t understand."), "kb_key": "__fallback_1__"}

    def analyze(self, text: str, user_email: Optional[str] = None) -> Dict[str, Any]:
        """Analyze input, detect intent + entities, fetch KB response."""
        text = (text or "").strip()
        if not text:
            return {"error": "No text provided."}

        # Auto-detect language
        lang = self.kb.detect_lang(text)

        # Step 1: Intent classification (for logging/analytics)
        intent_res = self.classify_intent(text)

        # Step 2: Entity extraction
        entities = self.extract_entities(text)

        # Step 3: Build response from KB
        response_obj = self.build_response(entities, lang)

        response_text = response_obj["text"]
        kb_key = response_obj["kb_key"]

        # ✅ Save into SQLite with language + kb_key
        if user_email:
            try:
                save_chat(
                    user_message=text,
                    bot_response=response_text,
                    user_email=user_email,
                    metadata={"intent_score": intent_res.get("score")},
                    language=lang,
                    kb_key=kb_key
                )
            except Exception as e:
                print(f"[DB ERROR] Could not save conversation: {e}")

        return {
            "message": text,
            "intent": intent_res.get("intent"),
            "intent_score": intent_res.get("score"),
            "entities": entities,
            "response": response_text,
            "kb_key": kb_key,
            "language": lang
        }
