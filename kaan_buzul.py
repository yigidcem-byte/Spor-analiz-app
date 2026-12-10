"""
BetQuant AI - analysts/kaan_buzul.py
====================================
Analist 6: Kaan (Buz Hokeyi & Basketbol Kantitatif Uzmanı)

Uzmanlık Alanı:
- Basketbol (NBA, EuroLeague, BSL):
  * Tempo (PACE) ve Hücum/Savunma Verimliliği (ORTG/DRTG) tabanlı skor projeksiyonu
  * Yüksek tempolu maçlarda varyans genişlemesini yakalayan heteroskedastik Gaussian dağılımı
  * Taraf (h2h), Handikap (spreads) ve Toplam Sayı (totals) barem taraması
- Buz Hokeyi (NHL, SHL, Liiga):
  * Boş kale (empty-netter) ve güç oyunu (power-play) kümelenmesini modelleyen
    aşırı yayılımlı Negatif Binom dağılımı (HockeyQuantModel)
  * 5.5 / 6.5 Alt-Üst, Moneyline (OT/SO dahil) ve Puckline (-1.5 / +1.5) taraması
"""

from __future__ import annotations

from typing import Any, List, Optional

import schemas
from analysts.base import BaseAnalyst
from math_engine import BasketballQuantModel, HockeyQuantModel


class KaanBuzulAnalyst(BaseAnalyst):
    ANALYST_ID = "kaan_buzul"
    ANALYST_NAME = "Kaan (Buz Hokeyi & Basketbol)"
    SPECIALTY = "Basketbol PACE/ORTG Gaussian & Buz Hokeyi Negatif Binom Motoru"
    SUPPORTED_SPORTS = ("basketball", "ice_hockey")

    def _analyze_basketball(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        league_name = str(getattr(match, "league", "NBA"))
        proj = BasketballQuantModel.project_game(match.stats, league_name=league_name)
        candidates = self.get_iddaa_candidates(match, allowed_markets=("h2h", "totals", "spreads"))
        if not candidates:
            return []

        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", "")).lower()
            sel = str(getattr(market_item, "selection", "")).lower()
            raw_prob: Optional[float] = None
            line_desc = sel

            if m_type == "h2h":
                if sel == "home":
                    raw_prob = proj["prob_home"]
                elif sel == "away":
                    raw_prob = proj["prob_away"]
            elif m_type == "totals" and "_" in sel:
                side, line_str = sel.split("_", 1)
                try:
                    line_val = float(line_str)
                    raw_prob = BasketballQuantModel.evaluate_line(
                        proj_mean=proj["proj_total"],
                        proj_std=proj["total_std"],
                        line=line_val,
                        side=side,
                    )
                    line_desc = f"{side.upper()} {line_val:g}"
                except ValueError:
                    raw_prob = None
            elif m_type == "spreads" and "_" in sel:
                side, line_str = sel.split("_", 1)
                try:
                    line_val = float(line_str)
                    raw_prob = BasketballQuantModel.evaluate_line(
                        proj_mean=proj["proj_margin"],
                        proj_std=proj["spread_std"],
                        line=line_val,
                        side=side,
                    )
                    line_desc = f"{side.upper()} {line_val:+g}"
                except ValueError:
                    raw_prob = None

            if raw_prob is None or not (0.08 <= raw_prob <= 0.92):
                continue

            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)
            reasoning = (
                f"Heteroskedastik Gaussian basketbol modeli ({proj['expected_pace']:.1f} PACE) "
                f"{match.home_team} {proj['proj_home_pts']:.1f} - {match.away_team} {proj['proj_away_pts']:.1f} "
                f"(Toplam: {proj['proj_total']:.1f}, Fark: {proj['proj_margin']:+.1f}) projeksiyonuyla "
                f"'{line_desc}' olasılığını %{raw_prob*100:.1f} buldu (İddaa: {market_item.odds:.2f})."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=raw_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                extra_metrics=proj,
            )
            if sig is not None:
                signals.append(sig)

        return signals

    def _analyze_hockey(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        proj = HockeyQuantModel.project_game(match.stats)
        candidates = self.get_iddaa_candidates(match, allowed_markets=("h2h", "totals", "spreads"))
        if not candidates:
            return []

        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", "")).lower()
            sel = str(getattr(market_item, "selection", "")).lower()
            raw_prob: Optional[float] = None

            if m_type == "h2h":
                if sel == "home":
                    raw_prob = proj["prob_home"]
                elif sel == "away":
                    raw_prob = proj["prob_away"]
                elif sel == "draw":
                    raw_prob = proj["prob_reg_draw"]
                elif sel == "reg_home":
                    raw_prob = proj["prob_reg_home"]
                elif sel == "reg_away":
                    raw_prob = proj["prob_reg_away"]
            elif m_type == "totals":
                key = f"prob_{sel}"
                raw_prob = proj.get(key)
            elif m_type == "spreads":
                key = f"prob_{sel}"
                raw_prob = proj.get(key)

            if raw_prob is None or not (0.08 <= raw_prob <= 0.92):
                continue

            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)
            reasoning = (
                f"Negatif Binom buz hokeyi modeli (Ev: {proj['mu_home']:.2f} xG, Dep: {proj['mu_away']:.2f} xG) "
                f"boş kale ve power-play varyansını dahil ederek '{m_type}:{sel}' olasılığını "
                f"%{raw_prob*100:.1f} hesapladı (TR İddaa: {market_item.odds:.2f})."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=raw_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                extra_metrics=proj,
            )
            if sig is not None:
                signals.append(sig)

        return signals

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        if not self.supports_match(match):
            return []
        sport = str(getattr(match, "sport", "")).lower()
        if sport == "basketball":
            sigs = self._analyze_basketball(match)
        elif sport == "ice_hockey":
            sigs = self._analyze_hockey(match)
        else:
            sigs = []
        sigs.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return sigs
