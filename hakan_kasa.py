"""
BetQuant AI - analysts/hakan_kasa.py
====================================
Analist 7: Hakan (Kasa Koruma, Düşük Varyans & Merkezi Risk Denetçisi)

Çift Görevli Mimari:
1) Bağımsız Kantitatif Analist (analyze):
   - Yüksek gerçekleşme olasılığına (>= %58) ve düşük varyansa sahip pazarlarda
     (1X, X2, 1.5 Üst, 3.5 Alt, güvenli handikap ve güçlü taraf seçimleri)
     TR İddaa 1.40+ oran şartını sağlayan kasa koruma fırsatlarını tarar.
2) Merkezi Risk & Portföy Denetçisi (audit_daily_signals):
   - 7 analistin bağımsız sinyallerini oylama/çoğunluk baskısı olmadan tek tek denetler:
     * TR İddaa minimum 1.40 oran bariyeri
     * Minimum +EV (%3.0+) ve minimum güven skoru (13/20+)
     * Aynı maça korelasyonlu ikinci bahis engeli
     * Kasa düşüşü (Drawdown) devre kesicisi (%8'de yarı birim, %15'te tam stop-loss)
     * MBS > 1 kuponlarda RiskMathEngine.evaluate_combo_mbs bileşik marj doğrulaması
     * Sabah rutini için günlük maksimum 1-2 adet en yüksek kaliteli seçimi ayıklar
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

import schemas
from analysts.base import BaseAnalyst, schema_to_dict
from math_engine import (
    BasketballQuantModel,
    FootballQuantModel,
    HockeyQuantModel,
    RiskMathEngine,
)


class HakanKasaAnalyst(BaseAnalyst):
    ANALYST_ID = "hakan_kasa"
    ANALYST_NAME = "Hakan (Kasa Koruma & Risk Denetimi)"
    SPECIALTY = "Düşük Varyanslı Kasa Büyütme, Belirsizlik Cezalı Kelly & Drawdown Kontrolü"
    SUPPORTED_SPORTS = ("football", "basketball", "ice_hockey")

    MIN_SAFE_PROB = 0.57
    MAX_SAFE_ODDS = 2.15

    def _compute_low_variance_prob(
        self,
        match: schemas.MatchData,
        market_type: str,
        selection: str,
    ) -> Optional[float]:
        sport = str(getattr(match, "sport", "")).lower()
        m = market_type.lower().strip()
        s = selection.lower().strip()

        if sport == "football":
            proj = FootballQuantModel.project_match(match.stats, rho=-0.11)
            if m == "h2h":
                if s == "home":
                    return proj.prob_home
                if s == "away":
                    return proj.prob_away
                if s in ("1x", "home_draw"):
                    return proj.prob_home + proj.prob_draw
                if s in ("x2", "draw_away"):
                    return proj.prob_draw + proj.prob_away
            if m == "double_chance":
                if s in ("1x", "home_or_draw"):
                    return proj.prob_home + proj.prob_draw
                if s in ("x2", "draw_or_away"):
                    return proj.prob_draw + proj.prob_away
            if m == "totals" and "_" in s:
                side, line_str = s.split("_", 1)
                try:
                    line = float(line_str)
                except ValueError:
                    return None
                if side == "over" and math.isclose(line, 1.5):
                    return proj.prob_over_1_5
                if side == "under" and math.isclose(line, 3.5):
                    return proj.prob_under_3_5
                if side == "over" and math.isclose(line, 2.5):
                    return proj.prob_over_2_5
                if side == "under" and math.isclose(line, 2.5):
                    return proj.prob_under_2_5
            if m == "btts" and s in ("no", "kg_yok"):
                return proj.prob_btts_no

        elif sport == "basketball":
            b_proj = BasketballQuantModel.project_game(match.stats, league_name=str(getattr(match, "league", "NBA")))
            if m == "h2h":
                return b_proj["prob_home"] if s == "home" else (b_proj["prob_away"] if s == "away" else None)
            if m == "spreads" and "_" in s:
                side, line_str = s.split("_", 1)
                try:
                    return BasketballQuantModel.evaluate_line(b_proj["proj_margin"], b_proj["spread_std"], float(line_str), side)
                except ValueError:
                    return None

        elif sport == "ice_hockey":
            h_proj = HockeyQuantModel.project_game(match.stats)
            if m == "h2h":
                return h_proj["prob_home"] if s == "home" else (h_proj["prob_away"] if s == "away" else None)
            if m == "totals" and f"prob_{s}" in h_proj:
                return h_proj[f"prob_{s}"]

        return None

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        """Hakan'ın bağımsız düşük varyanslı kasa koruma analizi."""
        if not self.supports_match(match):
            return []

        candidates = self.get_iddaa_candidates(
            match,
            min_odds_override=self.min_iddaa_odds,
            max_odds_override=self.MAX_SAFE_ODDS,
        )
        if not candidates:
            return []

        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", "")).lower()
            sel = str(getattr(market_item, "selection", "")).lower()
            iddaa_odds = float(getattr(market_item, "odds", 0.0))

            raw_prob = self._compute_low_variance_prob(match, m_type, sel)
            if raw_prob is None or raw_prob < self.MIN_SAFE_PROB:
                continue

            adj_prob = self.apply_estimation_haircut(raw_prob, match)
            if adj_prob < self.MIN_SAFE_PROB:
                continue

            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)
            # Keskin piyasa ile model arasında büyük ayrışma varsa kasa koruma modu o maçı pas geçer
            if sharp_prob is not None and abs(adj_prob - sharp_prob) > 0.065:
                continue

            stability_bonus = 1.0 if adj_prob >= 0.64 else 0.4
            reasoning = (
                f"Kasa koruma filtresi onaylı: '{m_type}:{sel}' %{adj_prob*100:.1f} yüksek gerçekleşme "
                f"olasılığı ve düşük varyans profiliyle TR İddaa {iddaa_odds:.2f} oranında pozitif değer sunuyor."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=adj_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                confidence_bonus=stability_bonus,
                extra_metrics={"risk_profile": "LOW_VARIANCE_CAPITAL_PRESERVATION"},
            )
            if sig is not None:
                signals.append(sig)

        signals.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return signals

    # -----------------------------------------------------------------------
    # Merkezi Portföy ve Günlük Seçim Denetimi (Sabah Rutini: Maks 1-2 Tercih)
    # -----------------------------------------------------------------------

    def audit_daily_signals(
        self,
        raw_signals: List[schemas.AnalystSignal],
        bankroll_tl: float = 10000.0,
        current_drawdown_pct: float = 0.0,
        max_daily_picks: int = 2,
        min_confidence_20: int = 13,
    ) -> Dict[str, Any]:
        """
        7 analistin bağımsız sinyallerini oylama yapmadan tek tek risk denetiminden geçirir.
        """
        if current_drawdown_pct >= 15.0:
            return {
                "auditor": self.ANALYST_NAME,
                "circuit_breaker_triggered": True,
                "approved_signals": [],
                "rejected_records": [
                    {"match_id": getattr(s, "match_id", ""), "reason": "STOP-LOSS: Drawdown >= %15"}
                    for s in raw_signals
                ],
                "summary": (
                    f"DEVRE KESİCİ AKTİF: Kasa düşüşü %{current_drawdown_pct:.1f} sınırını aştığı için "
                    "bugün tüm işlemler durduruldu."
                ),
            }

        # Tüm analistlerin aynı (match_id, market_type, selection) üzerindeki olasılıklarını topla
        prob_clusters: Dict[tuple, List[float]] = {}
        for s in raw_signals:
            key = (
                str(getattr(s, "match_id", "")),
                str(getattr(s, "market_type", "")),
                str(getattr(s, "selection", "")),
            )
            p_val = float(getattr(s, "calibrated_prob", getattr(s, "true_prob", 0.0)))
            if p_val > 0:
                prob_clusters.setdefault(key, []).append(p_val)

        # En yüksek güven skoru ve +EV'ye göre sırala
        sorted_signals = sorted(
            raw_signals,
            key=lambda s: (
                int(getattr(s, "confidence_score", 0)),
                float(getattr(s, "ev", 0.0)),
            ),
            reverse=True,
        )

        approved: List[Dict[str, Any]] = []
        rejected: List[Dict[str, Any]] = []
        used_match_ids = set()

        for sig in sorted_signals:
            m_id = str(getattr(sig, "match_id", ""))
            m_type = str(getattr(sig, "market_type", ""))
            sel = str(getattr(sig, "selection", ""))
            odd = float(getattr(sig, "iddaa_odds", getattr(sig, "odds", 0.0)))
            ev = float(getattr(sig, "ev", 0.0))
            conf = int(getattr(sig, "confidence_score", 0))
            cal_p = float(getattr(sig, "calibrated_prob", getattr(sig, "true_prob", 0.0)))

            if odd < self.min_iddaa_odds:
                rejected.append({"match_id": m_id, "selection": sel, "reason": f"Oran ({odd:.2f}) < 1.40"})
                continue

            if ev < self.min_ev_threshold or conf < min_confidence_20:
                rejected.append({
                    "match_id": m_id,
                    "selection": sel,
                    "reason": f"Yetersiz EV (+%{ev*100:.1f}) veya güven ({conf}/20 < {min_confidence_20}/20)",
                })
                continue

            if m_id in used_match_ids:
                rejected.append({
                    "match_id": m_id,
                    "selection": sel,
                    "reason": "Aynı maça korelasyonlu ikinci bahis engellendi",
                })
                continue

            if len(approved) >= max_daily_picks:
                rejected.append({
                    "match_id": m_id,
                    "selection": sel,
                    "reason": f"Günlük maksimum {max_daily_picks} tercih kotası dolu",
                })
                continue

            cluster_probs = prob_clusters.get((m_id, m_type, sel), [cal_p])
            kelly_res = RiskMathEngine.uncertainty_penalized_kelly(
                calibrated_prob=cal_p,
                iddaa_odds=odd,
                analyst_probs=cluster_probs,
                kelly_fraction=self.kelly_fraction,
                max_unit_cap=self.max_unit_cap,
            )

            units = float(kelly_res["suggested_units"])
            if current_drawdown_pct >= 8.0:
                units = round(max(1.0, units * 0.5), 2)

            stake_pct = round(units, 2)  # 100 birimlik kasada 1 birim = %1
            stake_tl = round(bankroll_tl * (stake_pct / 100.0), 2)

            record = schema_to_dict(sig)
            record["audited_units"] = units
            record["stake_pct"] = stake_pct
            record["stake_tl"] = stake_tl
            record["analyst_dispersion_std"] = kelly_res["analyst_std"]
            approved.append(record)
            used_match_ids.add(m_id)

        # Eğer seçilen tercihlerde MBS > 1 zorunluluğu varsa bileşik kupon EV kontrolü ekle
        combo_check: Optional[Dict[str, Any]] = None
        if len(approved) >= 2 and any(int(x.get("mbs", 1)) > 1 for x in approved):
            legs = [
                (float(x.get("calibrated_prob", x.get("true_prob", 0.5))), float(x.get("iddaa_odds", 1.40)))
                for x in approved
            ]
            combo_check = RiskMathEngine.evaluate_combo_mbs(legs=legs, correlation_penalty=0.02)

        return {
            "auditor": self.ANALYST_NAME,
            "circuit_breaker_triggered": False,
            "bankroll_tl": bankroll_tl,
            "approved_count": len(approved),
            "approved_signals": approved,
            "rejected_count": len(rejected),
            "rejected_records": rejected,
            "mbs_combo_evaluation": combo_check,
            "summary": (
                f"Denetim tamamlandı: {len(raw_signals)} bağımsız analist sinyalinden "
                f"TR İddaa 1.40+ ve risk eşiklerini geçen en yüksek kaliteli {len(approved)} tercih seçildi."
            ),
        }
