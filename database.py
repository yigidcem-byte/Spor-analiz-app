"""
BetQuant AI — database.py
=========================
SQLite (WAL + busy_timeout) kalıcılık katmanı.

Tablolar
--------
picks               Onaylanan Top-2 kuponlar (+ Gemini raporu, sonuç)
analyst_performance Her analistin bağımsız sanal kasası (ROI, birim eğrisi, CLV)
clv_tracker         Kapanış (düdükten 2 dk önce) Pinnacle oranı ve CLV
shadow_ledger       PAS geçilen sinyaller ("sistem seni kaç birimden kurtardı")
api_cache           TTL'li API yanıt önbelleği

Zaman damgaları: UTC ISO-8601 (saniye hassasiyetli, "+00:00" ekli) -> SQL'de
sözlüksel karşılaştırma güvenlidir. Gün gruplaması TSİ (config.TIMEZONE) ile yapılır.

CLV tanımı
----------
clv_percent       = (Pinnacle_alınan_oran / Pinnacle_kapanış_oranı − 1) × 100   (elmayla elma)
clv_iddaa_percent = (İddaa_alınan_oran    / Pinnacle_kapanış_oranı − 1) × 100   (bilgi amaçlı;
                    İddaa marjı Pinnacle'dan yüksek olduğundan yapay şişkin çıkar)
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator, Optional, Sequence

import config
from schemas import AnalystSignal, FinalPick, MatchData

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS picks (
    pick_id               TEXT PRIMARY KEY,
    created_at            TEXT NOT NULL,
    shift                 TEXT NOT NULL CHECK (shift IN ('DAY','NIGHT')),
    shift_date            TEXT NOT NULL,
    rank                  INTEGER NOT NULL,
    match_id              TEXT NOT NULL,
    sport                 TEXT NOT NULL,
    league                TEXT NOT NULL,
    home_team             TEXT NOT NULL,
    away_team             TEXT NOT NULL,
    commence_time         TEXT NOT NULL,
    market_type           TEXT NOT NULL,
    selection             TEXT NOT NULL,
    analyst_name          TEXT NOT NULL,
    supporting_analysts   TEXT NOT NULL DEFAULT '[]',
    consensus_std         REAL NOT NULL DEFAULT 0,
    model_prob            REAL,
    calibrated_prob       REAL,
    pinnacle_fair_prob    REAL,
    pinnacle_odds_at_pick REAL,
    iddaa_odds_at_pick    REAL NOT NULL,
    ev_percent            REAL NOT NULL,
    confidence_score      INTEGER,
    final_units           REAL NOT NULL,
    llm_report            TEXT NOT NULL DEFAULT '',
    status                TEXT NOT NULL DEFAULT 'PENDING'
                          CHECK (status IN ('PENDING','WON','LOST','VOID','PASSED')),
    profit_units          REAL,
    settled_at            TEXT,
    final_score           TEXT,
    pick_json             TEXT NOT NULL,
    UNIQUE (match_id, market_type, selection)
);
CREATE INDEX IF NOT EXISTS idx_picks_status ON picks(status);
CREATE INDEX IF NOT EXISTS idx_picks_shift  ON picks(shift, shift_date);
CREATE INDEX IF NOT EXISTS idx_picks_match  ON picks(match_id);

CREATE TABLE IF NOT EXISTS analyst_performance (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    analyst_name    TEXT NOT NULL,
    match_id        TEXT NOT NULL,
    sport           TEXT NOT NULL,
    league          TEXT,
    home_team       TEXT,
    away_team       TEXT,
    commence_time   TEXT NOT NULL,
    market_type     TEXT NOT NULL,
    selection       TEXT NOT NULL,
    iddaa_odds      REAL NOT NULL,
    pinnacle_odds   REAL,
    calibrated_prob REAL NOT NULL,
    ev_percent      REAL NOT NULL,
    units           REAL NOT NULL,
    status          TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING','WON','LOST','VOID')),
    profit_units    REAL,
    closing_odds    REAL,
    clv_percent     REAL,
    created_at      TEXT NOT NULL,
    settled_at      TEXT,
    UNIQUE (analyst_name, match_id, market_type, selection)
);
CREATE INDEX IF NOT EXISTS idx_ap_analyst ON analyst_performance(analyst_name, status);
CREATE INDEX IF NOT EXISTS idx_ap_match   ON analyst_performance(match_id);

CREATE TABLE IF NOT EXISTS clv_tracker (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    pick_id             TEXT NOT NULL UNIQUE REFERENCES picks(pick_id) ON DELETE CASCADE,
    match_id            TEXT NOT NULL,
    market_type         TEXT NOT NULL,
    selection           TEXT NOT NULL,
    commence_time       TEXT NOT NULL,
    taken_odds_pinnacle REAL,
    taken_odds_iddaa    REAL NOT NULL,
    closing_odds        REAL,
    closing_captured_at TEXT,
    clv_percent         REAL,
    clv_iddaa_percent   REAL,
    created_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_clv_match ON clv_tracker(match_id);

CREATE TABLE IF NOT EXISTS shadow_ledger (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at                TEXT NOT NULL,
    shift                     TEXT NOT NULL,
    shift_date                TEXT NOT NULL,
    match_id                  TEXT NOT NULL,
    sport                     TEXT NOT NULL,
    league                    TEXT,
    home_team                 TEXT,
    away_team                 TEXT,
    commence_time             TEXT NOT NULL,
    market_type               TEXT NOT NULL,
    selection                 TEXT NOT NULL,
    analyst_name              TEXT NOT NULL,
    iddaa_odds                REAL NOT NULL,
    ev_percent                REAL NOT NULL,
    calibrated_prob           REAL NOT NULL,
    hypothetical_units        REAL NOT NULL,
    reason_passed             TEXT NOT NULL DEFAULT '',
    status                    TEXT NOT NULL DEFAULT 'PENDING'
                              CHECK (status IN ('PENDING','WON','LOST','VOID')),
    hypothetical_profit_units REAL,
    settled_at                TEXT,
    UNIQUE (match_id, market_type, selection)
);
CREATE INDEX IF NOT EXISTS idx_shadow_status ON shadow_ledger(status);
CREATE INDEX IF NOT EXISTS idx_shadow_match  ON shadow_ledger(match_id);

CREATE TABLE IF NOT EXISTS api_cache (
    cache_key  TEXT PRIMARY KEY,
    source     TEXT NOT NULL DEFAULT '',
    payload    TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_api_cache_expires ON api_cache(expires_at);

PRAGMA user_version = 1;
"""


# ──────────────────────────────────────────────────────────────────────────────
# Bağlantı yönetimi
# ──────────────────────────────────────────────────────────────────────────────
def _connect() -> sqlite3.Connection:
    config.ensure_directories()
    conn = sqlite3.connect(
        str(config.DB_PATH),
        timeout=config.DB_BUSY_TIMEOUT_MS / 1000.0,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(f"PRAGMA busy_timeout={int(config.DB_BUSY_TIMEOUT_MS)};")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


_init_lock = threading.Lock()
_initialized = False


def init_db() -> None:
    """Tabloları (yoksa) oluşturur. Idempotent ve thread-safe."""
    global _initialized
    with _init_lock:
        conn = _connect()
        try:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()
        _initialized = True


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Her çağrıda yeni bağlantı (Streamlit çoklu thread uyumlu). Başarıda commit, hatada rollback."""
    if not _initialized:
        init_db()
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────────────────────
# Yardımcılar
# ──────────────────────────────────────────────────────────────────────────────
def _to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _now_iso() -> str:
    return _to_iso(datetime.now(timezone.utc))


def _from_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


_ANALYST_LOOKUP = {name.lower(): name for name in config.ANALYST_NAMES}


def canonical_analyst(name: str) -> str:
    """'kerem_poisson', 'Kerem Poisson', 'KEREM' -> 'Kerem'. Bilinmeyen isim olduğu gibi döner."""
    cleaned = name.strip()
    if not cleaned:
        return cleaned
    token = re.split(r"[\s_\-]+", cleaned.lower())[0]
    return _ANALYST_LOOKUP.get(token, cleaned)


def _profit(status: str, units: float, odds: float) -> float:
    if status == "WON":
        return round(units * (odds - 1.0), 4)
    if status == "LOST":
        return round(-units, 4)
    return 0.0


# ──────────────────────────────────────────────────────────────────────────────
# Sonuç değerlendirme
# ──────────────────────────────────────────────────────────────────────────────
_TOTALS_RE = re.compile(r"^(over|under)_(\d+(?:\.\d+)?)$")
_SPREAD_RE = re.compile(r"^(home|away)_([+-]?\d+(?:\.\d+)?)$")


def _check_line(line: float) -> None:
    if (line * 2) % 1 != 0:
        raise ValueError(f"Desteklenmeyen çeyrek hat: {line} (yalnızca .0 / .5 hatları)")


def evaluate_selection(market_type: str, selection: str, home_score: int, away_score: int) -> str:
    """Final skora göre 'WON' | 'LOST' | 'VOID' (push) döndürür."""
    sel = selection.strip().lower()

    if market_type == "h2h":
        if sel == "home":
            won = home_score > away_score
        elif sel == "draw":
            won = home_score == away_score
        elif sel == "away":
            won = away_score > home_score
        else:
            raise ValueError(f"Bilinmeyen h2h seçimi: {selection}")
        return "WON" if won else "LOST"

    if market_type == "totals":
        m = _TOTALS_RE.match(sel)
        if not m:
            raise ValueError(f"Bilinmeyen totals seçimi: {selection}")
        side, line = m.group(1), float(m.group(2))
        _check_line(line)
        total = home_score + away_score
        if total == line:
            return "VOID"
        if side == "over":
            return "WON" if total > line else "LOST"
        return "WON" if total < line else "LOST"

    if market_type == "spreads":
        m = _SPREAD_RE.match(sel)
        if not m:
            raise ValueError(f"Bilinmeyen spreads seçimi: {selection}")
        side, line = m.group(1), float(m.group(2))
        _check_line(line)
        adjusted = (home_score + line - away_score) if side == "home" else (away_score + line - home_score)
        if adjusted == 0:
            return "VOID"
        return "WON" if adjusted > 0 else "LOST"

    raise ValueError(f"Bilinmeyen pazar: {market_type}")


# ──────────────────────────────────────────────────────────────────────────────
# api_cache
# ──────────────────────────────────────────────────────────────────────────────
def cache_get(cache_key: str, allow_stale: bool = False) -> Optional[Any]:
    """TTL dolmamışsa JSON'dan çözülmüş yanıtı döndürür. `allow_stale=True` ise API
    çökerse son bilinen yanıtı (süresi dolmuş olsa da) vermek için kullanılır."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT payload, expires_at FROM api_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
    if row is None:
        return None
    if allow_stale or row["expires_at"] > time.time():
        try:
            return json.loads(row["payload"])
        except json.JSONDecodeError:
            log.warning("Bozuk cache kaydı: %s", cache_key)
    return None


def cache_set(cache_key: str, payload: Any, ttl_seconds: Optional[int] = None, source: str = "") -> None:
    ttl = config.CACHE_TTL_SECONDS if ttl_seconds is None else int(ttl_seconds)
    now = time.time()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO api_cache (cache_key, source, payload, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                source = excluded.source,
                payload = excluded.payload,
                created_at = excluded.created_at,
                expires_at = excluded.expires_at
            """,
            (cache_key, source, json.dumps(payload, default=str), now, now + ttl),
        )


def cache_purge_expired() -> int:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM api_cache WHERE expires_at <= ?", (time.time(),))
        return cur.rowcount


def cache_clear(prefix: str = "") -> int:
    with get_connection() as conn:
        if prefix:
            cur = conn.execute("DELETE FROM api_cache WHERE cache_key LIKE ?", (prefix + "%",))
        else:
            cur = conn.execute("DELETE FROM api_cache")
        return cur.rowcount


# ──────────────────────────────────────────────────────────────────────────────
# picks
# ──────────────────────────────────────────────────────────────────────────────
def save_pick(pick: FinalPick, shift_date: Optional[str] = None) -> str:
    """Onaylanan kuponu kaydeder (+ clv_tracker satırı). Aynı (maç, pazar, seçim) zaten
    varsa mevcut kayıt güncellenir (yalnızca PENDING ise) ve mevcut pick_id döner."""
    sig = pick.primary_signal
    md = pick.match_data
    shift_date = shift_date or config.resolve_shift(pick.created_at).shift_date
    pinnacle_odds = md.get_odds(config.SHARP_BOOKMAKER, sig.market_type, sig.selection)
    analyst = canonical_analyst(sig.analyst_name)

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT pick_id, status FROM picks WHERE match_id = ? AND market_type = ? AND selection = ?",
            (md.match_id, sig.market_type, sig.selection),
        ).fetchone()
        if existing is not None:
            pick = pick.model_copy(update={"pick_id": existing["pick_id"]})

        conn.execute(
            """
            INSERT INTO picks (
                pick_id, created_at, shift, shift_date, rank, match_id, sport, league,
                home_team, away_team, commence_time, market_type, selection, analyst_name,
                supporting_analysts, consensus_std, model_prob, calibrated_prob,
                pinnacle_fair_prob, pinnacle_odds_at_pick, iddaa_odds_at_pick, ev_percent,
                confidence_score, final_units, llm_report, status, pick_json
            ) VALUES (
                :pick_id, :created_at, :shift, :shift_date, :rank, :match_id, :sport, :league,
                :home_team, :away_team, :commence_time, :market_type, :selection, :analyst_name,
                :supporting_analysts, :consensus_std, :model_prob, :calibrated_prob,
                :pinnacle_fair_prob, :pinnacle_odds_at_pick, :iddaa_odds_at_pick, :ev_percent,
                :confidence_score, :final_units, :llm_report, :status, :pick_json
            )
            ON CONFLICT(pick_id) DO UPDATE SET
                rank = excluded.rank,
                supporting_analysts = excluded.supporting_analysts,
                consensus_std = excluded.consensus_std,
                model_prob = excluded.model_prob,
                calibrated_prob = excluded.calibrated_prob,
                pinnacle_fair_prob = excluded.pinnacle_fair_prob,
                pinnacle_odds_at_pick = excluded.pinnacle_odds_at_pick,
                iddaa_odds_at_pick = excluded.iddaa_odds_at_pick,
                ev_percent = excluded.ev_percent,
                confidence_score = excluded.confidence_score,
                final_units = excluded.final_units,
                llm_report = CASE WHEN excluded.llm_report <> '' THEN excluded.llm_report
                                  ELSE picks.llm_report END,
                pick_json = excluded.pick_json
            WHERE picks.status = 'PENDING'
            """,
            {
                "pick_id": pick.pick_id,
                "created_at": _to_iso(pick.created_at),
                "shift": pick.shift,
                "shift_date": shift_date,
                "rank": pick.rank,
                "match_id": md.match_id,
                "sport": md.sport,
                "league": md.league,
                "home_team": md.home_team,
                "away_team": md.away_team,
                "commence_time": _to_iso(md.commence_time),
                "market_type": sig.market_type,
                "selection": sig.selection,
                "analyst_name": analyst,
                "supporting_analysts": json.dumps(pick.supporting_analysts),
                "consensus_std": pick.consensus_std,
                "model_prob": sig.model_prob,
                "calibrated_prob": sig.calibrated_prob,
                "pinnacle_fair_prob": sig.pinnacle_fair_prob,
                "pinnacle_odds_at_pick": pinnacle_odds,
                "iddaa_odds_at_pick": sig.iddaa_odds,
                "ev_percent": sig.ev_percent,
                "confidence_score": sig.confidence_score,
                "final_units": pick.final_units,
                "llm_report": pick.llm_report,
                "status": pick.status if pick.status != "PASSED" else "PENDING",
                "pick_json": pick.model_dump_json(),
            },
        )

        if existing is None or existing["status"] == "PENDING":
            conn.execute(
                """
                INSERT INTO clv_tracker (
                    pick_id, match_id, market_type, selection, commence_time,
                    taken_odds_pinnacle, taken_odds_iddaa, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pick_id) DO UPDATE SET taken_odds_iddaa = excluded.taken_odds_iddaa
                WHERE clv_tracker.closing_odds IS NULL
                """,
                (
                    pick.pick_id, md.match_id, sig.market_type, sig.selection,
                    _to_iso(md.commence_time), pinnacle_odds, sig.iddaa_odds, _now_iso(),
                ),
            )
    return pick.pick_id


def update_pick_report(pick_id: str, llm_report: str) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE picks SET llm_report = ? WHERE pick_id = ?", (llm_report, pick_id))


def _row_to_pick(row: sqlite3.Row) -> FinalPick:
    pick = FinalPick.model_validate_json(row["pick_json"])
    return pick.model_copy(
        update={
            "status": row["status"],
            "llm_report": row["llm_report"],
            "final_units": row["final_units"],
        }
    )


def get_pick(pick_id: str) -> Optional[FinalPick]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM picks WHERE pick_id = ?", (pick_id,)).fetchone()
    return _row_to_pick(row) if row else None


def get_picks(status: Optional[str] = None, limit: int = 200) -> list[FinalPick]:
    query = "SELECT * FROM picks"
    params: list[Any] = []
    if status:
        query += " WHERE status = ?"
        params.append(status)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(int(limit))
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_pick(r) for r in rows]


def get_picks_for_shift(shift: str, shift_date: str) -> list[FinalPick]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM picks WHERE shift = ? AND shift_date = ? ORDER BY rank ASC",
            (shift, shift_date),
        ).fetchall()
    return [_row_to_pick(r) for r in rows]


def count_picks_for_shift(shift: str, shift_date: str) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM picks WHERE shift = ? AND shift_date = ? AND status <> 'PASSED'",
            (shift, shift_date),
        ).fetchone()
    return int(row["n"])


def is_shift_locked(shift: str, shift_date: str) -> bool:
    """Günlük İşlem Kilidi: kuşakta MAX_DAILY_PICKS dolduysa True."""
    return count_picks_for_shift(shift, shift_date) >= config.MAX_DAILY_PICKS


# ──────────────────────────────────────────────────────────────────────────────
# analyst_performance (sanal kasalar)
# ──────────────────────────────────────────────────────────────────────────────
def record_analyst_signals(signals: Sequence[AnalystSignal], matches: dict[str, MatchData]) -> int:
    """Her analistin sinyalini kendi sanal kasasına yazar (suggested_units > 0 olanlar).
    Sonuçlanmamış kayıtlar güncellenir, sonuçlananlara dokunulmaz. Yazılan satır sayısını döndürür."""
    written = 0
    now = _now_iso()
    with get_connection() as conn:
        for sig in signals:
            if sig.suggested_units <= 0:
                continue
            md = matches.get(sig.match_id)
            if md is None:
                log.warning("analyst_performance: %s için MatchData yok, atlandı", sig.match_id)
                continue
            pinnacle_odds = md.get_odds(config.SHARP_BOOKMAKER, sig.market_type, sig.selection)
            conn.execute(
                """
                INSERT INTO analyst_performance (
                    analyst_name, match_id, sport, league, home_team, away_team, commence_time,
                    market_type, selection, iddaa_odds, pinnacle_odds, calibrated_prob,
                    ev_percent, units, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(analyst_name, match_id, market_type, selection) DO UPDATE SET
                    iddaa_odds = excluded.iddaa_odds,
                    pinnacle_odds = excluded.pinnacle_odds,
                    calibrated_prob = excluded.calibrated_prob,
                    ev_percent = excluded.ev_percent,
                    units = excluded.units
                WHERE analyst_performance.status = 'PENDING'
                  AND analyst_performance.closing_odds IS NULL
                """,
                (
                    canonical_analyst(sig.analyst_name), sig.match_id, md.sport, md.league,
                    md.home_team, md.away_team, _to_iso(md.commence_time),
                    sig.market_type, sig.selection, sig.iddaa_odds, pinnacle_odds,
                    sig.calibrated_prob, sig.ev_percent, sig.suggested_units, now,
                ),
            )
            written += 1
    return written


def analyst_leaderboard() -> list[dict[str, Any]]:
    """7 Analist Arena tablosu: bahis sayısı, kazanma oranı, ROI, net birim, ortalama CLV."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT analyst_name,
                   COUNT(*) AS total_bets,
                   SUM(CASE WHEN status IN ('WON','LOST') THEN 1 ELSE 0 END) AS settled,
                   SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END) AS wins,
                   SUM(CASE WHEN status IN ('WON','LOST') THEN units ELSE 0 END) AS staked,
                   SUM(COALESCE(profit_units, 0)) AS profit_units,
                   AVG(clv_percent) AS avg_clv,
                   SUM(CASE WHEN clv_percent > 0 THEN 1 ELSE 0 END) AS clv_positive,
                   SUM(CASE WHEN clv_percent IS NOT NULL THEN 1 ELSE 0 END) AS clv_n
            FROM analyst_performance
            GROUP BY analyst_name
            """
        ).fetchall()
    by_name = {r["analyst_name"]: r for r in rows}

    names = list(config.ANALYST_NAMES) + [n for n in by_name if n not in config.ANALYST_NAMES]
    result: list[dict[str, Any]] = []
    for name in names:
        r = by_name.get(name)
        settled = int(r["settled"] or 0) if r else 0
        wins = int(r["wins"] or 0) if r else 0
        staked = float(r["staked"] or 0.0) if r else 0.0
        profit = float(r["profit_units"] or 0.0) if r else 0.0
        clv_n = int(r["clv_n"] or 0) if r else 0
        result.append(
            {
                "analyst": name,
                "total_bets": int(r["total_bets"]) if r else 0,
                "settled": settled,
                "wins": wins,
                "win_rate": (wins / settled * 100.0) if settled else 0.0,
                "staked_units": round(staked, 2),
                "profit_units": round(profit, 2),
                "roi_percent": (profit / staked * 100.0) if staked > 0 else 0.0,
                "avg_clv_percent": float(r["avg_clv"]) if r and r["avg_clv"] is not None else 0.0,
                "clv_positive_rate": (int(r["clv_positive"] or 0) / clv_n * 100.0) if clv_n else 0.0,
            }
        )
    return result


# ──────────────────────────────────────────────────────────────────────────────
# CLV
# ──────────────────────────────────────────────────────────────────────────────
def due_clv_captures(now: Optional[datetime] = None) -> list[dict[str, Any]]:
    """Kapanış oranı alınması gereken seçimler: düdüğe ≤ CLV_CAPTURE_MINUTES_BEFORE dk kalmış,
    maç henüz başlamamış, kapanış oranı kaydedilmemiş (kupon + analist sanal bahisleri)."""
    ref = now or datetime.now(timezone.utc)
    horizon = _to_iso(ref + timedelta(minutes=config.CLV_CAPTURE_MINUTES_BEFORE))
    floor = _to_iso(ref)
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    with get_connection() as conn:
        for table in ("clv_tracker", "analyst_performance"):
            rows = conn.execute(
                f"""
                SELECT DISTINCT match_id, market_type, selection, commence_time
                FROM {table}
                WHERE closing_odds IS NULL AND commence_time <= ? AND commence_time > ?
                """,
                (horizon, floor),
            ).fetchall()
            for r in rows:
                found[(r["match_id"], r["market_type"], r["selection"])] = dict(r)
    return sorted(found.values(), key=lambda d: d["commence_time"])


def record_closing_odds(
    match_id: str,
    market_type: str,
    selection: str,
    closing_odds: float,
    captured_at: Optional[datetime] = None,
) -> int:
    """Pinnacle kapanış oranını kupon (clv_tracker) ve analist sanal bahislerine işler,
    CLV % hesaplar. Daha önce kaydedilmiş kapanış üzerine yazılmaz. Güncellenen satır sayısı döner."""
    if closing_odds <= 1.0:
        raise ValueError("Kapanış oranı 1.0'dan büyük olmalı")
    sel = selection.strip().lower()
    stamp = _to_iso(captured_at) if captured_at else _now_iso()
    updated = 0
    with get_connection() as conn:
        cur = conn.execute(
            """
            UPDATE clv_tracker SET
                closing_odds = ?,
                closing_captured_at = ?,
                clv_percent = CASE WHEN taken_odds_pinnacle IS NULL THEN NULL
                                   ELSE (taken_odds_pinnacle / ? - 1.0) * 100.0 END,
                clv_iddaa_percent = (taken_odds_iddaa / ? - 1.0) * 100.0
            WHERE match_id = ? AND market_type = ? AND selection = ? AND closing_odds IS NULL
            """,
            (closing_odds, stamp, closing_odds, closing_odds, match_id, market_type, sel),
        )
        updated += cur.rowcount
        cur = conn.execute(
            """
            UPDATE analyst_performance SET
                closing_odds = ?,
                clv_percent = CASE WHEN pinnacle_odds IS NULL THEN NULL
                                   ELSE (pinnacle_odds / ? - 1.0) * 100.0 END
            WHERE match_id = ? AND market_type = ? AND selection = ? AND closing_odds IS NULL
            """,
            (closing_odds, closing_odds, match_id, market_type, sel),
        )
        updated += cur.rowcount
    return updated


def clv_summary() -> dict[str, Any]:
    """Resmi kuponların CLV özeti (Pinnacle bazlı)."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS n,
                   AVG(clv_percent) AS avg_clv,
                   SUM(CASE WHEN clv_percent > 0 THEN 1 ELSE 0 END) AS positive,
                   AVG(clv_iddaa_percent) AS avg_clv_iddaa
            FROM clv_tracker WHERE clv_percent IS NOT NULL
            """
        ).fetchone()
    n = int(row["n"] or 0)
    positive = int(row["positive"] or 0)
    return {
        "tracked": n,
        "avg_clv_percent": float(row["avg_clv"]) if row["avg_clv"] is not None else 0.0,
        "avg_clv_iddaa_percent": float(row["avg_clv_iddaa"]) if row["avg_clv_iddaa"] is not None else 0.0,
        "positive_clv": positive,
        "positive_rate": (positive / n * 100.0) if n else 0.0,
    }


def get_clv_rows(limit: int = 200) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT c.*, p.home_team, p.away_team, p.league
            FROM clv_tracker c JOIN picks p ON p.pick_id = c.pick_id
            ORDER BY c.commence_time DESC LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
    return [dict(r) for r in rows]


# ──────────────────────────────────────────────────────────────────────────────
# Sonuçlandırma
# ──────────────────────────────────────────────────────────────────────────────
# (tablo, id kolonu, oran kolonu, birim kolonu, kâr kolonu)
_SETTLE_TARGETS = (
    ("picks", "pick_id", "iddaa_odds_at_pick", "final_units", "profit_units"),
    ("analyst_performance", "id", "iddaa_odds", "units", "profit_units"),
    ("shadow_ledger", "id", "iddaa_odds", "hypothetical_units", "hypothetical_profit_units"),
)


def settle_match_from_score(match_id: str, home_score: int, away_score: int) -> dict[str, int]:
    """Final skora göre bu maça ait tüm PENDING kayıtları (kupon, analist sanal bahisleri,
    shadow ledger) WON/LOST/VOID olarak kapatır. Tablo başına kapatılan satır sayısı döner."""
    if home_score < 0 or away_score < 0:
        raise ValueError("Skorlar negatif olamaz")
    settled_at = _now_iso()
    counts: dict[str, int] = {}
    with get_connection() as conn:
        for table, id_col, odds_col, units_col, profit_col in _SETTLE_TARGETS:
            rows = conn.execute(
                f"""
                SELECT {id_col} AS rid, market_type, selection,
                       {odds_col} AS odds, {units_col} AS units
                FROM {table} WHERE match_id = ? AND status = 'PENDING'
                """,
                (match_id,),
            ).fetchall()
            n = 0
            for r in rows:
                try:
                    status = evaluate_selection(r["market_type"], r["selection"], home_score, away_score)
                except ValueError as exc:
                    log.warning("Sonuçlandırılamadı (%s #%s): %s", table, r["rid"], exc)
                    continue
                conn.execute(
                    f"UPDATE {table} SET status = ?, {profit_col} = ?, settled_at = ? WHERE {id_col} = ?",
                    (status, _profit(status, r["units"], r["odds"]), settled_at, r["rid"]),
                )
                n += 1
            counts[table] = n
        conn.execute(
            "UPDATE picks SET final_score = ? WHERE match_id = ? AND final_score IS NULL",
            (f"{home_score}-{away_score}", match_id),
        )
    return counts


def void_match(match_id: str) -> dict[str, int]:
    """Ertelenen / iptal edilen maçın PENDING kayıtlarını VOID yapar (kâr = 0)."""
    settled_at = _now_iso()
    counts: dict[str, int] = {}
    with get_connection() as conn:
        for table, _id, _odds, _units, profit_col in _SETTLE_TARGETS:
            cur = conn.execute(
                f"UPDATE {table} SET status = 'VOID', {profit_col} = 0, settled_at = ? "
                "WHERE match_id = ? AND status = 'PENDING'",
                (settled_at, match_id),
            )
            counts[table] = cur.rowcount
    return counts


def pending_match_ids(only_started: bool = True) -> list[str]:
    """Sonuç bekleyen maç kimlikleri (varsayılan: başlamış olanlar)."""
    now_iso = _now_iso()
    ids: set[str] = set()
    with get_connection() as conn:
        for table in ("picks", "analyst_performance", "shadow_ledger"):
            query = f"SELECT DISTINCT match_id FROM {table} WHERE status = 'PENDING'"
            params: tuple[Any, ...] = ()
            if only_started:
                query += " AND commence_time <= ?"
                params = (now_iso,)
            ids.update(r["match_id"] for r in conn.execute(query, params).fetchall())
    return sorted(ids)


# ──────────────────────────────────────────────────────────────────────────────
# Kasa, birim eğrisi, Cooldown / Stop-Loss
# ──────────────────────────────────────────────────────────────────────────────
def get_bankroll_units() -> float:
    with get_connection() as conn:
        row = conn.execute("SELECT SUM(COALESCE(profit_units, 0)) AS p FROM picks").fetchone()
    return round(config.STARTING_BANKROLL_UNITS + float(row["p"] or 0.0), 2)


def get_equity_curve(analyst_name: Optional[str] = None) -> list[dict[str, Any]]:
    """Kümülatif birim eğrisi. analyst_name=None -> resmi kuponlar (picks);
    aksi halde ilgili analistin sanal kasası."""
    with get_connection() as conn:
        if analyst_name:
            rows = conn.execute(
                """
                SELECT settled_at, profit_units, home_team, away_team
                FROM analyst_performance
                WHERE analyst_name = ? AND status IN ('WON','LOST')
                ORDER BY settled_at ASC, id ASC
                """,
                (canonical_analyst(analyst_name),),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT settled_at, profit_units, home_team, away_team
                FROM picks WHERE status IN ('WON','LOST')
                ORDER BY settled_at ASC, created_at ASC
                """
            ).fetchall()
    curve: list[dict[str, Any]] = []
    cumulative = 0.0
    for r in rows:
        profit = float(r["profit_units"] or 0.0)
        cumulative += profit
        curve.append(
            {
                "settled_at": r["settled_at"],
                "match": f'{r["home_team"]} - {r["away_team"]}',
                "profit_units": round(profit, 4),
                "cumulative_units": round(cumulative, 4),
            }
        )
    return curve


def daily_results(limit_days: int = 30) -> list[dict[str, Any]]:
    """Resmi kuponların TSİ gününe (maç başlama tarihi) göre bahis/kâr/ROI özeti, en yeni önce.
    Yalnızca bahis oynanan günler listelenir (PAS günleri seriyi bozmaz)."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT commence_time, final_units, profit_units FROM picks WHERE status IN ('WON','LOST')"
        ).fetchall()
    per_day: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        day = _from_iso(r["commence_time"]).astimezone(config.TIMEZONE).date().isoformat()
        per_day[day][0] += float(r["final_units"])
        per_day[day][1] += float(r["profit_units"] or 0.0)
    out = [
        {
            "day": day,
            "staked": round(staked, 4),
            "profit": round(profit, 4),
            "roi": (profit / staked) if staked > 0 else 0.0,
        }
        for day, (staked, profit) in per_day.items()
    ]
    out.sort(key=lambda d: d["day"], reverse=True)
    return out[: int(limit_days)]


def stop_loss_status() -> dict[str, Any]:
    """Son STOP_LOSS_LOOKBACK_DAYS bahis günü üst üste negatif ROI ise birim çarpanı 0.5."""
    recent = daily_results(config.STOP_LOSS_LOOKBACK_DAYS)
    active = len(recent) >= config.STOP_LOSS_LOOKBACK_DAYS and all(d["roi"] < 0 for d in recent)
    return {
        "active": active,
        "multiplier": config.STOP_LOSS_UNIT_MULTIPLIER if active else 1.0,
        "recent_days": recent,
    }


def stop_loss_multiplier() -> float:
    return float(stop_loss_status()["multiplier"])


# ──────────────────────────────────────────────────────────────────────────────
# shadow_ledger
# ──────────────────────────────────────────────────────────────────────────────
def record_shadow_passes(
    entries: Sequence[tuple[AnalystSignal, MatchData, str]],
    shift: str,
    shift_date: str,
) -> int:
    """PAS geçilen sinyalleri kaydeder. entries: (sinyal, maç, pas_nedeni).
    Zaten resmi kupona dönüşmüş seçimler atlanır. Yazılan satır sayısı döner."""
    written = 0
    now = _now_iso()
    with get_connection() as conn:
        for sig, md, reason in entries:
            clash = conn.execute(
                "SELECT 1 FROM picks WHERE match_id = ? AND market_type = ? AND selection = ?",
                (sig.match_id, sig.market_type, sig.selection),
            ).fetchone()
            if clash is not None:
                continue
            conn.execute(
                """
                INSERT INTO shadow_ledger (
                    created_at, shift, shift_date, match_id, sport, league, home_team, away_team,
                    commence_time, market_type, selection, analyst_name, iddaa_odds, ev_percent,
                    calibrated_prob, hypothetical_units, reason_passed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(match_id, market_type, selection) DO UPDATE SET
                    iddaa_odds = excluded.iddaa_odds,
                    ev_percent = excluded.ev_percent,
                    calibrated_prob = excluded.calibrated_prob,
                    hypothetical_units = excluded.hypothetical_units,
                    reason_passed = excluded.reason_passed
                WHERE shadow_ledger.status = 'PENDING'
                """,
                (
                    now, shift, shift_date, sig.match_id, md.sport, md.league, md.home_team,
                    md.away_team, _to_iso(md.commence_time), sig.market_type, sig.selection,
                    canonical_analyst(sig.analyst_name), sig.iddaa_odds, sig.ev_percent,
                    sig.calibrated_prob, max(sig.suggested_units, 1.0), reason,
                ),
            )
            written += 1
    return written


def get_shadow_entries(limit: int = 200) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM shadow_ledger ORDER BY commence_time DESC, id DESC LIMIT ?", (int(limit),)
        ).fetchall()
    return [dict(r) for r in rows]


def shadow_summary() -> dict[str, Any]:
    """'Sistem seni kaç birimlik kayıptan kurtardı' istatistiği.
    losses_avoided  = PAS geçilip kaybeden bahislerin toplam stake'i
    profits_forgone = PAS geçilip kazanan bahislerin kaçırılan kârı
    net_protected   = losses_avoided − profits_forgone (negatifse PAS'lar pahalıya patlamış)"""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT status, hypothetical_units, hypothetical_profit_units FROM shadow_ledger"
        ).fetchall()
    total = len(rows)
    would_lose = would_win = void = pending = 0
    losses_avoided = profits_forgone = 0.0
    for r in rows:
        if r["status"] == "LOST":
            would_lose += 1
            losses_avoided += float(r["hypothetical_units"])
        elif r["status"] == "WON":
            would_win += 1
            profits_forgone += float(r["hypothetical_profit_units"] or 0.0)
        elif r["status"] == "VOID":
            void += 1
        else:
            pending += 1
    return {
        "total_passed": total,
        "pending": pending,
        "void": void,
        "would_have_lost": would_lose,
        "would_have_won": would_win,
        "losses_avoided_units": round(losses_avoided, 2),
        "profits_forgone_units": round(profits_forgone, 2),
        "net_protected_units": round(losses_avoided - profits_forgone, 2),
    }


if __name__ == "__main__":
    init_db()
    print(f"Veritabanı hazır: {config.DB_PATH}")
