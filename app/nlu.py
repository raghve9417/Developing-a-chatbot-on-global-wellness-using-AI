# app/nlu.py
from typing import List, Optional, Dict, Any
import re
import os

# transformers
from transformers import pipeline
import torch

# ✅ NEW: import db connection
from app.database import get_conn

class NLU:
    def __init__(self, model_name: str = None):
        preferred = model_name or os.getenv("NLU_MODEL", "typeform/distilbert-base-uncased-mnli")
        self.device = 0 if torch.cuda.is_available() else -1
        try:
            self.clf = pipeline("zero-shot-classification", model=preferred, device=self.device)
        except Exception:
            self.clf = pipeline("zero-shot-classification", model="facebook/bart-large-mnli", device=self.device)

        # Candidate intents
        self.intents = [
            "ask_about_symptom",
            "query_first_aid",
            "ask_about_wellness_tip",
            "greet",
            "goodbye",
            "thank_you",
            "other"
        ]

        # Expanded symptom keywords
        self.symptoms = [
            "headache","fever","cough","cold","stomachache","nausea","dizziness","fatigue","sore throat","back pain",
            "insomnia","anxiety","stress","allergy","rash","burn","cut","bleeding","sprain","fracture","chest pain",
            "shortness of breath","vomiting","diarrhea","constipation","indigestion","heartburn","toothache","ear pain",
            "eye strain","red eyes","conjunctivitis","asthma","bronchitis","flu","sinus infection","migraine","hypertension",
            "low blood pressure","diabetes","dehydration","sunburn","acne","eczema","psoriasis","hair loss","urinary infection",
            "kidney stone","gallstone","arthritis","joint pain","muscle cramp","sciatica","numbness","tingling","swelling",
            "jaundice","hepatitis","cold sore","mouth ulcer","throat infection","tonsillitis","appendicitis","pneumonia",
            "menstrual cramps","irregular periods","pregnancy symptom","motion sickness","heat stroke","food poisoning",
            "depression","panic attack","palpitations","overweight","obesity","underweight","malnutrition","anemia","cancer",
            "tumor","fracture","epilepsy","seizure","stroke","paralysis","dementia","alzheimer","parkinson","tb","malaria",
            "dengue","chikungunya","covid","cholera","typhoid","worms","skin infection","fungal infection","yeast infection",
            "hemorrhoids","varicose veins","gastritis","peptic ulcer","hernia","frostbite","hypothermia","snake bite"
        ]
        self.symptom_patterns = [re.compile(r"\b" + re.escape(s) + r"\b", flags=re.I) for s in self.symptoms]

        # Expanded Knowledge Base (100+ entries)
        self.kb = {
            "headache": "Rest in a quiet room, hydrate well, and consider OTC pain relief. Persistent headaches require medical check-up.",
            "fever": "Monitor your temperature, drink fluids, and rest. If fever > 38.5°C or lasts >48 hrs, see a doctor.",
            "cough": "Warm fluids, honey, and steam inhalation can help. Severe or long-lasting cough needs medical care.",
            "cold": "Stay warm, drink fluids, and rest. Over-the-counter decongestants may help.",
            "stomachache": "Avoid spicy food, drink warm water. If pain is severe or persistent, seek medical advice.",
            "nausea": "Sip clear fluids, eat bland foods, and rest. If severe or with vomiting, consult a doctor.",
            "dizziness": "Sit or lie down immediately. Hydrate and avoid sudden movements. If recurrent, consult a doctor.",
            "fatigue": "Maintain regular sleep, eat balanced meals, and exercise. Persistent fatigue needs medical check-up.",
            "sore throat": "Warm saltwater gargle, lozenges, and rest. If pain is severe or with fever, seek medical help.",
            "back pain": "Maintain proper posture, gentle stretching, and apply heat/cold packs. Persistent pain needs doctor’s evaluation.",
            "insomnia": "Avoid caffeine before sleep, maintain sleep hygiene, and reduce screen time.",
            "anxiety": "Deep breathing, meditation, and physical activity help. Seek therapy if severe.",
            "stress": "Practice relaxation techniques, yoga, and take regular breaks.",
            "allergy": "Avoid allergens, use antihistamines. Severe allergy (anaphylaxis) requires emergency treatment.",
            "rash": "Keep skin clean, avoid scratching. If spreading or severe, see a dermatologist.",
            "burn": "Cool with running water for 10–20 min. Do not apply ice or butter. Cover with sterile gauze.",
            "cut": "Clean with water, apply antiseptic, and cover with bandage. Deep cuts may need stitches.",
            "bleeding": "Apply pressure with clean cloth. Elevate the area. Seek emergency help if bleeding doesn’t stop.",
            "sprain": "Rest, ice, compression, elevation (RICE method).",
            "fracture": "Immobilize the area, avoid movement, seek immediate medical care.",
            "chest pain": "Can be serious (heart issue). Sit, rest, and call emergency services immediately.",
            "shortness of breath": "Sit upright, loosen clothing, take slow breaths. If severe, call emergency help.",
            "vomiting": "Sip clear fluids, avoid solid food temporarily. Persistent vomiting requires medical check-up.",
            "diarrhea": "Drink ORS/electrolytes, avoid oily food. If severe or with blood, seek medical advice.",
            "constipation": "Eat fiber-rich food, drink water, and exercise regularly.",
            "indigestion": "Eat small meals, avoid spicy foods, and stay upright after meals.",
            "heartburn": "Avoid fatty/spicy foods, eat smaller meals, and elevate head while sleeping.",
            "toothache": "Rinse with warm salt water, use clove oil. Dentist consultation required if pain persists.",
            "ear pain": "Warm compress may help. Do not insert objects in ear. Consult ENT if severe.",
            "eye strain": "Follow 20-20-20 rule: every 20 min, look 20 ft away for 20 seconds.",
            "red eyes": "Could be irritation or infection. Use lubricating drops, avoid rubbing.",
            "conjunctivitis": "Keep eyes clean, avoid touching eyes, use prescribed drops.",
            "asthma": "Use prescribed inhaler, avoid triggers, seek help if breathing worsens.",
            "bronchitis": "Rest, stay hydrated, and avoid smoke. Persistent cough requires doctor’s care.",
            "flu": "Rest, hydrate, and take paracetamol for fever. If breathing difficulty occurs, seek medical care.",
            "sinus infection": "Steam inhalation, warm compresses, and hydration may help.",
            "migraine": "Rest in a dark quiet room, stay hydrated, use cold compress. Consult doctor if frequent.",
            "hypertension": "Reduce salt intake, exercise, and take prescribed medication.",
            "low blood pressure": "Drink fluids, eat small frequent meals, avoid sudden standing.",
            "diabetes": "Monitor sugar levels, eat balanced diet, exercise, and take prescribed meds.",
            "dehydration": "Drink water, ORS, and avoid excessive heat.",
            "sunburn": "Cool compress, aloe vera gel, and stay hydrated.",
            "acne": "Clean face gently, avoid oily creams, and use medicated gels if needed.",
            "eczema": "Moisturize regularly, avoid harsh soaps, and use prescribed ointments.",
            "psoriasis": "Moisturize skin, avoid triggers, and follow dermatologist’s advice.",
            "hair loss": "Balanced diet, avoid stress, and consult dermatologist if excessive.",
            "urinary infection": "Drink plenty of water, cranberry juice may help. Consult doctor for antibiotics.",
            "kidney stone": "Drink fluids, use pain relief. Large stones require medical removal.",
            "gallstone": "Avoid fatty foods. Severe pain requires medical attention.",
            "arthritis": "Gentle exercise, maintain weight, and use prescribed medication.",
            "joint pain": "Rest, cold packs, and gentle stretching.",
            "muscle cramp": "Stretch gently, massage, and hydrate.",
            "sciatica": "Stretching, posture correction, and physiotherapy may help.",
            "numbness": "Can indicate nerve issues. Avoid prolonged pressure, consult doctor.",
            "tingling": "Can be due to nerve compression or deficiency. Seek evaluation if persistent.",
            "swelling": "Elevate the part, apply cold compress. Persistent swelling needs medical check.",
            "jaundice": "Yellow eyes/skin need urgent medical check — could indicate liver disease.",
            "hepatitis": "Viral liver infection — requires medical tests and treatment.",
            "cold sore": "Caused by herpes virus. Keep area clean, avoid sharing items.",
            "mouth ulcer": "Avoid spicy food, use mouth gels, and maintain oral hygiene.",
            "throat infection": "Gargle with warm salt water, take rest, and hydrate.",
            "tonsillitis": "Warm fluids, lozenges, and medical evaluation if severe.",
            "appendicitis": "Severe right lower abdominal pain needs emergency medical surgery.",
            "pneumonia": "Cough, fever, breathing issues — requires antibiotics and medical care.",
            "menstrual cramps": "Warm compress, light exercise, and pain relievers may help.",
            "irregular periods": "Can be due to stress, PCOS, or other causes. Needs medical advice.",
            "pregnancy symptom": "Consult gynecologist for proper care and vitamins.",
            "motion sickness": "Sit facing forward, fresh air, ginger tea may help.",
            "heat stroke": "Move to a cool place, hydrate, and seek emergency care.",
            "food poisoning": "Rest, hydrate, avoid solid foods temporarily. Severe cases need medical care.",
            "depression": "Seek counseling, maintain routine, stay active. Medical help may be needed.",
            "panic attack": "Slow deep breathing, grounding techniques help. Seek therapy if recurrent.",
            "palpitations": "Avoid caffeine, rest, and consult doctor if frequent.",
            "overweight": "Balanced diet, portion control, and regular exercise.",
            "obesity": "Seek nutritionist advice, exercise, and consider medical options.",
            "underweight": "High-calorie balanced meals, strength training, and medical check if persistent.",
            "malnutrition": "Nutrient-rich diet and supplements may be needed.",
            "anemia": "Iron-rich foods (spinach, beans). Severe anemia requires supplements.",
            "cancer": "Varies by type. Needs urgent medical evaluation.",
            "tumor": "Any lump needs medical examination and tests.",
            "epilepsy": "Take prescribed medication, avoid triggers, seek emergency help during seizures.",
            "seizure": "Lay person on side, keep airway clear, do not insert anything in mouth.",
            "stroke": "Sudden weakness, slurred speech = emergency! Call ambulance immediately.",
            "paralysis": "Could be due to stroke or injury — needs urgent hospital care.",
            "dementia": "Memory support, safe environment, medical supervision.",
            "alzheimer": "Regular care, cognitive exercises, medical management.",
            "parkinson": "Regular medication, physiotherapy, and neurologist care.",
            "tb": "Persistent cough with blood requires urgent TB test and treatment.",
            "malaria": "Fever with chills, sweating — needs blood test and medication.",
            "dengue": "High fever, body pain, bleeding gums — seek urgent care.",
            "chikungunya": "High fever, joint pain — rest, hydrate, seek doctor.",
            "covid": "Fever, cough, breathlessness — isolate and get tested.",
            "cholera": "Severe watery diarrhea — hydrate immediately, seek urgent care.",
            "typhoid": "Prolonged fever, abdominal pain — requires antibiotics.",
            "worms": "Stomach pain, itching — needs deworming tablets.",
            "skin infection": "Keep clean, apply antiseptic. Severe cases need antibiotics.",
            "fungal infection": "Antifungal cream, keep area dry.",
            "yeast infection": "Avoid sugar, use antifungal cream/medication.",
            "hemorrhoids": "High-fiber diet, sitz bath, ointments.",
            "varicose veins": "Elevate legs, compression stockings.",
            "gastritis": "Avoid alcohol/spicy food, eat smaller meals.",
            "peptic ulcer": "Avoid NSAIDs, take antacids or prescribed meds.",
            "hernia": "Visible bulge — needs surgical consultation.",
            "frostbite": "Warm gradually, don’t rub skin. Seek medical care.",
            "hypothermia": "Warm clothing, shelter, emergency medical help.",
            "snake bite": "Keep still, immobilize limb, go to hospital immediately."
        }

        self.fallbacks = [
            "I can help with symptom advice, first-aid tips, and general wellness suggestions. Could you describe your symptom or question?",
            "Sorry, I didn't understand that. Could you rephrase or tell me if this is about a symptom, first aid, or wellness tip?"
        ]

    def extract_entities(self, text: str) -> List[str]:
        text = text or ""
        found = []
        for pat, name in zip(self.symptom_patterns, self.symptoms):
            if pat.search(text):
                found.append(name)
        return found

    def classify_intent(self, text: str) -> Dict[str, Any]:
        try:
            res = self.clf(text, self.intents, multi_label=False)
            return {"intent": res["labels"][0], "score": float(res["scores"][0])}
        except Exception:
            lo = text.lower()
            if any(w in lo for w in ["hi","hello","hey"]):
                return {"intent": "greet", "score": 0.9}
            if any(w in lo for w in ["bye","goodbye","see you"]):
                return {"intent": "goodbye", "score": 0.9}
            return {"intent": "other", "score": 0.4}

    def build_response(self, intent: str, entities: List[str], raw_text: str, user_email: Optional[str]=None) -> str:
        if intent == "ask_about_symptom":
            if entities:
                parts = []
                for ent in entities:
                    if ent in self.kb:
                        parts.append(f"For *{ent}*: {self.kb[ent]}")
                    else:
                        parts.append(f"I found {ent}. Try rest, hydration, and monitor symptoms. If it continues, consult a doctor.")
                return " ".join(parts)
            else:
                return "Could you tell me which symptom you're experiencing (e.g., headache, fever, cough)?"

        if intent == "query_first_aid":
            return "For first aid, please tell me the situation briefly (e.g., bleeding, burns, choking). I can give general steps."

        if intent == "ask_about_wellness_tip":
            return "Try short daily habits: 20-minute walks, mindfulness for 5 minutes, regular sleep schedule, and staying hydrated."

        if intent == "greet":
            return "Hi! I'm the Global Wellness assistant. How can I help you today?"

        if intent == "thankyou":
            return "You're welcome — glad to help!"

        if intent == "goodbye":
            return "Take care! If you need anything else, come back anytime."

        return self.fallbacks[0]

    def analyze(self, text: str, user_email: Optional[str] = None) -> Dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return {"error": "No text provided."}

        intent_res = self.classify_intent(text)
        entities = self.extract_entities(text)
        response = self.build_response(intent_res.get("intent", "other"), entities, text, user_email=user_email)

        # ✅ NEW: save into SQLite
        if user_email:
            try:
                conn = get_conn()
                with conn:
                    conn.execute(
                        """
                        INSERT INTO chat_history (user_email, user_message, bot_response, intent, entities)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            user_email,
                            text,
                            response,
                            intent_res.get("intent"),
                            ", ".join(entities) if entities else None
                        ),
                    )
            except Exception as e:
                print(f"[DB ERROR] Could not save conversation: {e}")

        return {
            "message": text,
            "intent": intent_res.get("intent"),
            "intent_score": intent_res.get("score"),
            "entities": entities,
            "response": response
        }
