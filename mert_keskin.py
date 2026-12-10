"""
BetQuant AI - analysts/mert_keskin.py
=====================================
Analist 2: Mert (Keskin Para, Shin/Power Devig & Closing Line Value Uzmanı)

Uzmanlık Alanı:
- 3 yönlü pazarlar (1-X-2) için Hyun Song Shin (1991/1993) Insider-Trading Devigging
- 2 yönlü pazarlar (Alt/Üst, Handikap, KG) için Power Devigging
- Pinnacle, Betfair Exchange, Matchbook ve LowVig konsensüsü (Log-Opinion Pool)
- Gün içi oran düşüş hızı (Steam Move), Reverse Line Movement (RLM) ve TR İddaa
  oran güncelleme gecikmesinden doğan saf CLV (Closing Line Value) fırsatları
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import schemas
from analysts.base import BaseAnalyst
from math_engine import DevigEngine, ProbabilityCalibrator, SHARP_WEIGHTS

RETAIL_BOOKS = ("onexbet", "unibet_eu", "williamhill", "bet365")


class MertKeskinAnalyst(BaseAnalyst):
    ANALYST_ID = "mert_keskin"
    ANALYST_NAME = "Mert (Keskin Para & CLV)"
    SPECIALTY = "Shin & Power Devigging, Sharp Steam & TR İddaa CLV Arbitrajı"
    SUPPORTED_SPORTS = ("football", "basketball", "ice_hockey")

    def __init__(self, min_clv_edge: float = 0.032, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.min_clv_edge = float(min_clv_edge)

    @staticmethod
    def _inspect_market_microstructure(
        match: schemas.MatchData,
        market_type: str,
        selection: str,
    ) -> Dict[str, Any]:
        """
        Aynı maç ve pazar için keskin büroların ağırlıklı marjsız olasılığını,
        perakende büro sapmasını ve zaman damgası bazlı oran hareketini (steam) çıkarır.
        """
        odds_list = getattr(match, "odds_list", []) or []
        line_suffix = selection.split("_", 1)[1] if "_" in selection else ""

        by_bm_latest: Dict[str, Dict[str, Tuple[float, datetime]]] = {}
        by_bm_earliest: Dict[str, Dict[str, Tuple[float, datetime]]] = {}

        for item in odds_list:
            m_type = str(getattr(item, "market_type", "")).lower()
            if m_type != market_type:
                continue
            bm = str(getattr(item, "bookmaker", "")).lower()
            if bm == "iddaa_tr":
                continue
            sel = str(getattr(item, "selection", "")).lower()
            odd_val = float(getattr(item, "odds", 0.0))
            if odd_val <= 1.0:
                continue

            if market_type == "totals" and line_suffix:
                if not sel.endswith(f"_{line_suffix}"):
                    continue
            elif market_type == "spreads" and line_suffix:
                try:
                    t_abs = abs(float(line_suffix))
                    i_abs = abs(float(sel.split("_", 1)[1]))
                    if not math.isclose(t_abs, i_abs, abs_tol=1e-4):
                        continue
                except (ValueError, IndexError):
                    continue

            ts = getattr(item, "timestamp", datetime.now(timezone.utc))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)

            cur_lat = by_bm_latest.setdefault(bm, {}).get(sel)
            if cur_lat is None or ts >= cur_lat[1]:
                by_bm_latest[bm][sel] = (odd_val, ts)

            cur_ear = by_bm_earliest.setdefault(bm, {}).get(sel)
            if cur_ear is None or ts <= cur_ear[1]:
                by_bm_earliest[bm][sel] = (odd_val, ts)

        sharp_probs: List[float] = []
        sharp_weights: List[float] = []
        retail_probs: List[float] = []
        pinnacle_curr: Optional[float] = None
        pinnacle_open: Optional[float] = None
        sharp_book_count = 0

        for bm, sel_map in by_bm_latest.items():
            if selection not in sel_map or len(sel_map) < 2:
                continue
            ordered_sels = sorted(sel_map.keys())
            ordered_odds = [sel_map[s][0] for s in ordered_sels]
            devigged = DevigEngine.devig_market(ordered_odds, market_type=market_type)
            p_clean = float(np.clip(devigged[ordered_sels.index(selection)], 1e-4, 1.0 - 1e-4))

            if bm in SHARP_WEIGHTS:
                sharp_probs.append(p_clean)
                sharp_weights.append(SHARP_WEIGHTS[bm])
                sharp_book_count += 1
                if bm == "pinnacle":
                    pinnacle_curr = sel_map[selection][0]
                    if bm in by_bm_earliest and selection in by_bm_earliest[bm]:
                        pinnacle_open = by_bm_earliest[bm][selection][0]
            elif bm in RETAIL_BOOKS:
                retail_probs.append(p_clean)

        if not sharp_probs:
            return {"valid": False}

        sharp_consensus = ProbabilityCalibrator.log_opinion_pool(sharp_probs, sharp_weights)
        retail_consensus = float(np.mean(retail_probs)) if retail_probs else sharp_consensus

        # Keskin bürolar halk/perakende bürolardan daha yüksek olasılık veriyorsa sharp-retail gap pozitif
        sharp_vs_retail_gap = sharp_consensus - retail_consensus

        steam_drop_pct = 0.0
        if pinnacle_open and pinnacle_curr and pinnacle_open > 1.0:
            steam_drop_pct = ((pinnacle_open - pinnacle_curr) / pinnacle_open) * 100.0

        return {
            "valid": True,
            "sharp_consensus": sharp_consensus,
            "retail_consensus": retail_consensus,
            "sharp_vs_retail_gap": sharp_vs_retail_gap,
            "sharp_book_count": sharp_book_count,
            "pinnacle_open": pinnacle_open,
            "pinnacle_curr": pinnacle_curr,
            "steam_drop_pct": steam_drop_pct,
        }

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        if not self.supports_match(match):
            return []

        candidates = self.get_iddaa_candidates(match)
        if not candidates:
            return []

        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", ""))
            sel = str(getattr(market_item, "selection", ""))
            iddaa_odds = float(getattr(market_item, "odds", 0.0))

            micro = self._inspect_market_microstructure(match, m_type, sel)
            if not micro.get("valid"):
                continue

            sharp_p = float(micro["sharp_consensus"])
            fair_sharp_odds = 1.0 / sharp_p
            clv_edge = (sharp_p * iddaa_odds) - 1.0

            if clv_edge < self.min_clv_edge:
                continue

            # Keskin para sinyali için ekstra doğrulama puanı
            steam_pct = float(micro["steam_drop_pct"])
            sr_gap = float(micro["sharp_vs_retail_gap"])
            book_cnt = int(micro["sharp_book_count"])

            bonus = 0.0
            if book_cnt >= 2:
                bonus += 0.8
            if steam_pct >= 3.5:
                bonus += 1.2
            if sr_gap >= 0.025:
                bonus += 0.8

            # Mert doğrudan devigged keskin olasılığı baz alır (çift büzüşme yapmamak için sharp_prob=None)
            steam_txt = (
                f" Pinnacle açılış {micro['pinnacle_open']:.2f} -> {micro['pinnacle_curr']:.2f} "
                f"(%{steam_pct:.1f} düşüş)."
                if steam_pct >= 2.0 and micro.get("pinnacle_open")
                else ""
            )
            devig_method = "Shin (1993)" if m_type == "h2h" else "Power Devig"
            reasoning = (
                f"{devig_method} ile {book_cnt} keskin bürodan temizlenen adil olasılık %{sharp_p*100:.1f} "
                f"(adil oran: {fair_sharp_odds:.2f}), ancak TR İddaa {iddaa_odds:.2f} oranında kaldı.{steam_txt} "
                f"Beklenen kapanış değeri (CLV) avantajı: +%{clv_edge*100:.1f}."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=sharp_p,
                sharp_prob=None,
                reasoning=reasoning,
                confidence_bonus=bonus,
                min_ev_override=self.min_clv_edge,
                extra_metrics={
                    "devig_method": devig_method,
                    "sharp_book_count": book_cnt,
                    "sharp_fair_odds": round(fair_sharp_odds, 3),
                    "steam_drop_pct": round(steam_pct, 2),
                    "sharp_vs_retail_gap_pct": round(sr_gap * 100.0, 2),
                },
            )
            if sig is not None:
                signals.append(sig)

        signals.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return signals
