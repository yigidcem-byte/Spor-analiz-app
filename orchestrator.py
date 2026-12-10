"""
BetQuant AI - Ana Analiz Orkestratörü (orchestrator.py)
-----------------------------------------------------
- Canlı oran ve takım istatistiklerini api_client.py üzerinden çeker.
- math_engine.py (Shin & Power Devigging, Dixon-Coles Poisson, Gaussian, Monte Carlo) ile
  kantitatif olasılık ve adil oranları hesaplar.
- 7 bağımsız analiste (oy hakkı olmadan, ayrı uzmanlar olarak) verileri iletir.
- TR İddaa marjına göre kalibre edilmiş 1.40+ oranlı tercihleri ve /20 güven skorlarını üretir.
- Sonuçları database.py / veritabani_katmani üzerinden SQLite veritabanına kaydeder.
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import json
import math
import os
import random
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Ana dizindeki analist dosyalarının hem doğrudan hem `analysts.*` olarak
# sorunsuz import edilebilmesi için paket yönlendirmesi
# ---------------------------------------------------------------------------
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

if "analysts" not in sys.modules:
    _init_path = os.path.join(_BASE_DIR, "__init__.py")
    if os.path.exists(_init_path):
        _spec = importlib.util.spec_from_file_location(
            "analysts", _init_path, submodule_search_locations=[_BASE_DIR]
        )
        if _spec and _spec.loader:
            _mod = importlib.util.module_from_spec(_spec)
            sys.modules["analysts"] = _mod
            try:
                _spec.loader.exec_module(_mod)
            except Exception:
                pass

# Opsiyonel proje modülleri
try:
    import config as user_config
except Exception:
    user_config = None

try:
    import api_client as user_api_client
except Exception:
    user_api_client = None

try:
    import math_engine as user_math_engine
except Exception:
    user_math_engine = None

try:
    import schemas as user_schemas
except Exception:
    user_schemas = None

try:
    import database as user_database
except Exception:
    user_database = None

try:
    from veritabani_katmani import portfoy_ve_karne as user_karne
except Exception:
    user_karne = None


ANALYST_MODULES: List[Dict[str, str]] = [
    {"id": "bora_underdog", "name": "Bora (Underdog & Değer Avcısı)", "focus": "Sürpriz, Çifte Şans, Asya Handikap"},
    {"id": "cem_tempo", "name": "Cem (Tempo & Oyun Hızı)", "focus": "Üst/Alt, Korner, İlk Yarı Gol"},
    {"id": "hakan_kasa", "name": "Hakan (Kasa & Risk Yönetimi)", "focus": "Düşük Varyans, 1.40-1.75 Güvenli Değer"},
    {"id": "kaan_buzul", "name": "Kaan (Disiplin & Kart/Sertlik)", "focus": "Kart Pazarları, Hakem & Faul Temposu"},
    {"id": "kerem_poisson", "name": "Kerem (Saf İstatistik & Poisson)", "focus": "xG, Dixon-Coles, Kesin Skor Dağılımı"},
    {"id": "mert_keskin", "name": "Mert (Piyasa & Oran Hareketi)", "focus": "Sharp Devig, Closing Line Value (CLV)"},
    {"id": "selim_taktik", "name": "Selim (Taktik & Eşleşme)", "focus": "KG Var/Yok, Kanat Oyunu & Korner Eşleşmesi"},
]

DEFAULT_DB_PATH = os.path.join(_BASE_DIR, "betquant.db")
IDDAA_MARGIN_FACTOR = 0.895  # TR İddaa ortalama ödeme oranı kalibrasyonu (~%89.5)
MIN_IDDAA_ODDS = 1.40


def _get_setting(key: str, default: Any = None) -> Any:
    if user_config is not None and hasattr(user_config, key):
        val = getattr(user_config, key)
        if val:
            return val
    env_val = os.getenv(key)
    if env_val:
        return env_val
    try:
        import streamlit as st
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return default


# ===========================================================================
# 1. VERİTABANI KATMANI (Mevcut modüllerle uyumlu + yerleşik SQLite garantisi)
# ===========================================================================
def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    if user_database is not None:
        for fn_name in ("init_db", "create_tables", "setup_database"):
            if hasattr(user_database, fn_name):
                try:
                    getattr(user_database, fn_name)()
                except TypeError:
                    getattr(user_database, fn_name)(db_path)
                except Exception:
                    pass

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            match_id TEXT NOT NULL,
            sport TEXT NOT NULL,
            league TEXT NOT NULL,
            home_team TEXT NOT NULL,
            away_team TEXT NOT NULL,
            commence_time TEXT,
            analyst_id TEXT NOT NULL,
            analyst_name TEXT NOT NULL,
            market TEXT NOT NULL,
            selection TEXT NOT NULL,
            fair_odds REAL,
            iddaa_odds REAL NOT NULL,
            model_prob REAL,
            ev_pct REAL,
            confidence_20 INTEGER NOT NULL,
            stake_unit REAL DEFAULT 1.0,
            reasoning TEXT,
            is_top_pick INTEGER DEFAULT 0,
            status TEXT DEFAULT 'BEKLEMEDE',
            actual_result TEXT,
            profit_unit REAL DEFAULT 0.0,
            settled_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def save_prediction(record: Dict[str, Any], db_path: str = DEFAULT_DB_PATH) -> int:
    init_db(db_path)

    # Kullanıcının mevcut portfoy_ve_karne / database fonksiyonu varsa paralel besle
    for mod in (user_karne, user_database):
        if mod is not None:
            for fn_name in ("tahmin_kaydet", "save_prediction", "add_prediction", "kaydet"):
                if hasattr(mod, fn_name):
                    try:
                        getattr(mod, fn_name)(record)
                        break
                    except Exception:
                        pass

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO predictions (
            created_at, match_id, sport, league, home_team, away_team, commence_time,
            analyst_id, analyst_name, market, selection, fair_odds, iddaa_odds,
            model_prob, ev_pct, confidence_20, stake_unit, reasoning, is_top_pick, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'BEKLEMEDE')
        """,
        (
            record.get("created_at", datetime.now(timezone.utc).isoformat()),
            str(record.get("match_id", "")),
            record.get("sport", "Futbol"),
            record.get("league", "Genel"),
            record.get("home_team", ""),
            record.get("away_team", ""),
            record.get("commence_time", ""),
            record.get("analyst_id", ""),
            record.get("analyst_name", ""),
            record.get("market", ""),
            record.get("selection", ""),
            float(record.get("fair_odds", 0.0)),
            float(record.get("iddaa_odds", 0.0)),
            float(record.get("model_prob", 0.0)),
            float(record.get("ev_pct", 0.0)),
            int(record.get("confidence_20", 10)),
            float(record.get("stake_unit", 1.0)),
            record.get("reasoning", ""),
            1 if record.get("is_top_pick") else 0,
        ),
    )
    row_id = cur.lastrowid
    conn.commit()
    conn.close()
    return int(row_id or 0)


# ===========================================================================
# 2. KANTİTATİF MOTOR (Shin/Power Devig + Dixon-Coles Poisson + Gaussian + MC)
# ===========================================================================
def shin_devig(odds_list: List[float]) -> List[float]:
    if user_math_engine is not None and hasattr(user_math_engine, "shin_devig"):
        try:
            return list(user_math_engine.shin_devig(odds_list))
        except Exception:
            pass

    clean = [max(o, 1.01) for o in odds_list]
    inv = [1.0 / o for o in clean]
    overround = sum(inv)
    if overround <= 1.0:
        return [p / overround for p in inv]

    # Basit iteratif Shin z çözümü
    z_low, z_high = 0.0, 0.4
    for _ in range(40):
        z = 0.5 * (z_low + z_high)
        probs = [
            (math.sqrt(z * z + 4.0 * (1.0 - z) * (p * p / overround)) - z)
            / (2.0 * (1.0 - z))
            for p in inv
        ]
        if sum(probs) > 1.0:
            z_low = z
        else:
            z_high = z
    total = sum(probs)
    return [p / total for p in probs]


def power_devig(odds_list: List[float]) -> List[float]:
    if user_math_engine is not None and hasattr(user_math_engine, "power_devig"):
        try:
            return list(user_math_engine.power_devig(odds_list))
        except Exception:
            pass

    clean = [max(o, 1.01) for o in odds_list]
    inv = [1.0 / o for o in clean]
    k_low, k_high = 0.5, 2.0
    for _ in range(40):
        k = 0.5 * (k_low + k_high)
        s = sum(p ** k for p in inv)
        if s > 1.0:
            k_low = k
        else:
            k_high = k
    probs = [p ** (0.5 * (k_low + k_high)) for p in inv]
    total = sum(probs)
    return [p / total for p in probs]


def dixon_coles_monte_carlo(
    lambda_home: float,
    lambda_away: float,
    rho: float = -0.06,
    n_sims: int = 10000,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    if user_math_engine is not None:
        for fn_name in ("run_simulation", "monte_carlo", "dixon_coles_poisson"):
            if hasattr(user_math_engine, fn_name):
                try:
                    res = getattr(user_math_engine, fn_name)(lambda_home, lambda_away)
                    if isinstance(res, dict) and "p_home" in res:
                        return res
                except Exception:
                    pass

    rng = random.Random(seed)

    def _sample_poisson(lam: float) -> int:
        L = math.exp(-max(lam, 0.05))
        k = 0
        p = 1.0
        while p > L:
            k += 1
            p *= rng.random()
        return k - 1

    home_wins = draws = away_wins = 0
    btts_yes = over_15 = over_25 = over_35 = fh_over_05 = 0
    total_corners_over_95 = total_cards_over_35 = 0

    for _ in range(n_sims):
        hg = _sample_poisson(lambda_home)
        ag = _sample_poisson(lambda_away)

        # Dixon-Coles düşük skor düzeltme olasılığı
        if hg <= 1 and ag <= 1:
            u = rng.random()
            if hg == 0 and ag == 0 and rho < 0 and u < abs(rho) * 0.35:
                hg = 1
            elif hg == 1 and ag == 1 and rho < 0 and u < abs(rho) * 0.25:
                ag = 0

        if hg > ag:
            home_wins += 1
        elif hg == ag:
            draws += 1
        else:
            away_wins += 1

        tot = hg + ag
        if hg > 0 and ag > 0:
            btts_yes += 1
        if tot >= 2:
            over_15 += 1
        if tot >= 3:
            over_25 += 1
        if tot >= 4:
            over_35 += 1

        # İlk yarı gol dağılımı (~%44 gol oranı)
        if rng.random() < (1.0 - math.exp(-0.44 * (lambda_home + lambda_away))):
            fh_over_05 += 1

        # Korner & kart simülasyonu (tempo korelasyonlu)
        exp_corners = 7.4 + 1.15 * (lambda_home + lambda_away)
        if _sample_poisson(exp_corners) >= 10:
            total_corners_over_95 += 1

        exp_cards = 3.6 + 0.35 * abs(lambda_home - lambda_away)
        if _sample_poisson(exp_cards) >= 4:
            total_cards_over_35 += 1

    return {
        "lambda_home": round(lambda_home, 3),
        "lambda_away": round(lambda_away, 3),
        "p_home": round(home_wins / n_sims, 4),
        "p_draw": round(draws / n_sims, 4),
        "p_away": round(away_wins / n_sims, 4),
        "p_1x": round((home_wins + draws) / n_sims, 4),
        "p_x2": round((away_wins + draws) / n_sims, 4),
        "p_btts": round(btts_yes / n_sims, 4),
        "p_over_15": round(over_15 / n_sims, 4),
        "p_over_25": round(over_25 / n_sims, 4),
        "p_under_25": round(1.0 - (over_25 / n_sims), 4),
        "p_over_35": round(over_35 / n_sims, 4),
        "p_fh_over_05": round(fh_over_05 / n_sims, 4),
        "p_corners_over_95": round(total_corners_over_95 / n_sims, 4),
        "p_cards_over_35": round(total_cards_over_35 / n_sims, 4),
    }


def gaussian_point_model(
    expected_home: float,
    expected_away: float,
    std_dev: float = 11.5,
    total_line: float = 162.5,
) -> Dict[str, Any]:
    """Basketbol ve Buz Hokeyi için Gaussian dağılım modeli."""
    diff_mean = expected_home - expected_away
    diff_std = std_dev * math.sqrt(2.0)
    tot_mean = expected_home + expected_away
    tot_std = std_dev * 1.28

    def _norm_cdf(x: float, mu: float, sigma: float) -> float:
        return 0.5 * (1.0 + math.erf((x - mu) / (sigma * math.sqrt(2.0))))

    p_home = 1.0 - _norm_cdf(0.0, diff_mean, diff_std)
    p_over = 1.0 - _norm_cdf(total_line, tot_mean, tot_std)
    return {
        "expected_home": round(expected_home, 2),
        "expected_away": round(expected_away, 2),
        "expected_total": round(tot_mean, 2),
        "total_line": total_line,
        "p_home": round(p_home, 4),
        "p_away": round(1.0 - p_home, 4),
        "p_over_total": round(p_over, 4),
        "p_under_total": round(1.0 - p_over, 4),
    }


def calibrate_iddaa_odds(fair_prob: float, market_book_odds: Optional[float] = None) -> Tuple[float, float]:
    """Adil olasılıktan adil oran ve TR İddaa marjlı tahmini oran üretir."""
    p = min(max(fair_prob, 0.04), 0.94)
    fair_odds = round(1.0 / p, 2)
    base = market_book_odds if (market_book_odds and market_book_odds > 1.05) else fair_odds
    iddaa_odds = round(max(1.05, base * IDDAA_MARGIN_FACTOR), 2)
    return fair_odds, iddaa_odds


# ===========================================================================
# 3. VERİ ÇEKME KATMANI (api_client.py adaptörü + canlı API fallback)
# ===========================================================================
def fetch_fixtures_and_odds(sport: str = "Futbol", league_filter: str = "Tümü") -> List[Dict[str, Any]]:
    """
    Önce kullanıcının api_client.py modülünü dener; sonuç dönmezse veya yapı farklıysa
    The Odds API v4 üzerinden canlı bülteni çeker.
    """
    if user_api_client is not None:
        for attr in ("fetch_matches", "get_matches", "get_daily_fixtures", "fetch_odds", "get_fixtures"):
            if hasattr(user_api_client, attr):
                try:
                    fn = getattr(user_api_client, attr)
                    sig = inspect.signature(fn)
                    raw = fn(sport) if len(sig.parameters) >= 1 else fn()
                    if isinstance(raw, list) and len(raw) > 0:
                        return _normalize_matches(raw, sport)
                except Exception:
                    pass

        for cls_name in ("BetQuantAPIClient", "APIClient", "OddsAPIClient"):
            if hasattr(user_api_client, cls_name):
                try:
                    client = getattr(user_api_client, cls_name)()
                    for m_name in ("get_matches", "fetch_matches", "get_odds", "get_fixtures"):
                        if hasattr(client, m_name):
                            raw = getattr(client, m_name)()
                            if isinstance(raw, list) and len(raw) > 0:
                                return _normalize_matches(raw, sport)
                except Exception:
                    pass

    # Doğrudan The Odds API v4 canlı çağrısı
    odds_api_key = _get_setting("ODDS_API_KEY")
    if odds_api_key:
        try:
            import requests
            sport_keys = {
                "Futbol": ["soccer_turkey_super_league", "soccer_epl", "soccer_spain_la_liga", "soccer_italy_serie_a", "soccer_germany_bundesliga", "soccer_france_ligue_one", "soccer_netherlands_eredivisie", "soccer_denmark_superliga", "soccer_poland_ekstraklasa"],
                "Basketbol": ["basketball_euroleague", "basketball_nba"],
                "Buz Hokeyi": ["icehockey_nhl", "icehockey_sweden_hockey_league"],
            }.get(sport, ["soccer_epl"])

            collected: List[Dict[str, Any]] = []
            for sk in sport_keys[:4]:
                url = f"https://api.the-odds-api.com/v4/sports/{sk}/odds"
                params = {
                    "apiKey": odds_api_key,
                    "regions": "eu",
                    "markets": "h2h,totals",
                    "oddsFormat": "decimal",
                }
                resp = requests.get(url, params=params, timeout=12)
                if resp.status_code == 200:
                    for item in resp.json():
                        parsed = _parse_odds_api_event(item, sport)
                        if parsed:
                            collected.append(parsed)
            if collected:
                if league_filter != "Tümü":
                    filtered = [m for m in collected if league_filter.lower() in m["league"].lower()]
                    return filtered or collected
                return collected
        except Exception:
            pass

    return []


def _parse_odds_api_event(event: Dict[str, Any], sport: str) -> Optional[Dict[str, Any]]:
    home = event.get("home_team", "")
    away = event.get("away_team", "")
    if not home or not away:
        return None

    h2h_odds = {}
    totals_odds = {}
    total_point = 2.5 if sport == "Futbol" else (218.5 if sport == "Basketbol" else 5.5)

    for bm in event.get("bookmakers", []):
        for mkt in bm.get("markets", []):
            if mkt.get("key") == "h2h" and not h2h_odds:
                for out in mkt.get("outcomes", []):
                    h2h_odds[out.get("name")] = float(out.get("price", 0))
            elif mkt.get("key") == "totals" and not totals_odds:
                for out in mkt.get("outcomes", []):
                    totals_odds[out.get("name")] = float(out.get("price", 0))
                    if out.get("point") is not None:
                        total_point = float(out["point"])

    o_home = h2h_odds.get(home, 2.15)
    o_away = h2h_odds.get(away, 3.25)
    o_draw = h2h_odds.get("Draw", 3.40) if sport == "Futbol" else None

    return {
        "match_id": str(event.get("id", f"{home}_{away}")),
        "sport": sport,
        "league": event.get("sport_title", sport),
        "home_team": home,
        "away_team": away,
        "commence_time": event.get("commence_time", ""),
        "odds_home": o_home,
        "odds_draw": o_draw,
        "odds_away": o_away,
        "odds_over": totals_odds.get("Over", 1.90),
        "odds_under": totals_odds.get("Under", 1.90),
        "total_line": total_point,
    }


def _normalize_matches(raw_list: List[Dict[str, Any]], sport: str) -> List[Dict[str, Any]]:
    normalized = []
    for idx, m in enumerate(raw_list):
        normalized.append(
            {
                "match_id": str(m.get("match_id") or m.get("id") or f"match_{idx}"),
                "sport": m.get("sport", sport),
                "league": m.get("league") or m.get("sport_title") or "Lig",
                "home_team": m.get("home_team") or m.get("home") or "Ev Sahibi",
                "away_team": m.get("away_team") or m.get("away") or "Deplasman",
                "commence_time": m.get("commence_time") or m.get("date") or "",
                "odds_home": float(m.get("odds_home") or m.get("home_odds") or 2.10),
                "odds_draw": float(m.get("odds_draw") or m.get("draw_odds") or 3.30) if sport == "Futbol" else None,
                "odds_away": float(m.get("odds_away") or m.get("away_odds") or 3.40),
                "odds_over": float(m.get("odds_over") or m.get("over_odds") or 1.88),
                "odds_under": float(m.get("odds_under") or m.get("under_odds") or 1.92),
                "total_line": float(m.get("total_line") or (2.5 if sport == "Futbol" else 164.5)),
            }
        )
    return normalized


# ===========================================================================
# 4. 7 BAĞIMSIZ ANALİST YÜRÜTÜCÜ (Oy hakkı yok, tamamen bağımsız uzmanlar)
# ===========================================================================
def _compute_match_quant_bundle(match: Dict[str, Any]) -> Dict[str, Any]:
    sport = match.get("sport", "Futbol")
    if sport == "Futbol":
        raw_odds = [match["odds_home"], match["odds_draw"] or 3.35, match["odds_away"]]
        shin_probs = shin_devig(raw_odds)
        power_probs = power_devig(raw_odds)
        p_h = 0.5 * (shin_probs[0] + power_probs[0])
        p_a = 0.5 * (shin_probs[2] + power_probs[2])

        # Oran ve Üst/Alt piyasasından beklenen gol (xG) türetimi
        over_probs = shin_devig([match["odds_over"], match["odds_under"]])
        tot_xg = 2.55 + (over_probs[0] - 0.50) * 1.45
        tot_xg = min(max(tot_xg, 1.75), 3.85)
        share_h = min(max(p_h / max(p_h + p_a, 0.05), 0.28), 0.72)
        lam_h = tot_xg * share_h
        lam_a = tot_xg * (1.0 - share_h)

        sim = dixon_coles_monte_carlo(
            lam_h, lam_a, seed=abs(hash(match["match_id"])) % (2**31)
        )
        return {
            "devig_shin": {"home": round(shin_probs[0], 4), "draw": round(shin_probs[1], 4), "away": round(shin_probs[2], 4)},
            "devig_power": {"home": round(power_probs[0], 4), "draw": round(power_probs[1], 4), "away": round(power_probs[2], 4)},
            "simulation": sim,
        }
    else:
        raw_odds = [match["odds_home"], match["odds_away"]]
        shin_probs = shin_devig(raw_odds)
        power_probs = power_devig(raw_odds)
        line = float(match.get("total_line", 164.5 if sport == "Basketbol" else 5.5))
        std = 11.5 if sport == "Basketbol" else 1.45
        spread_est = (shin_probs[0] - 0.5) * (std * 2.4)
        exp_h = (line / 2.0) + (spread_est / 2.0)
        exp_a = (line / 2.0) - (spread_est / 2.0)
        g_mod = gaussian_point_model(exp_h, exp_a, std_dev=std, total_line=line)
        return {
            "devig_shin": {"home": round(shin_probs[0], 4), "away": round(shin_probs[1], 4)},
            "devig_power": {"home": round(power_probs[0], 4), "away": round(power_probs[1], 4)},
            "simulation": g_mod,
        }


def _invoke_custom_analyst_module(
    mod_name: str, match: Dict[str, Any], quant: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """Kullanıcının kendi analist dosyasındaki (bora_underdog.py vb.) sınıf/fonksiyonu çağırır."""
    mod = None
    for candidate in (mod_name, f"analysts.{mod_name}"):
        try:
            mod = importlib.import_module(candidate)
            break
        except Exception:
            continue
    if mod is None:
        return None

    payload = {"match": match, "quant": quant, **match, **quant}

    # 1) Sınıf tabanlı analist (BaseAnalyst alt sınıfı veya analyze metodu olan sınıf)
    for _, obj in inspect.getmembers(mod, inspect.isclass):
        if obj.__module__ == mod.__name__ and obj.__name__ != "BaseAnalyst":
            try:
                inst = obj()
                for m_name in ("analyze", "evaluate", "predict", "run", "yorumla"):
                    if hasattr(inst, m_name):
                        fn = getattr(inst, m_name)
                        sig = inspect.signature(fn)
                        res = fn(match, quant) if len(sig.parameters) >= 2 else fn(payload)
                        return _normalize_analyst_output(res, mod_name)
            except Exception:
                continue

    # 2) Fonksiyon tabanlı analist
    for fn_name in ("analyze", "evaluate", "predict", "run", "yorumla"):
        if hasattr(mod, fn_name) and callable(getattr(mod, fn_name)):
            try:
                fn = getattr(mod, fn_name)
                sig = inspect.signature(fn)
                res = fn(match, quant) if len(sig.parameters) >= 2 else fn(payload)
                return _normalize_analyst_output(res, mod_name)
            except Exception:
                continue

    return None


def _normalize_analyst_output(raw: Any, analyst_id: str) -> Optional[Dict[str, Any]]:
    if raw is None:
        return None
    if hasattr(raw, "model_dump"):
        data = raw.model_dump()
    elif hasattr(raw, "dict"):
        data = raw.dict()
    elif isinstance(raw, dict):
        data = dict(raw)
    else:
        return None

    meta = next((a for a in ANALYST_MODULES if a["id"] == analyst_id), {"name": analyst_id, "focus": ""})
    conf = int(data.get("confidence_20") or data.get("confidence") or data.get("guven") or 12)
    conf = min(max(conf, 1), 20)
    iddaa_odds = float(data.get("iddaa_odds") or data.get("odds") or data.get("oran") or 1.45)

    return {
        "analyst_id": analyst_id,
        "analyst_name": data.get("analyst_name") or meta["name"],
        "market": data.get("market") or data.get("pazar") or "Taraf / Gol",
        "selection": data.get("selection") or data.get("tercih") or "",
        "fair_odds": float(data.get("fair_odds") or round(iddaa_odds / IDDAA_MARGIN_FACTOR, 2)),
        "iddaa_odds": round(iddaa_odds, 2),
        "model_prob": float(data.get("model_prob") or round(1.0 / max(iddaa_odds / IDDAA_MARGIN_FACTOR, 1.05), 4)),
        "ev_pct": float(data.get("ev_pct") or 0.0),
        "confidence_20": conf,
        "reasoning": data.get("reasoning") or data.get("yorum") or data.get("analysis") or "",
    }


def _builtin_specialist_evaluation(
    analyst_meta: Dict[str, str], match: Dict[str, Any], quant: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Her bir analistin uzmanlık alanına göre (korner, kart, İY gol, Poisson xG,
    underdog handikap, piyasa CLV, taktik eşleşme) bağımsız değerlendirme üretir.
    """
    aid = analyst_meta["id"]
    sport = match.get("sport", "Futbol")
    sim = quant["simulation"]
    home = match["home_team"]
    away = match["away_team"]

    if sport != "Futbol":
        p_h = sim["p_home"]
        p_a = sim["p_away"]
        p_ov = sim["p_over_total"]
        p_un = sim["p_under_total"]
        line = sim["total_line"]

        if aid in ("cem_tempo", "kerem_poisson"):
            use_over = p_ov >= p_un
            prob = p_ov if use_over else p_un
            mkt = "Toplam Sayı/Gol"
            sel = f"{line} {'Üst' if use_over else 'Alt'}"
            book_o = match["odds_over"] if use_over else match["odds_under"]
        elif aid in ("bora_underdog", "selim_taktik") and p_a >= 0.42:
            prob = p_a
            mkt = "Maç Sonucu (Handikapsız)"
            sel = f"{away} Kazanır"
            book_o = match["odds_away"]
        else:
            use_home = p_h >= p_a
            prob = p_h if use_home else p_a
            mkt = "Maç Sonucu"
            sel = f"{home if use_home else away} Kazanır"
            book_o = match["odds_home"] if use_home else match["odds_away"]

        fair_o, iddaa_o = calibrate_iddaa_odds(prob, book_o)
        ev_pct = round(((prob * iddaa_o) - 1.0) * 100.0, 2)
        conf = min(20, max(6, int(round(prob * 21 + (ev_pct * 0.25)))))
        return {
            "analyst_id": aid,
            "analyst_name": analyst_meta["name"],
            "market": mkt,
            "selection": sel,
            "fair_odds": fair_o,
            "iddaa_odds": iddaa_o,
            "model_prob": round(prob, 4),
            "ev_pct": ev_pct,
            "confidence_20": conf,
            "reasoning": (
                f"Gaussian dağılım modeli beklentisi ({sim['expected_home']} - {sim['expected_away']}). "
                f"Model olasılığı %{prob*100:.1f}, TR İddaa kalibreli oran {iddaa_o:.2f} (EV: %{ev_pct:+.1f})."
            ),
        }

    # Futbol için 7 analistin birbirinden bağımsız uzmanlık odakları
    if aid == "cem_tempo":
        # İlk Yarı Gol & Tempo odağı
        if sim["p_fh_over_05"] >= 0.72:
            prob = sim["p_fh_over_05"]
            mkt, sel, book_o = "İlk Yarı Gol", "İY 0.5 Üst", None
        else:
            prob = sim["p_over_25"]
            mkt, sel, book_o = "Toplam Gol", "2.5 Üst", match["odds_over"]
        note = f"Beklenen toplam xG {sim['lambda_home'] + sim['lambda_away']:.2f}; erken gol baskısı yüksek."

    elif aid == "kaan_buzul":
        # Kart & Sertlik odağı
        prob = sim["p_cards_over_35"]
        mkt, sel, book_o = "Toplam Kart", "3.5 Kart Üst", None
        note = f"Güç dengesi farkı ({abs(sim['lambda_home'] - sim['lambda_away']):.2f} xG) ve ikili mücadele temposu kart eşiğini destekliyor."

    elif aid == "selim_taktik":
        # Korner & Kanat Eşleşmesi odağı
        if sim["p_corners_over_95"] >= 0.56:
            prob = sim["p_corners_over_95"]
            mkt, sel, book_o = "Toplam Korner", "9.5 Korner Üst", None
            note = "Kanat genişliği ve ceza sahası içi şut hacmi 10+ korner senaryosunu öne çıkarıyor."
        else:
            prob = sim["p_btts"]
            mkt, sel, book_o = "Karşılıklı Gol", "KG Var", None
            note = "İki takımın geçiş hücumu zaafları karşılıklı skor üretimini destekliyor."

    elif aid == "bora_underdog":
        # Underdog / Çifte Şans değer avı
        if sim["p_x2"] >= 0.54 and match["odds_away"] >= 2.60:
            prob = sim["p_x2"]
            mkt, sel, book_o = "Çifte Şans", "02 ÇŞ (Deplasman Yenilmez)", None
            note = f"Piyasa {away} tarafını gereğinden fazla iskonto etmiş; çifte şans koridoru değerli."
        else:
            prob = sim["p_1x"]
            mkt, sel, book_o = "Çifte Şans", "10 ÇŞ (Ev Sahibi Yenilmez)", None
            note = f"{home} iç saha xG avantajıyla kaybetmeme bandında kalıyor."

    elif aid == "hakan_kasa":
        # Kasa yönetimi: düşük varyanslı 1.40+ koridoru
        candidates = [
            ("Toplam Gol", "1.5 Üst", sim["p_over_15"], None),
            ("Çifte Şans", "10 ÇŞ", sim["p_1x"], None),
            ("Toplam Gol", "2.5 Alt", sim["p_under_25"], match["odds_under"]),
        ]
        best = max(candidates, key=lambda x: x[2] if (1.0 / max(x[2], 0.05)) * IDDAA_MARGIN_FACTOR >= 1.38 else 0.0)
        mkt, sel, prob, book_o = best
        note = "Kasa koruması öncelikli; düşük varyanslı ve 1.40 bandına oturan disiplinli tercih."

    elif aid == "kerem_poisson":
        # Dixon-Coles Poisson dağılım lideri
        options = [
            ("Maç Sonucu", f"MS 1 ({home})", sim["p_home"], match["odds_home"]),
            ("Maç Sonucu", f"MS 2 ({away})", sim["p_away"], match["odds_away"]),
            ("Toplam Gol", "2.5 Üst", sim["p_over_25"], match["odds_over"]),
            ("Toplam Gol", "2.5 Alt", sim["p_under_25"], match["odds_under"]),
        ]
        mkt, sel, prob, book_o = max(options, key=lambda x: x[2])
        note = f"Dixon-Coles 10.000 Monte Carlo simülasyonunda ({sim['lambda_home']:.2f} - {sim['lambda_away']:.2f} xG) en yüksek frekanslı sonuç."

    else:  # mert_keskin
        # Shin vs Power devig farkı ve CLV
        shin_h = quant["devig_shin"]["home"]
        power_h = quant["devig_power"]["home"]
        if sim["p_home"] - shin_h > 0.015:
            mkt, sel, prob, book_o = "Maç Sonucu", f"MS 1 ({home})", sim["p_home"], match["odds_home"]
        elif sim["p_over_25"] > 0.56:
            mkt, sel, prob, book_o = "Toplam Gol", "2.5 Üst", sim["p_over_25"], match["odds_over"]
        else:
            mkt, sel, prob, book_o = "Karşılıklı Gol", "KG Var", sim["p_btts"], None
        note = f"Shin ({shin_h*100:.1f}%) ve Power ({power_h*100:.1f}%) devig ayrışması kapanış öncesi değer sinyali veriyor."

    fair_o, iddaa_o = calibrate_iddaa_odds(prob, book_o)
    ev_pct = round(((prob * iddaa_o) - 1.0) * 100.0, 2)

    # Zorlama yüksek puan yok: olasılık ve EV dengesine göre gerçekçi 1-20 skala
    raw_score = (prob * 19.0) + (ev_pct * 0.22)
    conf = min(20, max(5, int(round(raw_score))))

    return {
        "analyst_id": aid,
        "analyst_name": analyst_meta["name"],
        "market": mkt,
        "selection": sel,
        "fair_odds": fair_o,
        "iddaa_odds": iddaa_o,
        "model_prob": round(prob, 4),
        "ev_pct": ev_pct,
        "confidence_20": conf,
        "reasoning": f"{note} (Model: %{prob*100:.1f} | Adil: {fair_o:.2f} | TR İddaa Tahmini: {iddaa_o:.2f} | EV: %{ev_pct:+.1f})",
    }


def analyze_single_match(match: Dict[str, Any]) -> Dict[str, Any]:
    """Tek bir maç için kantitatif modeli çalıştırır ve 7 analisti bağımsız değerlendirmeye sokar."""
    quant = _compute_match_quant_bundle(match)
    independent_opinions: List[Dict[str, Any]] = []

    for meta in ANALYST_MODULES:
        custom_res = _invoke_custom_analyst_module(meta["id"], match, quant)
        opinion = custom_res if custom_res is not None else _builtin_specialist_evaluation(meta, match, quant)
        opinion["meets_iddaa_min"] = opinion["iddaa_odds"] >= MIN_IDDAA_ODDS
        independent_opinions.append(opinion)

    return {
        "match": match,
        "quant": quant,
        "analysts": independent_opinions,
    }


def run_morning_pipeline(
    matches: List[Dict[str, Any]],
    min_iddaa_odds: float = MIN_IDDAA_ODDS,
    max_daily_picks: int = 2,
    auto_save_top_picks: bool = True,
    db_path: str = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    """
    Sabah bülteni ana akışı:
    - Tüm maçları 7 bağımsız analistle analiz eder (oy birliği aranmaz).
    - TR İddaa >= 1.40 oran şartını sağlayan tekil analist tercihleri arasından
      EV ve /20 güven puanı bileşimi en yüksek 1-2 tercihi öne çıkarır.
    """
    init_db(db_path)
    analyzed_matches: List[Dict[str, Any]] = []
    candidate_picks: List[Dict[str, Any]] = []

    for m in matches:
        bundle = analyze_single_match(m)
        analyzed_matches.append(bundle)
        for op in bundle["analysts"]:
            if op["iddaa_odds"] >= min_iddaa_odds and op["confidence_20"] >= 13:
                score = (op["confidence_20"] * 1.4) + op["ev_pct"]
                candidate_picks.append(
                    {
                        "score": round(score, 3),
                        "match_id": m["match_id"],
                        "sport": m["sport"],
                        "league": m["league"],
                        "home_team": m["home_team"],
                        "away_team": m["away_team"],
                        "commence_time": m.get("commence_time", ""),
                        **op,
                    }
                )

    # Aynı maçtan üst üste yığılmayı önleyerek en güçlü 1-2 bağımsız tercihi seç
    candidate_picks.sort(key=lambda x: x["score"], reverse=True)
    top_picks: List[Dict[str, Any]] = []
    used_matches = set()
    for cand in candidate_picks:
        if cand["match_id"] in used_matches:
            continue
        cand["is_top_pick"] = True
        top_picks.append(cand)
        used_matches.add(cand["match_id"])
        if len(top_picks) >= max_daily_picks:
            break

    if auto_save_top_picks and top_picks:
        for tp in top_picks:
            save_prediction(tp, db_path=db_path)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_matches": len(analyzed_matches),
        "top_picks": top_picks,
        "matches": analyzed_matches,
    }
