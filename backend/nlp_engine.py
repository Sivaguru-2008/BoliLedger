import re
import difflib
from typing import Dict, Any, List, Tuple, Optional

TAMIL_DIGITS = str.maketrans("௦௧௨௩௪௫௬௭௮௯", "0123456789")
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Spoken Indian Hindi/Hinglish & Marathi number phrases -> digits
HINDI_NUMBER_PHRASES = [
    (r"\bbaais\s+hazar\b|\bbais\s+hazar\b|बावीस\s+हजार", "22000"),
    (r"\bbaais\s+sau\s+chalis\b|\bbais\s+sau\s+chalis\b|बावीसशे\s+चाळीस", "2240"),
    (r"\bbaais\s+sau\s+pachas\b|\bbais\s+sau\s+pachas\b|बावीसशे\s+पन्नास", "2250"),
    (r"\bbaais\s+sau\b|\bbais\s+sau\b|बावीसशे", "2200"),
    (r"\bteyis\s+sau\b|\bteis\s+sau\b|तेवीसशे", "2300"),
    (r"\bchaubis\s+sau\b|चोवीसशे", "2400"),
    (r"\bpachis\s+sau\b|पंचवीसशे", "2500"),
    (r"\batharah\s+sau\b|\bathaara\s+sau\b|अठराशे", "1800"),
    (r"\bunnis\s+sau\b|एकोणीसशे", "1900"),
    (r"\bpandrah\s+sau\b|पंधराशे", "1500"),
    (r"\bsolah\s+sau\b|सोळाशे", "1600"),
    (r"\bsatrah\s+sau\b|सतराशे", "1700"),
    (r"\bek\s+hazar\s+aath\s+sau\b", "1800"),
    (r"\bchar\s+hazar\s+paanch\s+sau\b|\bchar\s+hazar\s+panch\s+sau\b|पंचेचाळीसशे|चार\s+हजार\s+पाचशे", "4500"),
    (r"\bsaade\s+ikkis\b|\bsade\s+ikkis\b|साडे\s+एकवीस", "21.5"),
    (r"\bikkis\b|एकवीस", "21"),
    (r"\bbyalis\b|\bbayalis\b|बयाळीस|बेचाळीस", "42"),
    (r"\bpaintis\b|\bpentis\b|पस्तीस", "35"),
    (r"\bsaath\b|साठ", "60"),
    (r"\bchaudah\b|\bchoda\b|चौदा", "14"),
    (r"\bpandrah\b|पंधरा", "15"),
    (r"\bsolah\b|सोळा", "16"),
    (r"\bdo\s+kilo\b|दोन\s+किलो", "2 kilo"),
    (r"\bteen\s+kilo\b|तीन\s+किलो", "3 kilo"),
    (r"\bek\s+kilo\b|एक\s+किलो", "1 kilo"),
    (r"\bpaanch\s+kilo\b|\bpanch\s+kilo\b|पाच\s+किलो", "5 kilo"),
]

# Pre-split common joined Tamil compound number words before token parsing
TAMIL_COMPOUND_SPLITS = [
    ("இருபத்தொன்றரை", "இருபத்தி ஒன்று அரை"),
    ("இருபத்தொன்னரை", "இருபத்தி ஒன்று அரை"),
    ("இருபத்தி ஒன்னரை", "இருபத்தி ஒன்று அரை"),
    ("இருபத்தி ஒன்றரை", "இருபத்தி ஒன்று அரை"),
    ("இருபத்திரண்டாயிரம்", "இருபத்தி இரண்டு ஆயிரம்"),
    ("இருபத்திரண்டு", "இருபத்தி இரண்டு"),
    ("இருபத்தொன்று", "இருபத்தி ஒன்று"),
    ("இருபத்தொன்னு", "இருபத்தி ஒன்று"),
    ("நாற்பத்திரண்டு", "நாற்பத்தி இரண்டு"),
    ("நாப்பத்திரெண்டு", "நாற்பத்தி இரண்டு"),
    ("முப்பத்தைந்து", "முப்பத்தி ஐந்து"),
    ("முப்பத்தஞ்சு", "முப்பத்தி ஐந்து"),
    ("ஒன்றரை", "ஒன்று அரை"),
    ("ஒன்னரை", "ஒன்று அரை"),
    ("irupathi onnarai", "irupathi onnu arai"),
    ("iruvathi onnarai", "irupathi onnu arai"),
    ("irupathi rendayiram", "irupathi rendu aayiram"),
    ("iruvathi rendayiram", "irupathi rendu aayiram"),
    ("onnarai", "onnu arai"),
]

TAMIL_NUMBER_WORDS: Dict[str, int] = {
    # Units 1-9 (Tamil & Tanglish)
    "ஒன்று": 1, "ஒன்னு": 1, "ஒரு": 1, "ஓர்": 1, "onnu": 1, "ondru": 1, "oru": 1,
    "இரண்டு": 2, "ரெண்டு": 2, "இரு": 2, "rendu": 2, "irandu": 2, "erandu": 2,
    "மூன்று": 3, "மூணு": 3, "moonu": 3, "moondru": 3,
    "நான்கு": 4, "நாலு": 4, "naalu": 4, "naangu": 4,
    "ஐந்து": 5, "அஞ்சு": 5, "anju": 5, "aindhu": 5, "ainthu": 5,
    "ஆறு": 6, "aaru": 6,
    "ஏழு": 7, "ezhu": 7, "elu": 7,
    "எட்டு": 8, "ettu": 8,
    "ஒன்பது": 9, "onpathu": 9, "onbadhu": 9,
    # 10-19
    "பத்து": 10, "pathu": 10, "paththu": 10,
    "பதினொன்று": 11, "பதினொன்னு": 11, "pathinonnu": 11, "pathinondru": 11,
    "பன்னிரண்டு": 12, "பன்னெண்டு": 12, "pannirendu": 12, "pannendu": 12,
    "பதிமூன்று": 13, "பதிமூணு": 13, "pathimoonu": 13, "pathimoondru": 13,
    "பதினான்கு": 14, "பதினாலு": 14, "pathinaalu": 14, "pathinalu": 14, "pathinaangu": 14,
    "பதினைந்து": 15, "பதினஞ்சு": 15, "pathinanju": 15, "pathinaindhu": 15,
    "பதினாறு": 16, "pathinaaru": 16, "pathinaru": 16,
    "பதினேழு": 17, "pathinezhu": 17, "pathinelu": 17,
    "பதினெட்டு": 18, "pathinettu": 18,
    "பத்தொன்பது": 19, "pathonpathu": 19, "pathonbadhu": 19,
    # Tens 20-90
    "இருபது": 20, "இருபத்தி": 20, "இருவத்தி": 20, "இருவது": 20,
    "irupathu": 20, "irupathi": 20, "iruvathu": 20, "iruvathi": 20, "irubathu": 20, "irubathi": 20, "irupadhu": 20,
    "முப்பது": 30, "முப்பத்தி": 30, "muppathu": 30, "muppathi": 30, "muppadhu": 30,
    "நாற்பது": 40, "நாற்பத்தி": 40, "நாப்பது": 40, "நாப்பத்தி": 40,
    "naarpadhu": 40, "naarpathi": 40, "naapathu": 40, "naapathi": 40, "narpadhu": 40,
    "ஐம்பது": 50, "ஐம்பத்தி": 50, "அம்பது": 50, "அம்பத்தி": 50,
    "aimpathu": 50, "aimpathi": 50, "ambathu": 50, "ambathi": 50,
    "அறுபது": 60, "அறுபத்தி": 60, "arupathu": 60, "arupathi": 60, "arubathu": 60,
    "எழுபது": 70, "எழுபத்தி": 70, "ezhupathu": 70, "ezhupathi": 70, "elupathu": 70,
    "எண்பது": 80, "எண்பத்தி": 80, "enpathu": 80, "enpathi": 80, "enbadhu": 80,
    "தொண்ணூறு": 90, "தொண்ணூற்று": 90, "thonnooru": 90, "thonnootru": 90,
    # Hundreds 100-900
    "நூறு": 100, "நூற்று": 100, "nooru": 100, "nootru": 100, "noothu": 100,
    "இருநூறு": 200, "இருநூற்று": 200, "irunooru": 200, "irunootru": 200, "irunoothu": 200,
    "முன்னூறு": 300, "முன்னூற்று": 300, "munnooru": 300, "munnootru": 300, "munnoothu": 300,
    "நானூறு": 400, "நானூற்று": 400, "naanooru": 400, "naanootru": 400, "naanoothu": 400,
    "ஐநூறு": 500, "ஐந்நூறு": 500, "ஐநூற்று": 500, "ஐந்நூற்று": 500,
    "ainooru": 500, "ainoothu": 500, "ainnoothu": 500, "ainnootru": 500,
    "அறுநூறு": 600, "அறுநூற்று": 600, "arunooru": 600, "arunoothu": 600, "arunootru": 600,
    "எழுநூறு": 700, "எழுநூற்று": 700, "ezhunooru": 700, "ezhunoothu": 700, "elunooru": 700,
    "எண்ணூறு": 800, "எண்ணூற்று": 800, "ennooru": 800, "ennoothu": 800, "ennootru": 800,
    "தொள்ளாயிரம்": 900, "தொள்ளாயிரத்து": 900, "thollayiram": 900, "thollayirathu": 900,
    # Compound Thousands 1000-9000
    "ஓராயிரம்": 1000, "ஓராயிரத்து": 1000, "orayiram": 1000, "orayirathu": 1000,
    "இரண்டாயிரம்": 2000, "இரண்டாயிரத்து": 2000, "ரெண்டாயிரம்": 2000, "ரெண்டாயிரத்து": 2000,
    "irandayiram": 2000, "irandayirathu": 2000, "rendayiram": 2000, "rendayirathu": 2000,
    "மூவாயிரம்": 3000, "மூவாயிரத்து": 3000, "மூணாயிரம்": 3000, "மூணாயிரத்து": 3000,
    "moovayiram": 3000, "moovayirathu": 3000, "moonayiram": 3000, "moonayirathu": 3000,
    "நான்காயிரம்": 4000, "நான்காயிரத்து": 4000, "நாலாயிரம்": 4000, "நாலாயிரத்து": 4000,
    "naangayiram": 4000, "naangayirathu": 4000, "naalayiram": 4000, "naalayirathu": 4000, "nalayiram": 4000, "nalayirathu": 4000,
    "ஐந்தாயிரம்": 5000, "ஐந்தாயிரத்து": 5000, "அஞ்சாயிரம்": 5000, "அஞ்சாயிரத்து": 5000,
    "ainthayiram": 5000, "ainthayirathu": 5000, "anjayiram": 5000, "anjayirathu": 5000,
    "ஆறாயிரம்": 6000, "ஆறாயிரத்து": 6000, "aarayiram": 6000, "aarayirathu": 6000,
    "ஏழாயிரம்": 7000, "ஏழாயிரத்து": 7000, "ezhayiram": 7000, "ezhayirathu": 7000,
    "எட்டாயிரம்": 8000, "எட்டாயிரத்து": 8000, "ettayiram": 8000, "ettayirathu": 8000,
    "ஒன்பதாயிரம்": 9000, "ஒன்பதாயிரத்து": 9000, "onpathayiram": 9000, "onpathayirathu": 9000,
}

TAMIL_THOUSAND_WORDS = {"ஆயிரம்", "ஆயிரத்து", "aayiram", "aayirathu", "ayiram", "ayirathu"}
TAMIL_HALF_WORDS = {"அரை", "arai"}


def _format_num(val: float) -> str:
    return str(int(val)) if val == int(val) else str(round(val, 2))


def _normalize_tamil_numbers(s: str) -> str:
    """Convert spoken Tamil and Tanglish number phrases into standard digits."""
    for comp, expanded in TAMIL_COMPOUND_SPLITS:
        s = s.replace(comp, expanded)

    tokens = s.split()
    out: List[str] = []
    acc: Optional[float] = None
    last_punct = ""

    def flush() -> None:
        nonlocal acc, last_punct
        if acc is not None:
            out.append(_format_num(acc) + last_punct)
            acc = None
            last_punct = ""

    for tok in tokens:
        m = re.match(r"^([^\s,;:.!?]*)([,;:.!?]*)$", tok)
        core = m.group(1) if m else tok
        punct = m.group(2) if m else ""

        if core in TAMIL_THOUSAND_WORDS:
            if acc is not None and acc > 0:
                acc = acc * 1000
            elif out and out[-1].isdigit():
                prev = int(out.pop())
                acc = prev * 1000
            else:
                acc = 1000
            last_punct = punct
            if punct:
                flush()
            continue

        if core in TAMIL_HALF_WORDS:
            if acc is not None:
                acc += 0.5
            else:
                acc = 0.5
            last_punct = punct
            flush()
            continue

        if core in TAMIL_NUMBER_WORDS:
            val = TAMIL_NUMBER_WORDS[core]
            acc = (acc or 0) + val
            last_punct = punct
            if punct:
                flush()
            continue

        flush()
        out.append(tok)

    flush()
    return " ".join(out)


def normalize_indian_numbers(text: str) -> str:
    """Convert spoken Hindi/Hinglish/Marathi/Tamil/Tanglish number words into standard digits."""
    s = text.translate(TAMIL_DIGITS).translate(DEVANAGARI_DIGITS).lower().strip()
    # Replace commas inside numbers (e.g. 22,000 -> 22000)
    s = re.sub(r"(\d),(\d)", r"\1\2", s)
    for pattern, repl in HINDI_NUMBER_PHRASES:
        s = re.sub(pattern, repl, s)
    s = _normalize_tamil_numbers(s)
    return s


def phonetic_key(s: str) -> str:
    """Lightweight Indic-English phonetic normalization for mandi names."""
    s = s.lower().strip()
    s = re.sub(r"[^a-z0-9\s]", "", s)
    replacements = [
        ("ph", "f"),
        ("bh", "b"),
        ("dh", "d"),
        ("gh", "g"),
        ("kh", "k"),
        ("th", "t"),
        ("sh", "s"),
        ("ee", "i"),
        ("oo", "u"),
        ("aa", "a"),
        ("w", "v"),
        ("q", "k"),
    ]
    for a, b in replacements:
        s = s.replace(a, b)
    return s


def unicode_clean(s: str) -> str:
    """Normalize text while preserving Unicode letters and combining marks (e.g., Tamil)."""
    s = s.lower().strip()
    s = re.sub(r"[,.;:!?\"'()\[\]{}\-/|]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _build_ngrams(tokens: List[str]) -> set:
    ngrams = set(tokens)
    for i in range(len(tokens) - 1):
        ngrams.add(f"{tokens[i]} {tokens[i+1]}")
    for i in range(len(tokens) - 2):
        ngrams.add(f"{tokens[i]} {tokens[i+1]} {tokens[i+2]}")
    return ngrams


def match_registry_entity(
    text: str, entities: List[Dict[str, Any]], threshold: float = 0.72
) -> Tuple[Optional[Dict[str, Any]], float]:
    """Contextual biasing: match spoken tokens (Latin or Tamil Unicode) against today's active registry."""
    norm_text = phonetic_key(text)
    ngrams = _build_ngrams(norm_text.split())

    u_text = unicode_clean(text)
    has_non_ascii_input = any(ord(ch) > 127 for ch in u_text)
    u_ngrams = _build_ngrams(u_text.split()) if has_non_ascii_input else set()

    best_entity = None
    best_score = 0.0

    for ent in entities:
        candidates = [ent["canonical_name"]] + ent.get("aliases", [])
        for cand in candidates:
            if any(ord(ch) > 127 for ch in cand):
                if not has_non_ascii_input:
                    continue
                ucand = unicode_clean(cand)
                if ucand and ucand in u_text:
                    return ent, 0.98
                for ng in u_ngrams:
                    score = difflib.SequenceMatcher(None, ucand, ng).ratio()
                    if score > best_score:
                        best_score = score
                        best_entity = ent
            else:
                pcand = phonetic_key(cand)
                if not pcand:
                    continue
                if pcand in norm_text:
                    return ent, 0.98
                for ng in ngrams:
                    score = difflib.SequenceMatcher(None, pcand, ng).ratio()
                    if score > best_score:
                        best_score = score
                        best_entity = ent

    if best_score >= threshold:
        return best_entity, round(best_score, 2)
    return None, round(best_score, 2)


def detect_intent(normalized_text: str) -> str:
    """Determine utterance intent: BOLI, TULAI, CONFIRM, QUERY, or UNCLEAR."""
    confirm_keywords = [
        "haan", "han", "yes", "confirm", "ok", "okay", "sari", "aamam",
        "ஆமாம்", "ஆம்", "சரி", "உறுதி", "हो", "हां", "हाँ", "ठीक",
    ]
    query_keywords = [
        "status", "total", "how much", "kitna", "hisab", "batao", "show", "check", "summary",
        "எவ்வளவு", "கணக்கு", "நிலை", "மொத்தம்", "சொல்லு", "evvalavu", "kanakku", "enna",
        "स्थिती", "हिशोब", "किती",
    ]
    tulai_keywords = [
        "tulai", "thulai", "weight", "quintal", "kuvintal", "kilo", "bags", "katte", "bora", "bori", "net", "gross", "tare", "cut", "katoti",
        "எடை", "நிறை", "குவிண்டால்", "கிலோ", "மூட்டை", "பை", "கழிவு", "குறைப்பு", "நிகர", "edai", "mootai", "muttai", "kazhivu",
        "वजन", "क्विंटल", "पोती", "कपात", "poti", "kapat",
    ]
    boli_keywords = [
        "rupaye", "rupees", "rate", "bhav", "boli", "traders", "agro", "mill", "exports",
        "ரூபாய்", "விலை", "ஏலம்", "ரேட்", "டிரேடர்ஸ்", "எக்ஸ்போர்ட்ஸ்", "மில்", "அக்ரோ", "roopai", "rupai", "rubai", "vilai", "elam",
        "रुपये", "दर", "भाव", "बोली", "लिलाव", "ट्रेडर्स",
    ]

    tokens = set(re.findall(r"[^\s,;:.!?]+", normalized_text))
    if any(k in tokens or k in normalized_text for k in confirm_keywords):
        if len(tokens) <= 5 and not any(k in normalized_text for k in ("quintal", "குவிண்டால்", "क्विंटल", "bags", "மூட்டை", "पोती")):
            return "CONFIRM"

    if any(k in normalized_text for k in query_keywords) and not re.search(r"\b\d{3,}\b", normalized_text):
        return "QUERY"

    t_score = sum(1 for k in tulai_keywords if k in normalized_text)
    b_score = sum(1 for k in boli_keywords if k in normalized_text)
    tulai_anchors = ("quintal", "kuvintal", "tulai", "thulai", "weight", "gross", "குவிண்டால்", "எடை", "edai", "மூட்டை", "mootai", "क्विंटल", "वजन", "पोती", "poti")
    if t_score > b_score and any(a in normalized_text for a in tulai_anchors):
        return "TULAI"
    if b_score > 0 or re.search(r"(?:lot|laat|dheri|லாட்|தொகுதி|लॉट)\s*\d+", normalized_text):
        return "BOLI"
    return "UNCLEAR"


def detect_stage(normalized_text: str) -> str:
    """Backward-compatible helper returning BOLI or TULAI."""
    intent = detect_intent(normalized_text)
    return "TULAI" if intent == "TULAI" else "BOLI"


def apply_safety_gates(
    stage: str,
    slots: Dict[str, Any],
    confidences: Dict[str, float],
    registry: Dict[str, List[Dict[str, Any]]],
    raw_transcript: str,
    normalized_transcript: str,
    provider: str = "local",
) -> Dict[str, Any]:
    """Enforce deterministic APMC modal price-band and missing-slot safety gates."""
    anomalies: List[Dict[str, Any]] = []

    if stage == "BOLI":
        buyer_name = slots.get("buyer_name", "") or ""
        crop_name = slots.get("crop_name", "") or ""
        rate_per_qtl = float(slots.get("rate_per_qtl") or 0.0)

        if not buyer_name or confidences.get("buyer_name", 0.0) < 0.85:
            anomalies.append({
                "field": "buyer_name",
                "reason": "Buyer name unclear or not matched.",
                "prompt_hindi": "Kharidar ka naam saaf nahi aaya, dobara boliye.",
                "prompt_tamil": "வாங்குபவர் பெயர் தெளிவாக இல்லை, மீண்டும் சொல்லுங்கள்.",
                "prompt_marathi": "खरेदीदाराचे नाव स्पष्ट समजले नाही, पुन्हा सांगा.",
                "suggested_value": buyer_name or "",
            })

        crop_obj = None
        for c in registry.get("CROP", []):
            if c["canonical_name"] == crop_name:
                crop_obj = c
                break

        if rate_per_qtl <= 0:
            anomalies.append({
                "field": "rate_per_qtl",
                "reason": "Auction rate not detected.",
                "prompt_hindi": "Bhav saaf nahi aaya, rate dobara boliye.",
                "prompt_tamil": "விலை தெளிவாக கேட்கவில்லை, மீண்டும் சொல்லுங்கள்.",
                "prompt_marathi": "दर स्पष्ट समजला नाही, पुन्हा सांगा.",
                "suggested_value": "",
            })
        elif crop_obj and crop_obj.get("modal_max", 0) > 0:
            mmin = crop_obj["modal_min"] * 0.80
            mmax = crop_obj["modal_max"] * 1.20
            if rate_per_qtl < mmin or rate_per_qtl > mmax:
                suggested = (
                    round(rate_per_qtl / 10, 0)
                    if rate_per_qtl > mmax * 3
                    else round((crop_obj["modal_min"] + crop_obj["modal_max"]) / 2, 0)
                )
                anomalies.append({
                    "field": "rate_per_qtl",
                    "reason": f"Rate ₹{rate_per_qtl:,.0f} is outside today's {crop_obj['canonical_name']} modal band (₹{crop_obj['modal_min']:,.0f}–₹{crop_obj['modal_max']:,.0f}).",
                    "prompt_hindi": f"Rate {int(rate_per_qtl)} ya {int(suggested)}?",
                    "prompt_tamil": f"விலை {int(rate_per_qtl)} அல்லது {int(suggested)}?",
                    "prompt_marathi": f"दर {int(rate_per_qtl)} की {int(suggested)}?",
                    "suggested_value": suggested,
                })
    elif stage == "TULAI":
        net_qtl = float(slots.get("net_weight_qtl") or 0.0)
        if net_qtl <= 0:
            anomalies.append({
                "field": "net_weight_qtl",
                "reason": "Net weight in quintals was not clearly heard.",
                "prompt_hindi": "Tulai ka wazan saaf nahi aaya, quintal mein dobara boliye.",
                "prompt_tamil": "எடை விவரம் தெளிவாக இல்லை, குவிண்டாலில் மீண்டும் சொல்லுங்கள்.",
                "prompt_marathi": "वजन स्पष्ट समजले नाही, क्विंटलमध्ये पुन्हा सांगा.",
                "suggested_value": "",
            })

    overall_conf = round(sum(confidences.values()) / max(len(confidences), 1), 2)
    return {
        "stage": stage,
        "raw_transcript": raw_transcript,
        "normalized_transcript": normalized_transcript,
        "slots": slots,
        "confidences": confidences,
        "overall_confidence": overall_conf,
        "anomalies": anomalies,
        "requires_review": len(anomalies) > 0,
        "provider": provider,
    }


def parse_utterance(
    raw_transcript: str,
    registry: Dict[str, List[Dict[str, Any]]],
    existing_lots: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Core BoliLedger Voice-to-Structured-Data Pipeline:
    1. Indian spoken number normalization (Hindi/Hinglish/Marathi/Tamil/Tanglish)
    2. Intent detection (BOLI, TULAI, CONFIRM, QUERY, UNCLEAR)
    3. Dynamic Morning-Registry contextual entity resolution
    4. Unit normalization (per-kg, per-man, gross-tare) + APMC +/-20% safety gating
    """
    norm = normalize_indian_numbers(raw_transcript)
    stage = detect_intent(norm)

    # Extract Lot / Dheri ID (supports English, Hinglish, Marathi, and Tamil)
    lot_match = re.search(r"(?:lot|laat|dheri|number|no\.?|லாட்|தொகுதி|நம்பர்|எண்|लॉट)\s*(\d+)", norm)
    if not lot_match:
        lot_match = re.search(r"(\d+)\s*(?:ஆம்|வது)?\s*(?:லாட்|lot|लॉट)", norm)
    lot_id: Optional[int] = int(lot_match.group(1)) if lot_match else None

    if stage == "CONFIRM":
        flagged = [lid for lid, l in existing_lots.items() if l.get("state") == "REVIEW_FLAGGED"]
        target_id = lot_id if (lot_id in existing_lots) else (flagged[0] if len(flagged) == 1 else (flagged[0] if flagged else None))
        nums = [float(x) for x in re.findall(r"\b\d+(?:\.\d+)?\b", norm) if lot_id is None or int(float(x)) != lot_id]
        confirmed_val = nums[0] if nums else None
        return {
            "stage": "CONFIRM",
            "raw_transcript": raw_transcript,
            "normalized_transcript": norm,
            "slots": {"lot_id": target_id, "confirmed_value": confirmed_val},
            "confidences": {"lot_id": 0.96 if target_id else 0.30},
            "overall_confidence": 0.96 if target_id else 0.40,
            "anomalies": [],
            "requires_review": False,
            "provider": "local",
        }

    farmer, f_conf = match_registry_entity(norm, registry.get("FARMER", []))
    buyer, b_conf = match_registry_entity(norm, registry.get("BUYER", []))
    crop, c_conf = match_registry_entity(norm, registry.get("CROP", []))

    if lot_id is None and farmer:
        matching_lots = [
            lid for lid, l in existing_lots.items()
            if l.get("farmer_name") == farmer["canonical_name"] and l.get("state") != "FINALIZED"
        ]
        if len(matching_lots) == 1:
            lot_id = matching_lots[0]

    if stage == "UNCLEAR" or (stage in ("BOLI", "TULAI") and lot_id is None and not (stage == "BOLI" and farmer and crop)):
        return {
            "stage": "QUERY" if stage == "QUERY" else "UNCLEAR",
            "raw_transcript": raw_transcript,
            "normalized_transcript": norm,
            "slots": {"lot_id": lot_id},
            "confidences": {"lot_id": 0.0},
            "overall_confidence": 0.4,
            "anomalies": [],
            "requires_review": False,
            "provider": "local",
        }

    if stage == "QUERY":
        return {
            "stage": "QUERY",
            "raw_transcript": raw_transcript,
            "normalized_transcript": norm,
            "slots": {"lot_id": lot_id},
            "confidences": {"lot_id": 0.99 if lot_id else 0.50},
            "overall_confidence": 0.95,
            "anomalies": [],
            "requires_review": False,
            "provider": "local",
        }

    if lot_id is None:
        lot_id = (max(existing_lots.keys()) + 1) if existing_lots else 1

    slots: Dict[str, Any] = {"lot_id": lot_id}
    confidences: Dict[str, float] = {"lot_id": 0.99 if lot_match else 0.80}

    if stage == "BOLI":
        existing = existing_lots.get(lot_id, {})
        farmer_name = farmer["canonical_name"] if farmer else existing.get("farmer_name", "")
        crop_name = crop["canonical_name"] if crop else existing.get("crop_name", "")
        buyer_name = buyer["canonical_name"] if buyer else ""

        per_kg = re.search(r"(\d+(?:\.\d+)?)\s*(?:rupaye|rupees|rs\.?|₹|रुपये|ரூபாய்)?\s*(?:per|prati|\/)?\s*(?:kilo|kg|किलो|கிலோ)\b", norm)
        per_man = re.search(r"(\d+(?:\.\d+)?)\s*(?:rupaye|rupees|rs\.?|₹|रुपये)?\s*(?:per|prati|\/)?\s*(?:man|maund|मण)\b", norm)
        if per_kg and float(per_kg.group(1)) < 300:
            rate_per_qtl = round(float(per_kg.group(1)) * 100.0, 2)
        elif per_man and float(per_man.group(1)) < 3000:
            rate_per_qtl = round(float(per_man.group(1)) * 5.0, 2)
        else:
            nums = [float(x) for x in re.findall(r"\b\d+(?:\.\d+)?\b", norm)]
            rate_candidates = [n for n in nums if n >= 300 and int(n) != lot_id]
            rate_per_qtl = rate_candidates[0] if rate_candidates else 0.0

        slots.update({
            "farmer_name": farmer_name,
            "crop_name": crop_name,
            "buyer_name": buyer_name,
            "rate_per_qtl": rate_per_qtl,
        })
        confidences.update({
            "farmer_name": f_conf if farmer else (0.95 if farmer_name else 0.40),
            "crop_name": c_conf if crop else (0.95 if crop_name else 0.40),
            "buyer_name": b_conf if buyer else 0.40,
            "rate_per_qtl": 0.95 if rate_per_qtl > 0 else 0.30,
        })
    else:  # Stage 2: TULAI
        bags_match = re.search(r"(\d+)\s*(?:bags?|katte|katta|bora|bori|mootai|muttai|pai|மூட்டை|பை|पोती|poti)", norm)
        gross_tare = re.search(r"gross\s*(\d+(?:\.\d+)?)\s*(?:quintal|kuvintal|qtl)?.*?tare\s*(\d+(?:\.\d+)?)", norm)
        qtl_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:quintal|kuvintal|qtl|குவிண்டால்|क्विंटल)", norm)
        kg_after_qtl = re.search(r"(?:quintal|kuvintal|qtl|குவிண்டால்|क्विंटल)\s*(\d+(?:\.\d+)?)\s*(?:kilo|kg|கிலோ|किलो)", norm)
        ded_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:kilo|kg|கிலோ|किलो)\s*(?:cut|katoti|deduction|kazhivu|kalivu|கழிவு|குறைப்பு|कपात|kapat)", norm)

        bags = int(bags_match.group(1)) if bags_match else 0
        if gross_tare:
            net_qtl = max(0.0, round(float(gross_tare.group(1)) - float(gross_tare.group(2)), 3))
        else:
            net_qtl = float(qtl_match.group(1)) if qtl_match else 0.0
            if kg_after_qtl:
                net_qtl = round(net_qtl + float(kg_after_qtl.group(1)) / 100.0, 3)
        deduction_kg = float(ded_match.group(1)) if ded_match else 0.0

        slots.update({
            "bags": bags,
            "net_weight_qtl": net_qtl,
            "deduction_kg": deduction_kg,
        })
        confidences.update({
            "bags": 0.96 if bags > 0 else 0.50,
            "net_weight_qtl": 0.96 if net_qtl > 0 else 0.35,
            "deduction_kg": 0.95,
        })

    return apply_safety_gates(stage, slots, confidences, registry, raw_transcript, norm, provider="local")
