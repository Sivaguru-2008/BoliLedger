import os
import hmac
import hashlib
import json
import logging
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from urllib.parse import quote

from .config import app_secret

log = logging.getLogger("boliledger")

DB_PATH = Path(os.getenv("SQLITE_PATH", "").strip() or (Path(__file__).parent / "boliledger.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DEFAULT_MANDI_ID = "default"

# Regional spellings (Tamil, Tanglish, Marathi, Hindi) merged into the demo registry at start-up.
TAMIL_ALIASES: Dict[str, List[str]] = {
    # Farmers
    "Ramesh Patidar": ["ரமேஷ் பாடிதார்", "ரமேஷ்", "பாடிதார்"],
    "Suresh Chouhan": ["சுரேஷ் சவுகான்", "சுரேஷ் சௌகான்", "சுரேஷ்", "सुरेश चौहान"],
    "Mahesh Verma": ["மகேஷ் வர்மா", "மகேஷ்", "महेश वर्मा"],
    "Ganesh Jadhav": ["கணேஷ் ஜாதவ்", "கணேஷ்", "गणेश जाधव"],
    "Dinesh Solanki": ["தினேஷ் சோலங்கி", "தினேஷ்"],
    "Kailash Pawar": ["கைலாஷ் பவார்", "கைலாஷ்", "कैलास पवार"],
    "Rajesh Rathore": ["ராஜேஷ் ரத்தோர்", "ராஜேஷ்", "राजेश राठोड"],
    "Bhagwan Singh": ["பகவான் சிங்", "பகவான்"],
    # Buyers
    "Gupta Traders": ["குப்தா டிரேடர்ஸ்", "குப்தா டிரேடர்", "குப்தா ஜி", "குப்தா", "गुप्ता ट्रेडर्स"],
    "Khandelwal Agro": ["கண்டேல்வால் அக்ரோ", "கண்டேல்வால்"],
    "Shree Ram Dal Mill": ["ஸ்ரீ ராம் தால் மில்", "ஸ்ரீ ராம்", "ராம் தால் மில்"],
    "Mahalaxmi Onion Exports": ["மகாலட்சுமி ஆனியன் எக்ஸ்போர்ட்ஸ்", "மகாலட்சுமி எக்ஸ்போர்ட்ஸ்", "மகாலட்சுமி", "महालक्ष्मी अनियन एक्सपोर्ट्स"],
    "Patel Trading Co": ["படேல் டிரேடிங்", "படேல் கம்பெனி", "படேல்", "पटेल ट्रेडिंग"],
    "Bansal Grains": ["பன்சால் கிரைன்ஸ்", "பன்சால் தானியம்", "பன்சால்"],
    # Crops (Tamil + Tanglish + Marathi)
    "Wheat (Gehu)": ["கோதுமை", "கோதும", "godhumai", "kothumai", "gothumai", "गहू", "gahu", "गेहूं", "गेहूँ", "गेंहू"],
    "Onion (Pyaz)": ["வெங்காயம்", "சின்ன வெங்காயம்", "vengayam", "vengaiyam", "कांदा", "kanda", "प्याज", "प्याज़"],
    "Potato (Aloo)": ["உருளைக்கிழங்கு", "உருளை", "urulaikizhangu", "urulai", "urulai kizhangu", "बटाटा", "बटाटे", "batata", "आलू"],
    "Soybean": ["சோயாபீன்", "சோயா", "soyabean", "soya bean", "सोयाबीन"],
    "Chana (Gram)": ["கொண்டைக்கடலை", "கடலை", "சுண்டல்", "kondaikadalai", "kadalai", "sundal", "हरभरा", "harbhara", "harbara", "चना"],
}


class DatabaseUnavailable(RuntimeError):
    """The configured database cannot be reached. Never silently replaced by another store."""


class WorkspaceNotFound(LookupError):
    pass


def _app_secret() -> bytes:
    return app_secret()


def hash_pin(pin: str) -> str:
    clean = (pin or "").strip()
    if not clean:
        return ""
    return hmac.new(_app_secret(), clean.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_pin(pin: str, pin_hash: str) -> bool:
    if not pin_hash:
        return True
    return hmac.compare_digest(hash_pin(pin), pin_hash)


def make_workspace_token(mandi_id: str, pin_hash: str) -> str:
    msg = f"{mandi_id}:{pin_hash}".encode("utf-8")
    return hmac.new(_app_secret(), msg, hashlib.sha256).hexdigest()


def verify_workspace_token(mandi_id: str, token: str, pin_hash: str) -> bool:
    if not pin_hash:
        return True
    if not token:
        return False
    expected = make_workspace_token(mandi_id, pin_hash)
    return hmac.compare_digest(token.strip(), expected)


def normalize_pg_url(url: str) -> str:
    """Safely encode unencoded '@' characters inside PostgreSQL passwords and enforce SSL for remote hosts."""
    if not url:
        return url
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    scheme_sep = "://"
    if scheme_sep not in url:
        return url
    scheme, rest = url.split(scheme_sep, 1)
    if rest.count("@") > 1:
        creds, host_part = rest.rsplit("@", 1)
        if ":" in creds:
            user, pwd = creds.split(":", 1)
            if "@" in pwd:
                pwd = quote(pwd, safe="")
            rest = f"{user}:{pwd}@{host_part}"
    fixed = f"{scheme}{scheme_sep}{rest}"
    if "sslmode=" not in fixed and "localhost" not in fixed and "127.0.0.1" not in fixed:
        fixed += ("&" if "?" in fixed else "?") + "sslmode=require"
    return fixed


def get_database_url() -> str:
    if os.getenv("BOLILEDGER_USE_SQLITE") == "1":
        return ""
    return normalize_pg_url(os.getenv("DATABASE_URL", "").strip())


def is_postgres() -> bool:
    url = get_database_url()
    return url.startswith("postgresql://")


class _CursorAdapter:
    def __init__(self, cur: Any, pg: bool):
        self._cur = cur
        self._pg = pg

    def execute(self, sql: str, params: tuple = ()) -> "_CursorAdapter":
        if self._pg:
            sql = sql.replace("?", "%s")
        self._cur.execute(sql, params)
        return self

    def fetchone(self) -> Optional[Dict[str, Any]]:
        row = self._cur.fetchone()
        if row is None:
            return None
        return dict(row)

    def fetchall(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self._cur.fetchall()]

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount


class _ConnAdapter:
    def __init__(self, conn: Any, pg: bool):
        self._conn = conn
        self._pg = pg

    def cursor(self) -> _CursorAdapter:
        return _CursorAdapter(self._conn.cursor(), self._pg)

    def execute(self, sql: str, params: tuple = ()) -> _CursorAdapter:
        return self.cursor().execute(sql, params)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        # Postgres connections are per-thread and reused, so they are not closed here;
        # any unfinished transaction is rolled back so the next request starts clean.
        # SQLite gets a fresh connection per call, so it is closed.
        if self._pg:
            try:
                if self._conn.info.transaction_status != 0:  # not IDLE
                    self._conn.rollback()
            except Exception:
                pass
        else:
            self._conn.close()

    def __enter__(self) -> "_ConnAdapter":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            try:
                self.rollback()
            except Exception:
                pass
        self.close()


# ---------------------------------------------------------------------------
# Postgres: one connection per worker thread.
# FastAPI runs sync endpoints in a thread pool and a thread serves one request at a
# time, so a thread-local connection never has two requests' statements interleaved
# in the same transaction (a single shared connection does).
# ---------------------------------------------------------------------------
_pg_local = threading.local()


def _get_pg_conn() -> Any:
    """Return this thread's live psycopg connection, reconnecting when closed/broken."""
    import psycopg
    from psycopg.rows import dict_row

    db_url = get_database_url()

    def _connect() -> Any:
        return psycopg.connect(
            db_url,
            row_factory=dict_row,
            connect_timeout=10,
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=3,
        )

    conn = getattr(_pg_local, "conn", None)
    if conn is None or conn.closed:
        conn = _connect()
        _pg_local.conn = conn
        return conn

    # Only this thread uses this connection, so rolling back a stale transaction here
    # can never discard another request's work.
    try:
        if conn.info.transaction_status != 0:  # 0 = IDLE
            conn.rollback()
        conn.execute("SELECT 1")
        conn.commit()
        return conn
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        conn = _connect()
        _pg_local.conn = conn
        return conn


def get_conn() -> _ConnAdapter:
    db_url = get_database_url()
    if db_url.startswith("postgresql://"):
        try:
            return _ConnAdapter(_get_pg_conn(), pg=True)
        except Exception as exc:
            # No silent fallback to SQLite: that would split the ledger across two stores.
            log.error("Postgres unreachable: %s", type(exc).__name__)
            raise DatabaseUnavailable("Database is unavailable. Try again shortly.") from exc

    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    return _ConnAdapter(conn, pg=False)


def _sqlite_columns(cur: _CursorAdapter, table: str) -> set:
    rows = cur.execute(f"PRAGMA table_info({table})").fetchall()
    return {r["name"] for r in rows}


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    pg = conn._pg

    if pg:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS mandi_settings (
            mandi_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            apmc_fee_pct DOUBLE PRECISION DEFAULT 1.5,
            rdf_cess_pct DOUBLE PRECISION DEFAULT 0.5,
            aadat_pct DOUBLE PRECISION DEFAULT 2.0,
            hamali_per_bag DOUBLE PRECISION DEFAULT 8.0,
            tulai_per_bag DOUBLE PRECISION DEFAULT 4.0,
            apply_gst_on_aadat INTEGER DEFAULT 1,
            pin_hash TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        )""")
        cur.execute("ALTER TABLE mandi_settings ADD COLUMN IF NOT EXISTS pin_hash TEXT DEFAULT ''")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS mandi_registry (
            id SERIAL PRIMARY KEY,
            mandi_id TEXT NOT NULL DEFAULT 'default',
            entity_type TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            hindi_name TEXT NOT NULL DEFAULT '',
            tamil_name TEXT NOT NULL DEFAULT '',
            aliases_json TEXT NOT NULL DEFAULT '[]',
            phone TEXT DEFAULT '',
            modal_min DOUBLE PRECISION DEFAULT 0,
            modal_max DOUBLE PRECISION DEFAULT 0,
            active_today INTEGER DEFAULT 1
        )""")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS lots (
            id SERIAL PRIMARY KEY,
            mandi_id TEXT NOT NULL DEFAULT 'default',
            lot_id INTEGER NOT NULL,
            dheri_no INTEGER NOT NULL,
            farmer_name TEXT NOT NULL,
            farmer_phone TEXT DEFAULT '',
            crop_name TEXT NOT NULL,
            buyer_name TEXT DEFAULT '',
            rate_per_qtl DOUBLE PRECISION DEFAULT 0,
            bags INTEGER DEFAULT 0,
            net_weight_qtl DOUBLE PRECISION DEFAULT 0,
            deduction_kg DOUBLE PRECISION DEFAULT 0,
            state TEXT NOT NULL DEFAULT 'GATE_ENTRY',
            anomaly_flags_json TEXT DEFAULT '[]',
            confidence_score DOUBLE PRECISION DEFAULT 1.0,
            settlement_json TEXT DEFAULT '{}',
            updated_at TEXT NOT NULL,
            UNIQUE(mandi_id, lot_id)
        )""")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS voice_events (
            event_id SERIAL PRIMARY KEY,
            mandi_id TEXT NOT NULL DEFAULT 'default',
            lot_id INTEGER,
            stage TEXT NOT NULL,
            raw_transcript TEXT NOT NULL,
            normalized_transcript TEXT NOT NULL,
            extracted_slots_json TEXT NOT NULL,
            anomaly_flags_json TEXT NOT NULL,
            provider TEXT DEFAULT 'local',
            created_at TEXT NOT NULL
        )""")
    else:
        cur._cur.executescript("""
        CREATE TABLE IF NOT EXISTS mandi_settings (
            mandi_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            apmc_fee_pct REAL DEFAULT 1.5,
            rdf_cess_pct REAL DEFAULT 0.5,
            aadat_pct REAL DEFAULT 2.0,
            hamali_per_bag REAL DEFAULT 8.0,
            tulai_per_bag REAL DEFAULT 4.0,
            apply_gst_on_aadat INTEGER DEFAULT 1,
            pin_hash TEXT DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mandi_registry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mandi_id TEXT NOT NULL DEFAULT 'default',
            entity_type TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            hindi_name TEXT NOT NULL DEFAULT '',
            tamil_name TEXT NOT NULL DEFAULT '',
            aliases_json TEXT NOT NULL DEFAULT '[]',
            phone TEXT DEFAULT '',
            modal_min REAL DEFAULT 0,
            modal_max REAL DEFAULT 0,
            active_today INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS lots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mandi_id TEXT NOT NULL DEFAULT 'default',
            lot_id INTEGER NOT NULL,
            dheri_no INTEGER NOT NULL,
            farmer_name TEXT NOT NULL,
            farmer_phone TEXT DEFAULT '',
            crop_name TEXT NOT NULL,
            buyer_name TEXT DEFAULT '',
            rate_per_qtl REAL DEFAULT 0,
            bags INTEGER DEFAULT 0,
            net_weight_qtl REAL DEFAULT 0,
            deduction_kg REAL DEFAULT 0,
            state TEXT NOT NULL DEFAULT 'GATE_ENTRY',
            anomaly_flags_json TEXT DEFAULT '[]',
            confidence_score REAL DEFAULT 1.0,
            settlement_json TEXT DEFAULT '{}',
            updated_at TEXT NOT NULL,
            UNIQUE(mandi_id, lot_id)
        );

        CREATE TABLE IF NOT EXISTS voice_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            mandi_id TEXT NOT NULL DEFAULT 'default',
            lot_id INTEGER,
            stage TEXT NOT NULL,
            raw_transcript TEXT NOT NULL,
            normalized_transcript TEXT NOT NULL,
            extracted_slots_json TEXT NOT NULL,
            anomaly_flags_json TEXT NOT NULL,
            provider TEXT DEFAULT 'local',
            created_at TEXT NOT NULL
        );
        """)

        # Lightweight SQLite schema upgrade for existing DB files
        set_cols = _sqlite_columns(cur, "mandi_settings")
        if "pin_hash" not in set_cols:
            cur.execute("ALTER TABLE mandi_settings ADD COLUMN pin_hash TEXT DEFAULT ''")

        reg_cols = _sqlite_columns(cur, "mandi_registry")
        if "mandi_id" not in reg_cols:
            cur.execute("ALTER TABLE mandi_registry ADD COLUMN mandi_id TEXT NOT NULL DEFAULT 'default'")
        if "tamil_name" not in reg_cols:
            cur.execute("ALTER TABLE mandi_registry ADD COLUMN tamil_name TEXT NOT NULL DEFAULT ''")

        lot_cols = _sqlite_columns(cur, "lots")
        if "mandi_id" not in lot_cols:
            cur.execute("ALTER TABLE lots ADD COLUMN mandi_id TEXT NOT NULL DEFAULT 'default'")
        if "id" not in lot_cols:
            cur._cur.executescript("""
            CREATE TABLE lots_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mandi_id TEXT NOT NULL DEFAULT 'default',
                lot_id INTEGER NOT NULL,
                dheri_no INTEGER NOT NULL,
                farmer_name TEXT NOT NULL,
                farmer_phone TEXT DEFAULT '',
                crop_name TEXT NOT NULL,
                buyer_name TEXT DEFAULT '',
                rate_per_qtl REAL DEFAULT 0,
                bags INTEGER DEFAULT 0,
                net_weight_qtl REAL DEFAULT 0,
                deduction_kg REAL DEFAULT 0,
                state TEXT NOT NULL DEFAULT 'GATE_ENTRY',
                anomaly_flags_json TEXT DEFAULT '[]',
                confidence_score REAL DEFAULT 1.0,
                settlement_json TEXT DEFAULT '{}',
                updated_at TEXT NOT NULL,
                UNIQUE(mandi_id, lot_id)
            );
            INSERT INTO lots_new (mandi_id, lot_id, dheri_no, farmer_name, farmer_phone, crop_name,
                buyer_name, rate_per_qtl, bags, net_weight_qtl, deduction_kg, state,
                anomaly_flags_json, confidence_score, settlement_json, updated_at)
            SELECT mandi_id, lot_id, dheri_no, farmer_name, farmer_phone, crop_name,
                buyer_name, rate_per_qtl, bags, net_weight_qtl, deduction_kg, state,
                anomaly_flags_json, confidence_score, settlement_json, updated_at FROM lots;
            DROP TABLE lots;
            ALTER TABLE lots_new RENAME TO lots;
            """)

        ve_cols = _sqlite_columns(cur, "voice_events")
        if "mandi_id" not in ve_cols:
            cur.execute("ALTER TABLE voice_events ADD COLUMN mandi_id TEXT NOT NULL DEFAULT 'default'")
        if "provider" not in ve_cols:
            cur.execute("ALTER TABLE voice_events ADD COLUMN provider TEXT DEFAULT 'local'")

    # Ensure default workspace settings & demo seed if empty
    ensure_workspace(cur, DEFAULT_MANDI_ID, display_name="Indore APMC (Demo)")
    row_reg = cur.execute(
        "SELECT COUNT(*) AS cnt FROM mandi_registry WHERE mandi_id = ?", (DEFAULT_MANDI_ID,)
    ).fetchone()
    if row_reg and row_reg["cnt"] == 0:
        seed_registry(cur, DEFAULT_MANDI_ID)
    else:
        _ensure_tamil_aliases(cur, DEFAULT_MANDI_ID)

    row_lots = cur.execute(
        "SELECT COUNT(*) AS cnt FROM lots WHERE mandi_id = ?", (DEFAULT_MANDI_ID,)
    ).fetchone()
    if row_lots and row_lots["cnt"] == 0:
        seed_lots(cur, DEFAULT_MANDI_ID)

    conn.commit()
    conn.close()


def ensure_workspace(
    cur: _CursorAdapter, mandi_id: str, display_name: Optional[str] = None
) -> None:
    existing = cur.execute(
        "SELECT mandi_id FROM mandi_settings WHERE mandi_id = ?", (mandi_id,)
    ).fetchone()
    if not existing:
        cur.execute(
            """INSERT INTO mandi_settings (mandi_id, display_name, apmc_fee_pct, rdf_cess_pct,
               aadat_pct, hamali_per_bag, tulai_per_bag, apply_gst_on_aadat, updated_at)
               VALUES (?, ?, 1.5, 0.5, 2.0, 8.0, 4.0, 1, ?)""",
            (mandi_id, display_name or mandi_id, datetime.now().isoformat()),
        )


def _ensure_tamil_aliases(cur: _CursorAdapter, mandi_id: str = DEFAULT_MANDI_ID) -> None:
    """Merge Tamil/Tanglish aliases into any existing registry rows without duplicates."""
    rows = cur.execute(
        "SELECT id, canonical_name, tamil_name, aliases_json FROM mandi_registry WHERE mandi_id = ?",
        (mandi_id,),
    ).fetchall()
    for r in rows:
        extra = TAMIL_ALIASES.get(r["canonical_name"])
        if not extra:
            continue
        existing = json.loads(r["aliases_json"] or "[]")
        merged = list(dict.fromkeys(existing + extra))
        tamil_name = r.get("tamil_name") or extra[0]
        if merged != existing or not r.get("tamil_name"):
            cur.execute(
                "UPDATE mandi_registry SET aliases_json = ?, tamil_name = ? WHERE id = ?",
                (json.dumps(merged), tamil_name, r["id"]),
            )


def seed_registry(cur: _CursorAdapter, mandi_id: str = DEFAULT_MANDI_ID) -> None:
    farmers = [
        ("Ramesh Patidar", "रमेश पाटीदार", "ரமேஷ் பாடிதார்", ["ramesh patedar", "ramesh patel", "ramesh", "patidar"], "9826011223"),
        ("Suresh Chouhan", "सुरेश चौहान", "சுரேஷ் சவுகான்", ["suresh chauhan", "suresh chohan", "chouhan"], "9826044556"),
        ("Mahesh Verma", "महेश वर्मा", "மகேஷ் வர்மா", ["mahesh varma", "mahesh", "verma"], "9826077889"),
        ("Ganesh Jadhav", "गणेश जाधव", "கணேஷ் ஜாதவ்", ["ganesh jadav", "ganesh", "jadhav"], "9422011334"),
        ("Dinesh Solanki", "दिनेश सोलंकी", "தினேஷ் சோலங்கி", ["dinesh", "solanki"], "9826099112"),
        ("Kailash Pawar", "कैलाश पवार", "கைலாஷ் பவார்", ["kailash", "pawar", "pavar"], "9422055667"),
        ("Rajesh Rathore", "राजेश राठौर", "ராஜேஷ் ரத்தோர்", ["rajesh rathod", "rathore"], "9826033445"),
        ("Bhagwan Singh", "भगवान सिंह", "பகவான் சிங்", ["bhagwan", "bhagavan singh"], "9826088776"),
    ]
    for name, hindi, tamil, aliases, phone in farmers:
        full_aliases = list(dict.fromkeys(aliases + TAMIL_ALIASES.get(name, [])))
        cur.execute(
            """INSERT INTO mandi_registry (mandi_id, entity_type, canonical_name, hindi_name, tamil_name, aliases_json, phone)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (mandi_id, "FARMER", name, hindi, tamil, json.dumps(full_aliases), phone),
        )

    buyers = [
        ("Gupta Traders", "गुप्ता ट्रेडर्स", "குப்தா டிரேடர்ஸ்", ["gupta", "gupta ji", "guptaa traders", "gupta trader"], "9826100001"),
        ("Khandelwal Agro", "खंडेलवाल एग्रो", "கண்டேல்வால் அக்ரோ", ["khandelwal", "khandalwal", "khandelwal ji"], "9826100002"),
        ("Shree Ram Dal Mill", "श्री राम दाल मिल", "ஸ்ரீ ராம் தால் மில்", ["shri ram", "shree ram", "ram dal mill", "dal mill"], "9826100003"),
        ("Mahalaxmi Onion Exports", "महालक्ष्मी अनियन एक्सपोर्ट्स", "மகாலட்சுமி ஆனியன் எக்ஸ்போர்ட்ஸ்", ["mahalaxmi", "maha laxmi", "laxmi exports"], "9422100004"),
        ("Patel Trading Co", "पटेल ट्रेडिंग कंपनी", "படேல் டிரேடிங்", ["patel trading", "patel ji", "patel company"], "9826100005"),
        ("Bansal Grains", "बंसल ग्रेन्स", "பன்சால் கிரைன்ஸ்", ["bansal", "bansal ji", "bansal grain"], "9826100006"),
    ]
    for name, hindi, tamil, aliases, phone in buyers:
        full_aliases = list(dict.fromkeys(aliases + TAMIL_ALIASES.get(name, [])))
        cur.execute(
            """INSERT INTO mandi_registry (mandi_id, entity_type, canonical_name, hindi_name, tamil_name, aliases_json, phone)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (mandi_id, "BUYER", name, hindi, tamil, json.dumps(full_aliases), phone),
        )

    crops = [
        ("Wheat (Gehu)", "गेहूं (शरबती)", "கோதுமை", ["gehu", "gehun", "wheat", "sharbati", "gehoo", "gahu"], 2000.0, 2700.0),
        ("Onion (Pyaz)", "प्याज (कांदा)", "வெங்காயம்", ["pyaz", "pyaj", "kanda", "onion", "piaz", "golta"], 1200.0, 2600.0),
        ("Potato (Aloo)", "आलू", "உருளைக்கிழங்கு", ["aloo", "alu", "potato", "batata"], 900.0, 1900.0),
        ("Soybean", "सोयाबीन", "சோயாபீன்", ["soybean", "soya", "soyabean", "soyabin"], 3800.0, 5200.0),
        ("Chana (Gram)", "चना", "கொண்டைக்கடலை", ["chana", "gram", "channa", "dollar chana"], 4800.0, 6800.0),
    ]
    for name, hindi, tamil, aliases, mmin, mmax in crops:
        full_aliases = list(dict.fromkeys(aliases + TAMIL_ALIASES.get(name, [])))
        cur.execute(
            """INSERT INTO mandi_registry (mandi_id, entity_type, canonical_name, hindi_name, tamil_name, aliases_json, modal_min, modal_max)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (mandi_id, "CROP", name, hindi, tamil, json.dumps(full_aliases), mmin, mmax),
        )


def seed_lots(cur: _CursorAdapter, mandi_id: str = DEFAULT_MANDI_ID) -> None:
    now = datetime.now().isoformat()
    initial_lots = [
        (14, 14, "Ramesh Patidar", "9826011223", "Wheat (Gehu)", "", 0, 42, 0, 0, "GATE_ENTRY"),
        (15, 15, "Ganesh Jadhav", "9422011334", "Onion (Pyaz)", "", 0, 60, 0, 0, "GATE_ENTRY"),
        (16, 16, "Suresh Chouhan", "9826044556", "Soybean", "", 0, 35, 0, 0, "GATE_ENTRY"),
    ]
    for lot in initial_lots:
        cur.execute(
            """INSERT INTO lots (mandi_id, lot_id, dheri_no, farmer_name, farmer_phone, crop_name, buyer_name,
               rate_per_qtl, bags, net_weight_qtl, deduction_kg, state, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (mandi_id, lot_id) DO NOTHING""",
            (mandi_id, *lot, now),
        )


def workspace_exists(mandi_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT mandi_id FROM mandi_settings WHERE mandi_id = ?", (mandi_id,)).fetchone()
    return row is not None


def fetch_settings(mandi_id: str = DEFAULT_MANDI_ID, include_hash: bool = False) -> Dict[str, Any]:
    """Read a workspace's settings. Raises WorkspaceNotFound; never creates a workspace."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM mandi_settings WHERE mandi_id = ?", (mandi_id,)
        ).fetchone()
    if not row:
        raise WorkspaceNotFound(mandi_id)
    s = dict(row)
    s["apply_gst_on_aadat"] = bool(s.get("apply_gst_on_aadat", 1))
    s["has_pin"] = bool(s.get("pin_hash"))
    if not include_hash:
        s.pop("pin_hash", None)
    return s


def update_settings(mandi_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    new_pin = data.get("pin")
    if data.get("clear_pin"):
        cur.execute("UPDATE mandi_settings SET pin_hash = '' WHERE mandi_id = ?", (mandi_id,))
    elif new_pin:
        cur.execute("UPDATE mandi_settings SET pin_hash = ? WHERE mandi_id = ?", (hash_pin(new_pin), mandi_id))
    cur.execute(
        """UPDATE mandi_settings SET display_name=?, apmc_fee_pct=?, rdf_cess_pct=?,
           aadat_pct=?, hamali_per_bag=?, tulai_per_bag=?, apply_gst_on_aadat=?, updated_at=?
           WHERE mandi_id=?""",
        (
            data["display_name"],
            float(data["apmc_fee_pct"]),
            float(data["rdf_cess_pct"]),
            float(data["aadat_pct"]),
            float(data["hamali_per_bag"]),
            float(data["tulai_per_bag"]),
            1 if data.get("apply_gst_on_aadat", True) else 0,
            datetime.now().isoformat(),
            mandi_id,
        ),
    )
    conn.commit()
    conn.close()
    return fetch_settings(mandi_id)


def fetch_registry(mandi_id: str = DEFAULT_MANDI_ID) -> Dict[str, List[Dict[str, Any]]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM mandi_registry WHERE mandi_id = ? AND active_today = 1 ORDER BY id ASC",
        (mandi_id,),
    ).fetchall()
    conn.close()
    res: Dict[str, List[Dict[str, Any]]] = {"FARMER": [], "BUYER": [], "CROP": []}
    for r in rows:
        item = dict(r)
        item["aliases"] = json.loads(item["aliases_json"])
        res.setdefault(item["entity_type"], []).append(item)
    return res


def add_registry_item(mandi_id: str, item: Dict[str, Any]) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    aliases = list(dict.fromkeys([a.strip() for a in item.get("aliases", []) if a.strip()]))
    if item.get("hindi_name") and item["hindi_name"] not in aliases:
        aliases.append(item["hindi_name"])
    if item.get("tamil_name") and item["tamil_name"] not in aliases:
        aliases.append(item["tamil_name"])

    cur.execute(
        """INSERT INTO mandi_registry (mandi_id, entity_type, canonical_name, hindi_name, tamil_name,
           aliases_json, phone, modal_min, modal_max, active_today)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
        (
            mandi_id,
            item["entity_type"].upper(),
            item["canonical_name"].strip(),
            item.get("hindi_name", "").strip(),
            item.get("tamil_name", "").strip(),
            json.dumps(aliases),
            item.get("phone", "").strip(),
            float(item.get("modal_min", 0.0) or 0.0),
            float(item.get("modal_max", 0.0) or 0.0),
        ),
    )
    row = cur.execute(
        "SELECT * FROM mandi_registry WHERE mandi_id = ? AND entity_type = ? AND canonical_name = ? ORDER BY id DESC LIMIT 1",
        (mandi_id, item["entity_type"].upper(), item["canonical_name"].strip()),
    ).fetchone()
    conn.commit()
    conn.close()
    out = dict(row)
    out["aliases"] = json.loads(out["aliases_json"])
    return out


def delete_registry_item(mandi_id: str, item_id: int) -> bool:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM mandi_registry WHERE id = ? AND mandi_id = ?", (item_id, mandi_id))
    conn.commit()
    conn.close()
    return True


def fetch_lots(mandi_id: str = DEFAULT_MANDI_ID) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM lots WHERE mandi_id = ? ORDER BY lot_id ASC", (mandi_id,)
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d["anomaly_flags"] = json.loads(d["anomaly_flags_json"] or "[]")
        d["settlement"] = json.loads(d["settlement_json"] or "{}")
        out.append(d)
    return out


def fetch_lot(lot_id: int, mandi_id: str = DEFAULT_MANDI_ID) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    r = conn.execute(
        "SELECT * FROM lots WHERE lot_id = ? AND mandi_id = ?", (lot_id, mandi_id)
    ).fetchone()
    conn.close()
    if not r:
        return None
    d = dict(r)
    d["anomaly_flags"] = json.loads(d["anomaly_flags_json"] or "[]")
    d["settlement"] = json.loads(d["settlement_json"] or "{}")
    return d


def create_lot(mandi_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    lot_id = data.get("lot_id")
    if not lot_id:
        row = cur.execute(
            "SELECT COALESCE(MAX(lot_id), 0) AS max_id FROM lots WHERE mandi_id = ?",
            (mandi_id,),
        ).fetchone()
        lot_id = (row["max_id"] if row else 0) + 1

    now = datetime.now().isoformat()
    cur.execute(
        """INSERT INTO lots (mandi_id, lot_id, dheri_no, farmer_name, farmer_phone, crop_name,
           buyer_name, rate_per_qtl, bags, net_weight_qtl, deduction_kg, state, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, '', 0, ?, 0, 0, 'GATE_ENTRY', ?)""",
        (
            mandi_id,
            int(lot_id),
            int(lot_id),
            data["farmer_name"].strip(),
            data.get("farmer_phone", "").strip(),
            data["crop_name"].strip(),
            int(data.get("bags", 0) or 0),
            now,
        ),
    )
    conn.commit()
    conn.close()
    return fetch_lot(int(lot_id), mandi_id)


def delete_lot(lot_id: int, mandi_id: str = DEFAULT_MANDI_ID) -> bool:
    """Delete a lot that is not finalized. Returns False if nothing was deleted."""
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM lots WHERE lot_id = ? AND mandi_id = ? AND state != 'FINALIZED'",
            (lot_id, mandi_id),
        )
        deleted = cur.rowcount > 0
        conn.commit()
    return deleted


def split_lot(
    mandi_id: str, lot_id: int, split_bags: int, new_lot_id: Optional[int] = None
) -> Dict[str, Any]:
    """Split bags from a lot that has not been weighed into a new GATE_ENTRY sub-lot.

    Splitting after weighment would move bags without moving weight, so it is refused.
    """
    lot = fetch_lot(lot_id, mandi_id)
    if not lot:
        raise ValueError("Source lot not found")
    if lot["state"] == "FINALIZED":
        raise ValueError("Cannot split a finalized lot")
    if float(lot.get("net_weight_qtl") or 0) > 0:
        raise ValueError("Cannot split a lot after weighment; correct the weighment instead")
    orig_bags = int(lot.get("bags") or 0)
    if split_bags <= 0 or split_bags >= orig_bags:
        raise ValueError(f"split_bags must be between 1 and {max(orig_bags - 1, 1)}")
    if new_lot_id and fetch_lot(int(new_lot_id), mandi_id):
        raise ValueError(f"Lot #{new_lot_id} already exists")

    conn = get_conn()
    cur = conn.cursor()
    if not new_lot_id:
        row = cur.execute(
            "SELECT COALESCE(MAX(lot_id), 0) AS max_id FROM lots WHERE mandi_id = ?",
            (mandi_id,),
        ).fetchone()
        new_lot_id = (row["max_id"] if row else 0) + 1

    now = datetime.now().isoformat()
    remaining_bags = orig_bags - split_bags
    cur.execute(
        "UPDATE lots SET bags = ?, updated_at = ? WHERE lot_id = ? AND mandi_id = ?",
        (remaining_bags, now, lot_id, mandi_id),
    )
    cur.execute(
        """INSERT INTO lots (mandi_id, lot_id, dheri_no, farmer_name, farmer_phone, crop_name,
           buyer_name, rate_per_qtl, bags, net_weight_qtl, deduction_kg, state, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, '', 0, ?, 0, 0, 'GATE_ENTRY', ?)""",
        (
            mandi_id,
            int(new_lot_id),
            int(new_lot_id),
            lot["farmer_name"],
            lot.get("farmer_phone", ""),
            lot["crop_name"],
            split_bags,
            now,
        ),
    )
    conn.commit()
    conn.close()
    return {
        "source_lot": fetch_lot(lot_id, mandi_id),
        "new_lot": fetch_lot(int(new_lot_id), mandi_id),
    }


def fetch_voice_events(mandi_id: str = DEFAULT_MANDI_ID, limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM voice_events WHERE mandi_id = ? ORDER BY event_id DESC LIMIT ?",
        (mandi_id, limit),
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d["extracted_slots"] = json.loads(d.get("extracted_slots_json") or "{}")
        d["anomaly_flags"] = json.loads(d.get("anomaly_flags_json") or "[]")
        out.append(d)
    return out


def list_workspaces() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT mandi_id, display_name, pin_hash FROM mandi_settings ORDER BY mandi_id ASC"
    ).fetchall()
    conn.close()
    return [
        {"mandi_id": r["mandi_id"], "display_name": r["display_name"], "has_pin": bool(r.get("pin_hash"))}
        for r in rows
    ]
