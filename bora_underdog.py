"""
BetQuant AI - analysts/bora_underdog.py
=======================================
Analist 5: Bora (Asimetrik Sürpriz, Public Fade & Underdog Değer Avcısı)

Uzmanlık Alanı:
- Büyük kulüp / popüler favori isimlerine yığılan perakende bahisleri (Public Overbet)
  karşısında değeri şişen underdog taraflarını (1X, X2, Beraberlik X, +0.5 / +1.5 Handikap
  ve yüksek oranlı direkt sürpriz galibiyetleri) avlar
- 1.65 - 6.50 İddaa oran bandında asimetrik getiri/risk profili arar
- Düşük isabet frekansını telafi etmek için en az +%5.0 net EV ve muhafazakar güven puanı uygular
"""

from __future__ import annotations

from typing import Any, List, Optional

import numpy as np

import schemas
from analysts.base import BaseAnalyst
from math_engine import (
    BasketballQuantModel,
    DevigEngine,
    FootballQuantModel,
    HockeyQuantModel,
)


class BoraUnderdogAnalyst(BaseAnalyst):
    ANALYST_ID = "bora_underdog"
    ANALYST_NAME = "Bora (Asimetrik Sürpriz & Underdog)"
    SPECIALTY = "Public Bias Fade, Çifte Şans, Pozitif Handikap & Underdog Asimetrisi"
    SUPPORTED_SPORTS = ("football", "basketball", "ice_hockey")

    MIN_UNDERDOG_ODDS = 1.65
    MAX_UNDERDOG_ODDS = 6.50
    MIN_UNDERDOG_EV = 0.05  # Sürpriz bahislerde minimum %5 net değer avantajı

    def _model_underdog_prob(
        self,
        match: schemas.MatchData,
        market_type: str,
        selection: str,
    ) -> Optional[float]:
        sport = str(getattr(match, "sport", "")).lower()
        m = market_type.lower().strip()
        s = selection.lower().strip()

        if sport == "football":
            proj = FootballQuantModel.project_match(match.stats, rho=-0.12)
            if m == "h2h":
                if s == "home" and proj.prob_home < proj.prob_away:
                    return proj.prob_home
                if s == "away" and proj.prob_away < proj.prob_home:
                    return proj.prob_away
                if s == "draw":
                    return proj.prob_draw
                if s in ("1x", "home_draw") and proj.prob_home <= proj.prob_away:
                    return proj.prob_home + proj.prob_draw
                if s in ("x2", "draw_away") and proj.prob_away <= proj.prob_home:
                    return proj.prob_away + proj.prob_draw
            if m == "double_chance":
                if s in ("1x", "home_or_draw") and proj.prob_home <= proj.prob_away:
                    return proj.prob_home + proj.prob_draw
                if s in ("x2", "draw_or_away") and proj.prob_away <= proj.prob_home:
                    return proj.prob_away + proj.prob_draw
            if m == "spreads" and "_" in s:
                side, line_str = s.split("_", 1)
                try:
                    line = float(line_str)
                except ValueError:
                    return None
                if line > 0:
                    if side == "home":
                        sk = FootballQuantModel.skellam_handicap_probs(proj.lambda_home, proj.lambda_away, line)
                        return sk["handicap_cover"] / max(1e-6, 1.0 - sk["handicap_push"])
                    if side == "away":
                        sk = FootballQuantModel.skellam_handicap_probs(proj.lambda_home, proj.lambda_away, -line)
                        return sk["handicap_lose"] / max(1e-6, 1.0 - sk["handicap_push"])

        elif sport == "basketball":
            b_proj = BasketballQuantModel.project_game(match.stats, league_name=str(getattr(match, "league", "NBA")))
            if m == "h2h":
                if s == "home" and b_proj["prob_home"] < 0.46:
                    return b_proj["prob_home"]
                if s == "away" and b_proj["prob_away"] < 0.46:
                    return b_proj["prob_away"]
            if m == "spreads" and "_" in s:
                side, line_str = s.split("_", 1)
                try:
                    line = float(line_str)
                    if line > 0:
                        return BasketballQuantModel.evaluate_line(b_proj["proj_margin"], b_proj["spread_std"], line, side)
                except ValueError:
                    return None

        elif sport == "ice_hockey":
            h_proj = HockeyQuantModel.project_game(match.stats)
            if m == "h2h":
                if s == "home" and h_proj["prob_home"] < 0.47:
                    return h_proj["prob_home"]
                if s == "away" and h_proj["prob_away"] < 0.47:
                    return h_proj["prob_away"]
            if m == "spreads" and "_" in s:
                if s == "away_+1.5":
                    return h_proj["prob_away_+1.5"]

        return None

    @staticmethod
    def _retail_overbet_bias(match: schemas.MatchData, market_type: str, selection: str, sharp_p: float) -> float:
        """Perakende bürolar keskin piyasaya göre underdog'a daha düşük olasılık veriyorsa halk favoriye yığılmıştır."""
        retail_probs: List[float] = []
        for item in getattr(match, "odds_list", []) or []:
            bm = str(getattr(item, "bookmaker", "")).lower()
            if bm in ("bet365", "williamhill", "onexbet", "unibet_eu"):
                if str(getattr(item, "market_type", "")).lower() == market_type and str(getattr(item, "selection", "")).lower() == selection:
                    odd = float(getattr(item, "odds", 0.0))
                    if odd > 1.0:
                        retail_probs.append(1.0 / odd)
        if not retail_probs:
            return 0.0
        # Perakende büroların marjlı ortalama olasılığından %5 marj düşerek karşılaştır
        retail_est = float(np.mean(retail_probs)) * 0.94
        return max(0.0, sharp_p - retail_est)

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        if not self.supports_match(match):
            return []

        candidates = self.get_iddaa_candidates(
            match,
            allowed_markets=("h2h", "double_chance", "spreads"),
            min_odds_override=self.MIN_UNDERDOG_ODDS,
            max_odds_override=self.MAX_UNDERDOG_ODDS,
        )
        if not candidates:
            return []

        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", "")).lower()
            sel = str(getattr(market_item, "selection", "")).lower()
            iddaa_odds = float(getattr(market_item, "odds", 0.0))

            model_p = self._model_underdog_prob(match, m_type, sel)
            if model_p is None or not (0.20 <= model_p <= 0.68):
                continue

            adj_prob = self.apply_estimation_haircut(model_p, match, extra_haircut=0.02)
            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)

            # Keskin piyasa underdog'u desteklemiyorsa sürpriz zorlanmaz
            if sharp_prob is not None and sharp_prob < adj_prob - 0.055:
                continue

            ref_p = sharp_prob if sharp_prob is not None else adj_prob
            bias_gap = self._retail_overbet_bias(match, m_type, sel, ref_p)

            # Muhafazakar güven ayarı: düşük olasılıklı sürprizlerde aşırı özgüveni törpüle
            conf_adj = -1.0 if adj_prob < 0.32 else (0.7 if bias_gap >= 0.02 else 0.0)

            reasoning = (
                f"Piyasa favori tarafına aşırı yüklenirken underdog '{m_type}:{sel}' seçeneği "
                f"TR İddaa'da {iddaa_odds:.2f} orandan değer bölgesine girdi. "
                f"Model + keskin konsensüs olasılığı %{adj_prob*100:.1f} (adil oran: {1.0/adj_prob:.2f})."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=adj_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                confidence_bonus=conf_adj,
                min_ev_override=self.MIN_UNDERDOG_EV,
                extra_metrics={
                    "retail_fade_bias_pct": round(bias_gap * 100.0, 2),
                    "underdog_fair_odds": round(1.0 / adj_prob, 2),
                },
            )
            if sig is not None:
                signals.append(sig)

        signals.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return signals
