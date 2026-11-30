import re
import difflib
from typing import Dict, Any, List, Tuple, Optional

TAMIL_DIGITS = str.maketrans("௦௧௨௩௪௫௬௭௮௯", "0123456789")
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# ---------------------------------------------------------------------------
# Hindi / Hinglish / Marathi spoken numbers
# ---------------------------------------------------------------------------
# A general parser rather than a phrase lookup table: number words 1-99,
# multipliers (sau / hazar / lakh, Marathi "-she" and "shambhar") and fraction
# prefixes (saade / sava / paune, dedh / dhai).
#   "teis sau pachas" -> 2350, "do hazar do sau chalis" -> 2240,
#   "saade ikkis" -> 21.5, "बावीसशे चाळीस" -> 2240


def _words(spec: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for line in spec.strip().splitlines():
        value, names = line.split(":", 1)
        for name in names.split():
            out[name] = int(value)
    return out


HINDI_ROMAN_WORDS = _words("""
1: ek
2: do doh
3: teen
4: char chaar
5: paanch panch paach
6: chhah chhe chah chhai
7: saat
8: aath
9: nau
10: das dus
11: gyarah gyara gyaarah igyara
12: barah baarah bara baara
13: terah tera
14: chaudah chauda choda chodah chaudha
15: pandrah pandra pandhra
16: solah
17: satrah satra
18: atharah athara athaara atthara athaarah
19: unnis unees unnees unis
20: bees
21: ikkis ikkees ekkis
22: baais bais baees bayees
23: teis teyis teeis
24: chaubis chaubees chobis
25: pachis pachchis pacchis pachees pacchees
26: chhabbis chabbis chhabees
27: sattais sattaees sataees
28: atthais athais athaees
29: untis untees unatis
30: tees
31: ikattis iktis ikatees
32: battis batees battees
33: taintis tetis tentees
34: chauntis chautis chountees
35: paintis pentis paintees
36: chhattis chattis chhatees
37: saintis sentis saintees
38: adtis artis adtees
39: untalis untaalis unchalis
40: chalis chaalis chalees
41: iktalis iktaalis ikchalis
42: bayalis byalis beyalis bayaalis
43: tentalis taintalis tetalis
44: chavalis chauvalis chauwalis
45: paintalis pentalis paitalis
46: chhiyalis chiyalis
47: saintalis sentalis
48: adtalis artalis
49: unchas unachas
50: pachas pachaas
51: ikyavan ikkyavan ekyavan
52: bavan baavan
53: tirpan trepan
54: chauvan chauwan
55: pachpan
56: chhappan chappan
57: sattavan sataavan
58: atthavan athavan
59: unsath unsaath
60: saath sath
61: iksath iksaath
62: basath baasath
63: tirsath tresath
64: chausath chausaath chaunsath
65: painsath pensath
66: chhiyasath chiyasath
67: sadsath sarsath
68: adsath arsath
69: unhattar
70: sattar
71: ikhattar ikattar
72: bahattar
73: tihattar
74: chauhattar
75: pachhattar pachattar
76: chhihattar
77: satattar sathattar
78: athattar
79: unasi unaasi
80: assi assee
81: ikyasi
82: bayasi
83: tirasi
84: chaurasi
85: pachasi
86: chhiyasi
87: sattasi
88: atthasi
89: navasi nawasi
90: nabbe
91: ikyanve
92: baanve bayanve
93: tiranve
94: chauranve
95: pachanve
96: chhiyanve
97: sattanve
98: atthanve
99: ninyanve ninyaanve
""")

HINDI_DEVANAGARI_WORDS = _words("""
1: एक
2: दो
3: तीन
4: चार
5: पांच पाँच
6: छह छः
7: सात
8: आठ
9: नौ
10: दस
11: ग्यारह
12: बारह
13: तेरह
14: चौदह
15: पंद्रह पन्द्रह
16: सोलह
17: सत्रह
18: अठारह
19: उन्नीस
20: बीस
21: इक्कीस
22: बाईस
23: तेईस
24: चौबीस
25: पच्चीस
26: छब्बीस
27: सत्ताईस
28: अट्ठाईस
29: उनतीस
30: तीस
31: इकतीस
32: बत्तीस
33: तैंतीस
34: चौंतीस
35: पैंतीस
36: छत्तीस
37: सैंतीस
38: अड़तीस
39: उनतालीस
40: चालीस
41: इकतालीस
42: बयालीस
43: तैंतालीस
44: चवालीस
45: पैंतालीस
46: छियालीस
47: सैंतालीस
48: अड़तालीस
49: उनचास
50: पचास
51: इक्यावन
52: बावन
53: तिरपन
54: चौवन
55: पचपन
56: छप्पन
57: सत्तावन
58: अट्ठावन
59: उनसठ
60: साठ
61: इकसठ
62: बासठ
63: तिरसठ
64: चौंसठ
65: पैंसठ
66: छियासठ
67: सड़सठ
68: अड़सठ
69: उनहत्तर
70: सत्तर
71: इकहत्तर
72: बहत्तर
73: तिहत्तर
74: चौहत्तर
75: पचहत्तर
76: छिहत्तर
77: सतहत्तर
78: अठहत्तर
79: उन्यासी
80: अस्सी
81: इक्यासी
82: बयासी
83: तिरासी
84: चौरासी
85: पचासी
86: छियासी
87: सत्तासी
88: अट्ठासी
89: नवासी
90: नब्बे
91: इक्यानवे
92: बानवे
93: तिरानवे
94: चौरानवे
95: पचानवे
96: छियानवे
97: सत्तानवे
98: अट्ठानवे
99: निन्यानवे
""")

MARATHI_WORDS = _words("""
1: एक
2: दोन
3: तीन
4: चार
5: पाच
6: सहा
7: सात
8: आठ
9: नऊ
10: दहा
11: अकरा
12: बारा
13: तेरा
14: चौदा
15: पंधरा
16: सोळा
17: सतरा
18: अठरा
19: एकोणीस
20: वीस
21: एकवीस
22: बावीस
23: तेवीस
24: चोवीस
25: पंचवीस
26: सव्वीस
27: सत्तावीस
28: अठ्ठावीस
29: एकोणतीस
30: तीस
31: एकतीस
32: बत्तीस
33: तेहतीस
34: चौतीस
35: पस्तीस
36: छत्तीस
37: सदतीस
38: अडतीस
39: एकोणचाळीस
40: चाळीस
41: एक्केचाळीस
42: बेचाळीस बयाळीस
43: त्रेचाळीस
44: चव्वेचाळीस
45: पंचेचाळीस
46: सेहेचाळीस
47: सत्तेचाळीस
48: अठ्ठेचाळीस
49: एकोणपन्नास
50: पन्नास
60: साठ
70: सत्तर
80: ऐंशी
90: नव्वद
""")

NUMBER_WORDS: Dict[str, int] = {**MARATHI_WORDS, **HINDI_DEVANAGARI_WORDS, **HINDI_ROMAN_WORDS}

NUMBER_MULTIPLIERS: Dict[str, int] = {
    "sau": 100, "सौ": 100, "शंभर": 100, "shambhar": 100,
    "hazar": 1000, "hazaar": 1000, "hajar": 1000, "hajaar": 1000, "हजार": 1000, "हज़ार": 1000,
    "lakh": 100000, "laakh": 100000, "लाख": 100000,
}

FRACTION_PREFIXES: Dict[str, float] = {
    "saade": 0.5, "sade": 0.5, "saadhe": 0.5, "sadhe": 0.5, "साढ़े": 0.5, "साढे": 0.5, "साडे": 0.5,
    "sava": 0.25, "sawa": 0.25, "सवा": 0.25,
    "paune": -0.25, "pone": -0.25, "पौने": -0.25, "पावणे": -0.25,
}

FRACTION_NUMBERS: Dict[str, float] = {
    "dedh": 1.5, "derh": 1.5, "डेढ़": 1.5, "डेढ": 1.5, "दीड": 1.5,
    "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5, "ढाई": 2.5, "अडीच": 2.5,
}

# Words that are also ordinary words ("do", "ek" = a, "saath" = with, "tera" = your).
# They become digits only inside a compound number or directly before a unit word.
AMBIGUOUS_NUMBER_WORDS = {
    "ek", "do", "doh", "teen", "das", "dus", "saat", "nau", "chhe", "chah", "char", "bees",
    "tees", "saath", "sath", "tera", "bara", "baara", "assi", "एक", "सात",
}

UNIT_WORDS = {
    "kilo", "kilos", "kg", "kgs", "quintal", "quintals", "qtl", "kuvintal", "kwintal",
    "bag", "bags", "katte", "katta", "bora", "bori", "poti", "man", "maund",
    "rupaye", "rupaiye", "rupees", "rupee", "rupaya", "rs",
    "किलो", "क्विंटल", "रुपये", "रुपए", "रुपया", "कट्टे", "बोरी", "पोती", "मण",
}

_DIGIT_TOKEN = re.compile(r"^\d+(?:\.\d+)?$")
_TOKEN_PUNCT = re.compile(r"^(.*?)([,;:.!?]*)$")


def _split_punct(tok: str) -> Tuple[str, str]:
    if _DIGIT_TOKEN.match(tok):
        return tok, ""
    m = _TOKEN_PUNCT.match(tok)
    return (m.group(1), m.group(2)) if m else (tok, "")


def _marathi_hundreds(core: str) -> Optional[int]:
    """Marathi 'बावीसशे' = 22 x 100."""
    if core.endswith("शे") and core[:-2] in NUMBER_WORDS:
        return NUMBER_WORDS[core[:-2]] * 100
    return None


def _is_number_token(core: str) -> bool:
    return (
        core in NUMBER_WORDS
        or core in NUMBER_MULTIPLIERS
        or core in FRACTION_PREFIXES
        or core in FRACTION_NUMBERS
        or _marathi_hundreds(core) is not None
        or bool(_DIGIT_TOKEN.match(core))
    )


def _segment_run(run: List[str]) -> List[Tuple[Optional[float], List[str]]]:
    """Split a run of number tokens into separate numbers. A number directly after another
    number (no multiplier between them) starts a new number: "lot chaudah baais sau"."""
    segments: List[Tuple[Optional[float], List[str]]] = []
    state = {"total": 0.0, "cur": None, "frac": 0.0, "toks": [], "last": "start"}

    def close() -> None:
        if state["toks"]:
            has_value = state["cur"] is not None or state["total"] > 0
            value = state["total"] + (state["cur"] or 0.0) if has_value else None
            segments.append((value, state["toks"]))
        state.update(total=0.0, cur=None, frac=0.0, toks=[], last="start")

    for core in run:
        if core in FRACTION_PREFIXES:
            if state["last"] == "num":
                close()
            state["frac"] += FRACTION_PREFIXES[core]
            state["last"] = "frac"
        elif core in NUMBER_MULTIPLIERS:
            base = state["cur"] if state["cur"] is not None else 1.0 + state["frac"]
            state["total"] += base * NUMBER_MULTIPLIERS[core]
            state.update(cur=None, frac=0.0, last="mult")
        elif _marathi_hundreds(core) is not None:
            if state["last"] == "num":
                close()
            state["total"] += _marathi_hundreds(core)
            state["last"] = "mult"
        else:
            if state["last"] == "num":
                close()
            if core in NUMBER_WORDS:
                val = float(NUMBER_WORDS[core])
            elif core in FRACTION_NUMBERS:
                val = FRACTION_NUMBERS[core]
            else:
                val = float(core)
            state.update(cur=val + state["frac"], frac=0.0, last="num")
        state["toks"].append(core)
    close()
    return segments


def _normalize_hindi_marathi_numbers(s: str) -> str:
    tokens = s.split()
    out: List[str] = []
    i = 0
    while i < len(tokens):
        core, _ = _split_punct(tokens[i])
        if not _is_number_token(core):
            out.append(tokens[i])
            i += 1
            continue
        run: List[str] = []
        run_punct = ""
        while i < len(tokens):
            core, punct = _split_punct(tokens[i])
            if not _is_number_token(core):
                break
            run.append(core)
            i += 1
            if punct:
                run_punct = punct
                break
        next_core = _split_punct(tokens[i])[0] if i < len(tokens) else ""
        segments = _segment_run(run)
        rendered: List[str] = []
        for idx, (value, toks) in enumerate(segments):
            has_word = any(not _DIGIT_TOKEN.match(t) for t in toks)
            is_last = idx == len(segments) - 1
            lone_ambiguous = (
                len(toks) == 1
                and toks[0] in AMBIGUOUS_NUMBER_WORDS
                and not (is_last and next_core in UNIT_WORDS)
            )
            if value is None or not has_word or lone_ambiguous:
                rendered.append(" ".join(toks))
            else:
                rendered.append(_format_num(value))
        if rendered:
            rendered[-1] += run_punct
        out.extend(rendered)
    return " ".join(out)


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
    s = _normalize_hindi_marathi_numbers(s)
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
        # Hindi/Tamil display names count as aliases: browser speech recognition returns
        # Devanagari or Tamil script for those languages.
        candidates = [ent["canonical_name"]] + list(ent.get("aliases") or []) + [
            n for n in (ent.get("hindi_name"), ent.get("tamil_name")) if n
        ]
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
                # Whole-word match so an alias like "ram" does not fire inside "ramesh".
                if re.search(rf"(?<![a-z0-9]){re.escape(pcand)}(?![a-z0-9])", norm_text):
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
        "वजन", "क्विंटल", "पोती", "कपात", "poti", "kapat", "कट्टे", "बोरी", "किलो", "कटौती",
    ]
    boli_keywords = [
        "rupaye", "rupees", "rate", "bhav", "boli", "traders", "agro", "mill", "exports",
        "ரூபாய்", "விலை", "ஏலம்", "ரேட்", "டிரேடர்ஸ்", "எக்ஸ்போர்ட்ஸ்", "மில்", "அக்ரோ", "roopai", "rupai", "rubai", "vilai", "elam",
        "रुपये", "दर", "भाव", "बोली", "लिलाव", "ट्रेडर्स",
    ]

    tokens = set(re.findall(r"[^\s,;:.!?]+", normalized_text))
    # Whole-token match only: "han" must not match inside "Khandelwal", "Chauhan" or "chana".
    if any(k in tokens for k in confirm_keywords):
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


def find_crop(crop_name: str, registry: Dict[str, List[Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    for c in registry.get("CROP", []):
        if c["canonical_name"] == crop_name:
            return c
    return None


def _decimal_shift_suggestion(rate: float, low: float, high: float) -> Optional[float]:
    """A misheard rate is usually off by a factor of 10 or 100 ("baais hazar" vs "baais sau").
    Suggest a correction only when such a shift lands inside the accepted band; never invent
    a value (e.g. the band midpoint) that nobody said."""
    for factor in (10.0, 100.0):
        for candidate in (rate / factor, rate * factor):
            if low <= candidate <= high:
                return round(candidate, 2)
    return None


def rate_anomaly(rate_per_qtl: float, crop_name: str, registry: Dict[str, List[Dict[str, Any]]]) -> Optional[Dict[str, Any]]:
    """Deterministic rate check used for voice, manual edits and confirmations.

    - rate missing/zero -> anomaly
    - crop not in today's registry -> anomaly (the rate cannot be checked, so it must be confirmed)
    - crop has a modal band and the rate is outside band +/-20 % -> anomaly
    - crop in registry without a configured band -> accepted (operator's configuration)
    """
    rate = float(rate_per_qtl or 0.0)
    if rate <= 0:
        return {
            "field": "rate_per_qtl",
            "reason": "Auction rate not detected.",
            "prompt_hindi": "Bhav saaf nahi aaya, rate dobara boliye.",
            "prompt_tamil": "விலை தெளிவாக கேட்கவில்லை, மீண்டும் சொல்லுங்கள்.",
            "prompt_marathi": "दर स्पष्ट समजला नाही, पुन्हा सांगा.",
            "suggested_value": "",
        }
    crop_obj = find_crop(crop_name or "", registry)
    if crop_obj is None:
        label = crop_name or "unknown crop"
        return {
            "field": "rate_per_qtl",
            "reason": f"Crop '{label}' is not in today's registry, so ₹{rate:,.0f}/Qtl cannot be checked against a modal band. Confirm the rate.",
            "prompt_hindi": f"Fasal registry mein nahi hai. Rate {_format_num(rate)} confirm karein?",
            "prompt_tamil": f"பயிர் பதிவேட்டில் இல்லை. விலை {_format_num(rate)} உறுதி செய்யவா?",
            "prompt_marathi": f"पीक नोंदणीत नाही. दर {_format_num(rate)} निश्चित करायचा?",
            "suggested_value": rate,
        }
    mmin = float(crop_obj.get("modal_min") or 0.0)
    mmax = float(crop_obj.get("modal_max") or 0.0)
    if mmax <= 0:
        return None
    low, high = mmin * 0.80, mmax * 1.20
    if low <= rate <= high:
        return None
    suggested = _decimal_shift_suggestion(rate, low, high)
    alt = f" ya {_format_num(suggested)}" if suggested is not None else ""
    alt_ta = f" அல்லது {_format_num(suggested)}" if suggested is not None else ""
    alt_mr = f" की {_format_num(suggested)}" if suggested is not None else ""
    return {
        "field": "rate_per_qtl",
        "reason": f"Rate ₹{rate:,.0f} is outside today's {crop_obj['canonical_name']} modal band (₹{mmin:,.0f}–₹{mmax:,.0f}).",
        "prompt_hindi": f"Rate {_format_num(rate)}{alt}? Rate ke saath confirm karein.",
        "prompt_tamil": f"விலை {_format_num(rate)}{alt_ta}? விலையுடன் உறுதி செய்யவும்.",
        "prompt_marathi": f"दर {_format_num(rate)}{alt_mr}? दरासह निश्चित करा.",
        "suggested_value": suggested if suggested is not None else "",
    }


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

        anomaly = rate_anomaly(rate_per_qtl, crop_name, registry)
        if anomaly:
            anomalies.append(anomaly)
    elif stage == "TULAI":
        net_qtl = float(slots.get("net_weight_qtl") or 0.0)
        cut_kg = float(slots.get("deduction_kg") or 0.0)
        if net_qtl <= 0:
            anomalies.append({
                "field": "net_weight_qtl",
                "reason": "Net weight in quintals was not clearly heard.",
                "prompt_hindi": "Tulai ka wazan saaf nahi aaya, quintal mein dobara boliye.",
                "prompt_tamil": "எடை விவரம் தெளிவாக இல்லை, குவிண்டாலில் மீண்டும் சொல்லுங்கள்.",
                "prompt_marathi": "वजन स्पष्ट समजले नाही, क्विंटलमध्ये पुन्हा सांगा.",
                "suggested_value": "",
            })
        elif cut_kg >= net_qtl * 100:
            anomalies.append({
                "field": "net_weight_qtl",
                "reason": f"Cut of {cut_kg:g} kg is not less than the net weight of {net_qtl:g} Qtl.",
                "prompt_hindi": "Katoti wazan se zyada hai, wazan dobara boliye.",
                "prompt_tamil": "கழிவு எடையை விட அதிகம், எடையை மீண்டும் சொல்லுங்கள்.",
                "prompt_marathi": "कपात वजनापेक्षा जास्त आहे, वजन पुन्हा सांगा.",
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


def build_confirm_result(
    raw_transcript: str,
    normalized: str,
    spoken_lot_id: Optional[int],
    confirmed_value: Any,
    existing_lots: Dict[int, Dict[str, Any]],
    provider: str,
) -> Dict[str, Any]:
    """A confirmation applies to exactly one lot: the one named, or the only flagged lot.
    With several flagged lots and no lot number, nothing is applied (target None)."""
    flagged = sorted(lid for lid, l in existing_lots.items() if l.get("state") == "REVIEW_FLAGGED")
    if spoken_lot_id is not None:
        target_id = spoken_lot_id if spoken_lot_id in existing_lots else None
    else:
        target_id = flagged[0] if len(flagged) == 1 else None
    return {
        "stage": "CONFIRM",
        "raw_transcript": raw_transcript,
        "normalized_transcript": normalized,
        "slots": {
            "lot_id": target_id,
            "confirmed_value": confirmed_value,
            "flagged_lots": flagged,
        },
        "confidences": {"lot_id": 0.96 if target_id else 0.30},
        "overall_confidence": 0.96 if target_id else 0.40,
        "anomalies": [],
        "requires_review": False,
        "provider": provider,
    }


def unclear_result(raw_transcript: str, normalized: str, lot_id: Optional[int], provider: str, reason: str = "") -> Dict[str, Any]:
    return {
        "stage": "UNCLEAR",
        "raw_transcript": raw_transcript,
        "normalized_transcript": normalized,
        "slots": {"lot_id": lot_id, "reason": reason},
        "confidences": {"lot_id": 0.0},
        "overall_confidence": 0.4,
        "anomalies": [],
        "requires_review": False,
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
    lot_match = re.search(r"(?<![a-z])(?:lot|laat|dheri|number|no\.?|லாட்|தொகுதி|நம்பர்|எண்|लॉट)\s*(\d+)", norm)
    if not lot_match:
        lot_match = re.search(r"(\d+)\s*(?:ஆம்|வது)?\s*(?:லாட்|lot|लॉट)", norm)
    lot_id: Optional[int] = int(lot_match.group(1)) if lot_match else None

    if stage == "CONFIRM":
        nums = [float(x) for x in re.findall(r"\b\d+(?:\.\d+)?\b", norm) if lot_id is None or int(float(x)) != lot_id]
        return build_confirm_result(
            raw_transcript, norm, lot_id, nums[0] if nums else None, existing_lots, provider="local"
        )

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
        return unclear_result(raw_transcript, norm, lot_id, provider="local")

    # A lot number that is not in today's ledger is most often a misheard number. Only a
    # Boli that also names a registered farmer and crop may open a new lot; anything else
    # is refused instead of creating an "Unknown Farmer" lot.
    if stage in ("BOLI", "TULAI") and lot_id is not None and lot_id not in existing_lots:
        if stage == "TULAI" or not (farmer and crop):
            return unclear_result(raw_transcript, norm, lot_id, provider="local", reason="lot_not_found")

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
        bags_match = re.search(r"(\d+)\s*(?:bags?|katte|katta|bora|bori|mootai|muttai|pai|மூட்டை|பை|पोती|poti|कट्टे|कट्टा|बोरी|बोरे|बोरियां|बैग)", norm)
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
