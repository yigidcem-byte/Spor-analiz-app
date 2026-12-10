"""
BetQuant AI - analysts/cem_tempo.py
===================================
Analist 3: Cem (Tempo, Korner, Kart, Duran Top & İlk Yarı Baskı Uzmanı)

Uzmanlık Alanı:
- Sadece klasik 1X2 / 2.5 Alt-Üst pazarlarına sıkışmadan yan ve türev pazarları tarar:
  * Korner Alt/Üst & Takım Kornerleri (hücum baskısı, xG hacmi, rüzgar/yağmur etkisi)
  * Kart Alt/Üst (hakem kart ortalaması + maç rekabet dengesi |lambda_h - lambda_a|)
  * İlk Yarı Gol & İY Baskı Pazarları (1h_totals, first_half_h2h)
  * Yüksek tempolu karşılıklı atak maçlarında KG Var / 3.5 Üst türevleri
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.stats import nbinom, norm, poisson

import schemas
from analysts.base import BaseAnalyst
from math_engine import FootballQuantModel


class CemTempoAnalyst(BaseAnalyst):
    ANALYST_ID = "cem_tempo"
    ANALYST_NAME = "Cem (Tempo, Korner & Kart)"
    SPECIALTY = "Korner Barem Modeli, Hakem/Kart Projeksiyonu & İY Baskı Temposu"
    SUPPORTED_SPORTS = ("football",)

    DERBY_KEYWORDS = (
        "galatasaray", "fenerbahce", "besiktas", "trabzonspor",
        "real madrid", "barcelona", "atletico", "inter", "milan", "juventus",
        "arsenal", "tottenham", "chelsea", "liverpool", "manchester",
        "bayern", "dortmund", "psg", "marseille", "ajax", "feyenoord",
        "benfica", "porto", "sporting",
    )

    def _estimate_match_micro_metrics(self, match: schemas.MatchData) -> Dict[str, float]:
        """
        MatchStats verilerinden beklenen korner, beklenen kart ve hücum tempo endeksi üretir.
        """
        stats = match.stats
        lam_h, lam_a = FootballQuantModel.compute_hybrid_lambdas(stats)
        total_xg = lam_h + lam_a
        xg_diff = abs(lam_h - lam_a)

        # Duran top / penaltı payı yüksekse kanat ve ceza sahası baskısı fazladır
        h_setpiece_ratio = max(0.0, float(getattr(stats, "home_xg", lam_h)) - float(getattr(stats, "home_npxg", lam_h)))
        a_setpiece_ratio = max(0.0, float(getattr(stats, "away_xg", lam_a)) - float(getattr(stats, "away_npxg", lam_a)))

        rain_mm = float(getattr(stats, "weather_rain_mm", 0.0) or 0.0)
        wind_kmh = float(getattr(stats, "weather_wind_kmh", 0.0) or 0.0)

        # Beklenen korner projeksiyonu: lig tabanı 9.4 + xG tempo katkısı + yağmurda kaygan zemin şut/blok artışı
        exp_corners_home = 3.9 + (lam_h * 1.12) + (h_setpiece_ratio * 1.8)
        exp_corners_away = 3.3 + (lam_a * 1.05) + (a_setpiece_ratio * 1.8)
        if 1.0 <= rain_mm <= 6.0:
            exp_corners_home += 0.35
            exp_corners_away += 0.35
        if wind_kmh > 30.0:
            exp_corners_home -= 0.30
            exp_corners_away -= 0.30

        exp_total_corners = float(np.clip(exp_corners_home + exp_corners_away, 6.5, 14.5))

        # Beklenen kart projeksiyonu: hakem ortalaması + yakın skor gerilimi + büyük maç/derbi katsayısı
        ref_cards = float(getattr(stats, "referee_cards_avg", 4.2) or 4.2)
        closeness_bonus = max(0.0, (0.95 - xg_diff) * 0.75)  # Başa baş maçlarda faul/kart artar
        h_low = str(getattr(match, "home_team", "")).lower()
        a_low = str(getattr(match, "away_team", "")).lower()
        big_match_bonus = 0.55 if (
            any(k in h_low for k in self.DERBY_KEYWORDS) and any(k in a_low for k in self.DERBY_KEYWORDS)
        ) else 0.0

        exp_total_cards = float(np.clip(ref_cards + closeness_bonus + big_match_bonus, 2.4, 7.8))
        tempo_index = round(total_xg / 2.65, 3)

        return {
            "lambda_home": lam_h,
            "lambda_away": lam_a,
            "total_xg": round(total_xg, 3),
            "exp_corners_home": round(exp_corners_home, 2),
            "exp_corners_away": round(exp_corners_away, 2),
            "exp_total_corners": round(exp_total_corners, 2),
            "exp_total_cards": round(exp_total_cards, 2),
            "tempo_index": tempo_index,
        }

    @staticmethod
    def _nb_over_prob(line: float, mean_val: float, dispersion_alpha: float) -> float:
        """Aşırı yayılımlı (Negatif Binom) sayım dağılımı üzerinden P(X > line) hesaplar."""
        thr = math.floor(line)
        r = 1.0 / max(1e-4, dispersion_alpha)
        p = r / (r + mean_val)
        return float(1.0 - nbinom.cdf(thr, r, p))

    def _evaluate_derivative_market(
        self,
        micro: Dict[str, float],
        market_type: str,
        selection: str,
    ) -> Optional[float]:
        m = market_type.lower().strip()
        s = selection.lower().strip()

        if m == "corners" and "_" in s:
            # Örn: over_8.5, under_9.5, home_over_4.5, away_over_3.5
            parts = s.split("_")
            if len(parts) == 2:
                side, line_str = parts
                try:
                    line = float(line_str)
                except ValueError:
                    return None
                p_over = self._nb_over_prob(line, micro["exp_total_corners"], dispersion_alpha=0.12)
                return p_over if side == "over" else (1.0 - p_over)
            if len(parts) == 3:
                team_side, side, line_str = parts
                try:
                    line = float(line_str)
                except ValueError:
                    return None
                mean_c = micro["exp_corners_home"] if team_side == "home" else micro["exp_corners_away"]
                p_over = self._nb_over_prob(line, mean_c, dispersion_alpha=0.15)
                return p_over if side == "over" else (1.0 - p_over)

        if m == "cards" and "_" in s:
            side, line_str = s.split("_", 1)
            try:
                line = float(line_str)
            except ValueError:
                return None
            p_over = self._nb_over_prob(line, micro["exp_total_cards"], dispersion_alpha=0.10)
            return p_over if side == "over" else (1.0 - p_over)

        if m in ("first_half_totals", "1h_totals") and "_" in s:
            side, line_str = s.split("_", 1)
            try:
                line = float(line_str)
            except ValueError:
                return None
            # Yüksek tempolu maçlarda ilk yarı gol yoğunluğu %46'ya kadar çıkar
            fh_share = 0.46 if micro["tempo_index"] >= 1.12 else 0.43
            lam_1h = micro["total_xg"] * fh_share
            p_over = float(1.0 - poisson.cdf(math.floor(line), lam_1h))
            return p_over if side == "over" else (1.0 - p_over)

        if m in ("first_half_h2h", "1h_h2h"):
            fh_share = 0.45 if micro["tempo_index"] >= 1.10 else 0.43
            lh_1h = micro["lambda_home"] * fh_share
            la_1h = micro["lambda_away"] * fh_share
            p_h, p_d, p_a = 0.0, 0.0, 0.0
            for h in range(7):
                ph = float(poisson.pmf(h, lh_1h))
                for a in range(7):
                    pa = float(poisson.pmf(a, la_1h))
                    if h > a:
                        p_h += ph * pa
                    elif h == a:
                        p_d += ph * pa
                    else:
                        p_a += ph * pa
            if s == "home":
                return p_h
            if s == "draw":
                return p_d
            if s == "away":
                return p_a

        # Ana pazarlarda yalnızca belirgin tempo uçlarında (çok yüksek veya çok kısır tempo) sinyal üretir
        if m == "totals" and "_" in s and (micro["tempo_index"] >= 1.15 or micro["tempo_index"] <= 0.82):
            side, line_str = s.split("_", 1)
            try:
                line = float(line_str)
            except ValueError:
                return None
            p_over = float(1.0 - poisson.cdf(math.floor(line), micro["total_xg"]))
            return p_over if side == "over" else (1.0 - p_over)

        if m == "btts" and micro["tempo_index"] >= 1.15:
            p_btts = (1.0 - math.exp(-micro["lambda_home"])) * (1.0 - math.exp(-micro["lambda_away"]))
            return p_btts if s in ("yes", "kg_var") else (1.0 - p_btts)

        return None

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        if not self.supports_match(match):
            return []

        candidates = self.get_iddaa_candidates(match)
        if not candidates:
            return []

        micro = self._estimate_match_micro_metrics(match)
        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", ""))
            sel = str(getattr(market_item, "selection", ""))

            raw_prob = self._evaluate_derivative_market(micro, m_type, sel)
            if raw_prob is None or not (0.05 <= raw_prob <= 0.92):
                continue

            adj_prob = self.apply_estimation_haircut(raw_prob, match, extra_haircut=0.02)
            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)

            tempo_bonus = 0.8 if (micro["tempo_index"] >= 1.18 or micro["tempo_index"] <= 0.80) else 0.0
            reasoning = (
                f"Tempo endeksi {micro['tempo_index']:.2f} (beklenen korner: {micro['exp_total_corners']:.1f}, "
                f"beklenen kart: {micro['exp_total_cards']:.1f}, toplam xG: {micro['total_xg']:.2f}) "
                f"verileriyle '{m_type}:{sel}' pazarında gerçek olasılık %{adj_prob*100:.1f} bulundu; "
                f"TR İddaa {market_item.odds:.2f} oranında değer boşluğu yakalandı."
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=adj_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                confidence_bonus=tempo_bonus,
                extra_metrics=micro,
            )
            if sig is not None:
                signals.append(sig)

        signals.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return signals
