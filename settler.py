"""
BetQuant AI - Otomatik Sonuçlandırma ve Analist Karne Güncelleyici (settler.py)
------------------------------------------------------------------------------
- SQLite veritabanındaki 'BEKLEMEDE' durumundaki tahminleri tarar.
- Biten maç skorlarını api_client.py veya The Odds API /scores üzerinden çeker.
- Tahminleri KAZANDI / KAYBETTİ / İADE olarak sonuçlandırıp birim kâr/zararı işler.
- 7 analistin ayrı ayrı ROI %, isabet oranı ve ortalama /20 güven karnesini hesaplar.
"""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from orchestrator import (
    ANALYST_MODULES,
    DEFAULT_DB_PATH,
    _get_setting,
    init_db,
    user_api_client,
    user_database,
    user_karne,
)


def get_predictions(
    status_filter: Optional[str] = None, db_path: str = DEFAULT_DB_PATH
) -> List[Dict[str, Any]]:
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    if status_filter and status_filter != "TÜMÜ":
        cur.execute(
            "SELECT * FROM predictions WHERE status = ? ORDER BY id DESC",
            (status_filter,),
        )
    else:
        cur.execute("SELECT * FROM predictions ORDER BY id DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def evaluate_selection_outcome(
    market: str,
    selection: str,
    home_score: int,
    away_score: int,
    ht_home: Optional[int] = None,
    ht_away: Optional[int] = None,
    total_corners: Optional[int] = None,
    total_cards: Optional[int] = None,
) -> Optional[str]:
    """
    Maç skoruna ve varsa yarı/korner/kart verilerine göre tahminin
    'KAZANDI', 'KAYBETTİ' veya 'İADE' sonucunu döndürür.
    Veri yetersizse None döner.
    """
    mkt = (market or "").lower()
    sel = (selection or "").lower()
    total_goals = home_score + away_score

    # 1) Maç Sonucu
    if "ms 1" in sel or ("maç sonucu" in mkt and "ev sahibi" in sel):
        return "KAZANDI" if home_score > away_score else "KAYBETTİ"
    if "ms 2" in sel or ("maç sonucu" in mkt and "deplasman" in sel):
        return "KAZANDI" if away_score > home_score else "KAYBETTİ"
    if "ms x" in sel or "beraberlik" in sel:
        return "KAZANDI" if home_score == away_score else "KAYBETTİ"

    # 2) Çifte Şans
    if "10 çş" in sel or "1x" in sel:
        return "KAZANDI" if home_score >= away_score else "KAYBETTİ"
    if "02 çş" in sel or "x2" in sel:
        return "KAZANDI" if away_score >= home_score else "KAYBETTİ"
    if "12 çş" in sel or sel.strip() == "12":
        return "KAZANDI" if home_score != away_score else "KAYBETTİ"

    # 3) Karşılıklı Gol
    if "kg var" in sel:
        return "KAZANDI" if (home_score > 0 and away_score > 0) else "KAYBETTİ"
    if "kg yok" in sel:
        return "KAZANDI" if (home_score == 0 or away_score == 0) else "KAYBETTİ"

    # 4) İlk Yarı Gol
    if "iy" in sel or "ilk yarı" in mkt:
        if ht_home is None or ht_away is None:
            return None
        ht_tot = ht_home + ht_away
        m_num = re.search(r"(\d+(?:\.\d+)?)", sel)
        line = float(m_num.group(1)) if m_num else 0.5
        if "üst" in sel:
            return "KAZANDI" if ht_tot > line else "KAYBETTİ"
        if "alt" in sel:
            return "KAZANDI" if ht_tot < line else "KAYBETTİ"

    # 5) Korner Pazarları
    if "korner" in mkt or "korner" in sel:
        if total_corners is None:
            return None
        m_num = re.search(r"(\d+(?:\.\d+)?)", sel)
        line = float(m_num.group(1)) if m_num else 9.5
        if "üst" in sel:
            return "KAZANDI" if total_corners > line else "KAYBETTİ"
        if "alt" in sel:
            return "KAZANDI" if total_corners < line else "KAYBETTİ"

    # 6) Kart Pazarları
    if "kart" in mkt or "kart" in sel:
        if total_cards is None:
            return None
        m_num = re.search(r"(\d+(?:\.\d+)?)", sel)
        line = float(m_num.group(1)) if m_num else 3.5
        if "üst" in sel:
            return "KAZANDI" if total_cards > line else "KAYBETTİ"
        if "alt" in sel:
            return "KAZANDI" if total_cards < line else "KAYBETTİ"

    # 7) Genel Toplam Gol / Sayı Alt-Üst
    m_num = re.search(r"(\d+(?:\.\d+)?)", sel)
    if m_num and ("üst" in sel or "alt" in sel):
        line = float(m_num.group(1))
        if "üst" in sel:
            if total_goals > line:
                return "KAZANDI"
            if total_goals == line:
                return "İADE"
            return "KAYBETTİ"
        if "alt" in sel:
            if total_goals < line:
                return "KAZANDI"
            if total_goals == line:
                return "İADE"
            return "KAYBETTİ"

    return None


def settle_single_prediction(
    prediction_id: int,
    home_score: int,
    away_score: int,
    ht_home: Optional[int] = None,
    ht_away: Optional[int] = None,
    total_corners: Optional[int] = None,
    total_cards: Optional[int] = None,
    forced_status: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT * FROM predictions WHERE id = ?", (prediction_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "Tahmin kaydı bulunamadı."}

    pred = dict(row)
    status = forced_status or evaluate_selection_outcome(
        pred["market"],
        pred["selection"],
        home_score,
        away_score,
        ht_home=ht_home,
        ht_away=ht_away,
        total_corners=total_corners,
        total_cards=total_cards,
    )

    if status is None:
        conn.close()
        return {
            "ok": False,
            "error": "Bu pazar (ör. korner/kart/İY) için ek istatistik gerekli.",
        }

    stake = float(pred.get("stake_unit") or 1.0)
    odds = float(pred.get("iddaa_odds") or 1.0)
    if status == "KAZANDI":
        profit = round(stake * (odds - 1.0), 3)
    elif status == "KAYBETTİ":
        profit = round(-stake, 3)
    else:
        profit = 0.0

    score_str = f"{home_score}-{away_score}"
    if ht_home is not None and ht_away is not None:
        score_str += f" (İY {ht_home}-{ht_away})"
    if total_corners is not None:
        score_str += f" | Korner: {total_corners}"
    if total_cards is not None:
        score_str += f" | Kart: {total_cards}"

    settled_at = datetime.now(timezone.utc).isoformat()
    cur.execute(
        """
        UPDATE predictions
        SET status = ?, actual_result = ?, profit_unit = ?, settled_at = ?
        WHERE id = ?
        """,
        (status, score_str, profit, settled_at, prediction_id),
    )
    conn.commit()
    conn.close()

    for mod in (user_karne, user_database):
        if mod is not None:
            for fn_name in ("sonuclandir", "settle_prediction", "update_result"):
                if hasattr(mod, fn_name):
                    try:
                        getattr(mod, fn_name)(prediction_id, status, profit)
                        break
                    except Exception:
                        pass

    return {"ok": True, "id": prediction_id, "status": status, "profit_unit": profit, "actual_result": score_str}


def _fetch_completed_scores_from_api() -> Dict[str, Tuple[int, int]]:
    """The Odds API /scores veya api_client.py üzerinden biten maç skorlarını çeker."""
    scores_map: Dict[str, Tuple[int, int]] = {}

    if user_api_client is not None:
        for fn_name in ("fetch_scores", "get_scores", "get_completed_matches"):
            if hasattr(user_api_client, fn_name):
                try:
                    data = getattr(user_api_client, fn_name)()
                    if isinstance(data, dict):
                        scores_map.update(data)
                except Exception:
                    pass

    odds_api_key = _get_setting("ODDS_API_KEY")
    if odds_api_key:
        try:
            import requests
            for sk in [
                "soccer_turkey_super_league",
                "soccer_epl",
                "soccer_spain_la_liga",
                "soccer_italy_serie_a",
                "soccer_germany_bundesliga",
                "basketball_euroleague",
                "basketball_nba",
            ]:
                url = f"https://api.the-odds-api.com/v4/sports/{sk}/scores"
                resp = requests.get(
                    url, params={"apiKey": odds_api_key, "daysFrom": 2}, timeout=10
                )
                if resp.status_code == 200:
                    for ev in resp.json():
                        if ev.get("completed") and ev.get("scores"):
                            sc = {s["name"]: int(s["score"]) for s in ev["scores"] if s.get("score") is not None}
                            h_name = ev.get("home_team", "")
                            a_name = ev.get("away_team", "")
                            if h_name in sc and a_name in sc:
                                scores_map[str(ev.get("id"))] = (sc[h_name], sc[a_name])
                                scores_map[f"{h_name}_{a_name}".lower()] = (sc[h_name], sc[a_name])
        except Exception:
            pass

    return scores_map


def auto_settle_pending(db_path: str = DEFAULT_DB_PATH) -> Dict[str, Any]:
    """Beklemedeki tüm tahminleri API skorlarıyla otomatik eşleştirip sonuçlandırır."""
    pending = get_predictions(status_filter="BEKLEMEDE", db_path=db_path)
    if not pending:
        return {"checked": 0, "settled": 0, "needs_manual": 0}

    scores_map = _fetch_completed_scores_from_api()
    settled_count = 0
    needs_manual = 0

    for p in pending:
        key_id = str(p.get("match_id", ""))
        key_teams = f"{p.get('home_team', '')}_{p.get('away_team', '')}".lower()
        score_pair = scores_map.get(key_id) or scores_map.get(key_teams)
        if not score_pair:
            continue

        res = settle_single_prediction(
            p["id"], home_score=score_pair[0], away_score=score_pair[1], db_path=db_path
        )
        if res.get("ok"):
            settled_count += 1
        else:
            needs_manual += 1

    return {
        "checked": len(pending),
        "settled": settled_count,
        "needs_manual": needs_manual,
    }


def get_analyst_scorecards(db_path: str = DEFAULT_DB_PATH) -> List[Dict[str, Any]]:
    """7 analistin her biri için ayrı ROI %, isabet oranı ve birim kâr karnesi çıkarır."""
    all_preds = get_predictions(status_filter="TÜMÜ", db_path=db_path)
    cards: List[Dict[str, Any]] = []

    for meta in ANALYST_MODULES:
        aid = meta["id"]
        mine = [p for p in all_preds if p.get("analyst_id") == aid]
        settled = [p for p in mine if p.get("status") in ("KAZANDI", "KAYBETTİ", "İADE")]
        won = [p for p in settled if p.get("status") == "KAZANDI"]
        lost = [p for p in settled if p.get("status") == "KAYBETTİ"]

        total_staked = sum(float(p.get("stake_unit") or 1.0) for p in settled)
        net_profit = sum(float(p.get("profit_unit") or 0.0) for p in settled)
        roi_pct = round((net_profit / total_staked) * 100.0, 2) if total_staked > 0 else 0.0
        decided = len(won) + len(lost)
        win_rate = round((len(won) / decided) * 100.0, 1) if decided > 0 else 0.0
        avg_odds = round(sum(float(p.get("iddaa_odds") or 0.0) for p in mine) / len(mine), 2) if mine else 0.0
        avg_conf = round(sum(int(p.get("confidence_20") or 0) for p in mine) / len(mine), 1) if mine else 0.0

        cards.append(
            {
                "analyst_id": aid,
                "Analist": meta["name"],
                "Uzmanlık": meta["focus"],
                "Toplam Tercih": len(mine),
                "Sonuçlanan": len(settled),
                "Kazanan": len(won),
                "Kaybeden": len(lost),
                "İsabet (%)": win_rate,
                "Ort. İddaa Oranı": avg_odds,
                "Ort. Güven (/20)": avg_conf,
                "Net Birim": round(net_profit, 2),
                "ROI (%)": roi_pct,
            }
        )

    cards.sort(key=lambda x: (x["ROI (%)"], x["Net Birim"]), reverse=True)
    return cards
