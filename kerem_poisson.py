"""
BetQuant AI - analysts/kerem_poisson.py
=======================================
Analist 1: Kerem (Dixon-Coles Bivariate Poisson, Skellam & Monte Carlo Uzmanı)

Uzmanlık Alanı:
- Zaman çürümeli ve npxG ağırlıklı (0.75 * npxG + 0.25 * Goals) hibrit beklenen gol
- Dixon-Coles (1997) düşük skor bağımlılık düzeltmeli (rho) 11x11 ortak skor matrisi
- Analitik Skellam dağılımı ile kesin Asya / Avrupa handikap çözümleri
- 25.000 tekrarlı vektörize Monte Carlo simülasyonu (MS + Alt/Üst, KG Var/Yok, Çifte Şans,
  Takım Golleri ve İlk Yarı Poisson alt modeli)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.stats import poisson

import schemas
from analysts.base import BaseAnalyst
from math_engine import FootballQuantModel, FootballMatchProjection


class KeremPoissonAnalyst(BaseAnalyst):
    ANALYST_ID = "kerem_poisson"
    ANALYST_NAME = "Kerem (Dixon-Coles & Monte Carlo)"
    SPECIALTY = "Dixon-Coles Bivariate Poisson, Skellam & 25K Monte Carlo"
    SUPPORTED_SPORTS = ("football",)

    def __init__(self, base_rho: float = -0.11, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.base_rho = float(base_rho)

    def _dynamic_rho(self, stats: schemas.MatchStats) -> float:
        """
        Düşük gollü ve dengeli maçlarda 0-0 / 1-1 bağımlılığı daha güçlüdür;
        yüksek tempolu maçlarda rho sıfıra yaklaşır.
        """
        tot_xg = float(getattr(stats, "home_xg", 1.35) or 1.35) + float(
            getattr(stats, "away_xg", 1.15) or 1.15
        )
        if tot_xg <= 2.25:
            return max(-0.16, self.base_rho - 0.03)
        if tot_xg >= 3.25:
            return min(-0.04, self.base_rho + 0.04)
        return self.base_rho

    @staticmethod
    def _matrix_selection_prob(
        proj: FootballMatchProjection,
        market_type: str,
        selection: str,
    ) -> Optional[float]:
        """11x11 Dixon-Coles skor matrisi ve Skellam dağılımından pazar olasılığını çözer."""
        mat = proj.score_matrix
        idx_i, idx_j = np.indices(mat.shape)
        tot = idx_i + idx_j
        diff = idx_i - idx_j

        m = market_type.lower().strip()
        s = selection.lower().strip()

        if m == "h2h":
            if s == "home":
                return proj.prob_home
            if s == "draw":
                return proj.prob_draw
            if s == "away":
                return proj.prob_away
            if s in ("1x", "home_draw"):
                return proj.prob_home + proj.prob_draw
            if s in ("x2", "draw_away"):
                return proj.prob_draw + proj.prob_away
            if s in ("12", "home_away"):
                return proj.prob_home + proj.prob_away

        if m == "double_chance":
            if s in ("1x", "home_or_draw"):
                return proj.prob_home + proj.prob_draw
            if s in ("x2", "draw_or_away"):
                return proj.prob_draw + proj.prob_away
            if s in ("12", "home_or_away"):
                return proj.prob_home + proj.prob_away

        if m == "btts":
            if s in ("yes", "kg_var"):
                return proj.prob_btts_yes
            if s in ("no", "kg_yok"):
                return proj.prob_btts_no

        if m == "totals" and "_" in s:
            side, line_str = s.split("_", 1)
            try:
                line = float(line_str)
            except ValueError:
                return None

            # Tam sayı çizgilerde (örn. 2.0, 3.0) push iadesi düşülerek kazanma olasılığı hesaplanır
            if math.isclose(line, round(line), abs_tol=1e-5):
                k = int(round(line))
                p_over = float(np.sum(mat[tot > k]))
                p_under = float(np.sum(mat[tot < k]))
                p_push = float(np.sum(mat[tot == k]))
                denom = max(1e-6, 1.0 - p_push)
                return (p_over / denom) if side == "over" else (p_under / denom)

            threshold = math.floor(line)
            p_under = float(np.sum(mat[tot <= threshold]))
            return (1.0 - p_under) if side == "over" else p_under

        if m == "team_totals" and "_" in s:
            # Örn: home_over_1.5, away_over_0.5
            parts = s.split("_")
            if len(parts) == 3:
                team_side, dir_side, line_str = parts
                try:
                    line = float(line_str)
                except ValueError:
                    return None
                goals_grid = idx_i if team_side == "home" else idx_j
                thr = math.floor(line)
                p_u = float(np.sum(mat[goals_grid <= thr]))
                return (1.0 - p_u) if dir_side == "over" else p_u

        if m == "spreads" and "_" in s:
            side, line_str = s.split("_", 1)
            try:
                line = float(line_str)
            except ValueError:
                return None

            if side == "home":
                sk = FootballQuantModel.skellam_handicap_probs(
                    proj.lambda_home, proj.lambda_away, handicap_line=line
                )
                denom = max(1e-6, 1.0 - sk["handicap_push"])
                return sk["handicap_cover"] / denom
            if side == "away":
                # Deplasman +line  <=>  Ev sahibi -line'ı kapatamaz
                sk = FootballQuantModel.skellam_handicap_probs(
                    proj.lambda_home, proj.lambda_away, handicap_line=-line
                )
                denom = max(1e-6, 1.0 - sk["handicap_push"])
                return sk["handicap_lose"] / denom

        if m in ("first_half_totals", "1h_totals") and "_" in s:
            side, line_str = s.split("_", 1)
            try:
                line = float(line_str)
            except ValueError:
                return None
            # İlk yarı gol payı tipik olarak maç toplam xG'sinin %43.5'idir
            lam_1h = (proj.lambda_home + proj.lambda_away) * 0.435
            thr = math.floor(line)
            p_u = float(poisson.cdf(thr, lam_1h))
            return (1.0 - p_u) if side == "over" else p_u

        if m == "combo":
            if s in ("home_and_over_2.5", "ms1_ust2.5"):
                return proj.prob_home_and_over_2_5
            if s in ("away_and_over_2.5", "ms2_ust2.5"):
                return proj.prob_away_and_over_2_5
            if s == "home_and_btts":
                return float(np.sum(mat[(diff > 0) & (idx_i >= 1) & (idx_j >= 1)]))
            if s == "away_and_btts":
                return float(np.sum(mat[(diff < 0) & (idx_i >= 1) & (idx_j >= 1)]))

        return None

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        if not self.supports_match(match):
            return []

        candidates = self.get_iddaa_candidates(match)
        if not candidates:
            return []

        rho = self._dynamic_rho(match.stats)
        proj = FootballQuantModel.project_match(match.stats, rho=rho)
        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", ""))
            sel = str(getattr(market_item, "selection", ""))
            raw_prob = self._matrix_selection_prob(proj, m_type, sel)
            if raw_prob is None or not (0.04 <= raw_prob <= 0.94):
                continue

            adj_prob = self.apply_estimation_haircut(raw_prob, match)
            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)

            # Model ve keskin piyasa aynı yönü destekliyorsa ekstra güven bonusu
            align_bonus = 0.0
            if sharp_prob is not None and abs(adj_prob - sharp_prob) <= 0.045:
                align_bonus = 1.0

            est_tag = " [Tahmini xG]" if getattr(match.stats, "is_xg_estimated", False) else ""
            reasoning = (
                f"Dixon-Coles (rho={rho:.2f}) + 25K Monte Carlo simülasyonu "
                f"{match.home_team} ({proj.lambda_home:.2f} xG) - {match.away_team} ({proj.lambda_away:.2f} xG) "
                f"eşleşmesinde '{m_type}:{sel}' olasılığını %{adj_prob*100:.1f} hesapladı{est_tag}. "
                f"TR İddaa {market_item.odds:.2f} oranında pozitif matematiksel değer tespit edildi."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=adj_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                confidence_bonus=align_bonus,
                extra_metrics={
                    "lambda_home": proj.lambda_home,
                    "lambda_away": proj.lambda_away,
                    "total_expected_goals": round(proj.lambda_home + proj.lambda_away, 3),
                    "dixon_coles_rho": rho,
                    "is_xg_estimated": bool(getattr(match.stats, "is_xg_estimated", False)),
                },
            )
            if sig is not None:
                signals.append(sig)

        signals.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return signals
