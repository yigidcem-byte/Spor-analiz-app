"""
BetQuant AI - analysts/selim_taktik.py
======================================
Analist 4: Selim (Kadro Asimetrisi, Sakat/Cezalı Etkisi & Taktik Eşleşme Uzmanı)

Uzmanlık Alanı:
- API-Sports'tan gelen missing_key_players_home ve missing_key_players_away listelerini
  pozisyon ve sakatlık/ceza türüne göre ayrıştırır (kaleci/stoper krizi vs. forvet/oyun kurucu eksiği)
- Hücum kaybı (xG üretimi düşüşü) ile savunma zafiyetini (rakip xG artışı) ayrı ayrı modeller
- Ağır hava koşullarının (yağmur > 3 mm, rüzgar > 28 km/s) favori oyun planını bozma etkisini
  hesaplayarak piyasanın tam fiyatlayamadığı asimetrik eşleşmeleri yakalar
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import schemas
from analysts.base import BaseAnalyst
from math_engine import BasketballQuantModel, FootballQuantModel


class SelimTaktikAnalyst(BaseAnalyst):
    ANALYST_ID = "selim_taktik"
    ANALYST_NAME = "Selim (Kadro Asimetrisi & Taktik)"
    SPECIALTY = "Sakat/Cezalı Rol Etkisi, Savunma/Hücum Kırılması & Hava Koşulu Asimetrisi"
    SUPPORTED_SPORTS = ("football", "basketball")

    DEFENSIVE_KEYWORDS = ("gk", "goalkeeper", "keeper", "kaleci", "cb", "defender", "defans", "stoper", "back")
    OFFENSIVE_KEYWORDS = ("st", "fw", "striker", "forward", "forvet", "winger", "kanat", "cam", "playmaker", "10")
    SUSPENSION_KEYWORDS = ("red card", "suspended", "ceza", "kart")

    @classmethod
    def _decompose_injury_impact(cls, missing_list: List[str]) -> Tuple[float, float, int]:
        """
        Eksik oyuncu listesinden:
        - attack_drop: takımın kendi hücum gücü kaybı (0.0 - 0.32)
        - defense_leak: rakibin gol/sayı bulma artışı (0.0 - 0.30)
        - confirmed_key_count: kritik eksik sayısı
        """
        attack_drop = 0.0
        defense_leak = 0.0
        count = 0

        for entry in missing_list or []:
            text = str(entry).lower().strip()
            if not text:
                continue
            # Şüpheli (doubtful/questionable) oyuncular yarı ağırlıkla alınır
            weight = 0.55 if ("doubtful" in text or "questionable" in text or "şüpheli" in text) else 1.0
            if any(k in text for k in cls.SUSPENSION_KEYWORDS):
                weight *= 1.15  # Kesin cezalı oyuncu

            if any(k in text for k in cls.DEFENSIVE_KEYWORDS):
                defense_leak += 0.065 * weight
                attack_drop += 0.015 * weight
            elif any(k in text for k in cls.OFFENSIVE_KEYWORDS):
                attack_drop += 0.070 * weight
                defense_leak += 0.010 * weight
            else:
                attack_drop += 0.042 * weight
                defense_leak += 0.032 * weight
            count += 1

        return min(0.32, attack_drop), min(0.30, defense_leak), count

    def _analyze_football(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        stats = match.stats
        h_missing = list(getattr(stats, "missing_key_players_home", []) or [])
        a_missing = list(getattr(stats, "missing_key_players_away", []) or [])
        rain_mm = float(getattr(stats, "weather_rain_mm", 0.0) or 0.0)
        wind_kmh = float(getattr(stats, "weather_wind_kmh", 0.0) or 0.0)

        h_atk_drop, h_def_leak, h_cnt = self._decompose_injury_impact(h_missing)
        a_atk_drop, a_def_leak, a_cnt = self._decompose_injury_impact(a_missing)

        net_asymmetry = (a_atk_drop + a_def_leak) - (h_atk_drop + h_def_leak)
        has_weather_shock = (rain_mm >= 3.5) or (wind_kmh >= 28.0)

        # Selim yalnızca anlamlı kadro asimetrisi veya ciddi hava koşulu bozulması varsa devreye girer
        if abs(net_asymmetry) < 0.075 and not has_weather_shock:
            return []

        base_lh, base_la = FootballQuantModel.compute_hybrid_lambdas(stats)

        # Rol bazlı ince ayar (base_lh zaten genel eksik cezası içerdiği için farkı yansıtıyoruz)
        adj_lh = base_lh * (1.0 + a_def_leak * 0.75 - h_atk_drop * 0.45)
        adj_la = base_la * (1.0 + h_def_leak * 0.75 - a_atk_drop * 0.45)

        if has_weather_shock:
            # Ağır yağmur/rüzgar güçlü tarafın pas üstünlüğünü törpüler, beraberlik/under eğilimini artırır
            weather_damp = 0.91 if rain_mm >= 5.0 else 0.95
            adj_lh *= weather_damp
            adj_la *= weather_damp

        adj_lh = float(np.clip(adj_lh, 0.22, 4.40))
        adj_la = float(np.clip(adj_la, 0.20, 4.40))
        mat = FootballQuantModel.dixon_coles_matrix(adj_lh, adj_la, rho=-0.11)

        idx_i, idx_j = np.indices(mat.shape)
        tot = idx_i + idx_j

        p_home = float(np.sum(np.tril(mat, -1)))
        p_draw = float(np.sum(np.diag(mat)))
        p_away = float(np.sum(np.triu(mat, 1)))

        candidates = self.get_iddaa_candidates(match)
        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", "")).lower()
            sel = str(getattr(market_item, "selection", "")).lower()
            raw_prob: Optional[float] = None

            if m_type == "h2h":
                if sel == "home":
                    raw_prob = p_home
                elif sel == "draw":
                    raw_prob = p_draw
                elif sel == "away":
                    raw_prob = p_away
                elif sel in ("1x", "home_draw"):
                    raw_prob = p_home + p_draw
                elif sel in ("x2", "draw_away"):
                    raw_prob = p_draw + p_away
            elif m_type == "double_chance":
                if sel in ("1x", "home_or_draw"):
                    raw_prob = p_home + p_draw
                elif sel in ("x2", "draw_or_away"):
                    raw_prob = p_draw + p_away
            elif m_type == "btts":
                p_btts = float(np.sum(mat[(idx_i >= 1) & (idx_j >= 1)]))
                raw_prob = p_btts if sel in ("yes", "kg_var") else (1.0 - p_btts)
            elif m_type == "totals" and "_" in sel:
                side, line_str = sel.split("_", 1)
                try:
                    line = float(line_str)
                    p_u = float(np.sum(mat[tot <= math.floor(line)]))
                    raw_prob = (1.0 - p_u) if side == "over" else p_u
                except ValueError:
                    raw_prob = None

            if raw_prob is None or not (0.05 <= raw_prob <= 0.92):
                continue

            adj_prob = self.apply_estimation_haircut(raw_prob, match)
            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)

            asym_bonus = 1.0 if abs(net_asymmetry) >= 0.14 else 0.0
            favored_name = match.home_team if net_asymmetry >= 0 else match.away_team
            weather_note = (
                f" Olumsuz hava koşulu (yağmur: {rain_mm:.1f} mm, rüzgar: {wind_kmh:.0f} km/s) hesaba katıldı."
                if has_weather_shock
                else ""
            )
            reasoning = (
                f"Kadro & taktik asimetrisi {favored_name} lehine (Ev kritik eksik: {h_cnt}, Dep kritik eksik: {a_cnt}, "
                f"net asimetri: {net_asymmetry:+.2f}). Düzeltilmiş xG ({adj_lh:.2f} - {adj_la:.2f}) sonrası "
                f"'{m_type}:{sel}' olasılığı %{adj_prob*100:.1f} (İddaa: {market_item.odds:.2f}).{weather_note}"
            )

            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=adj_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                confidence_bonus=asym_bonus,
                extra_metrics={
                    "home_missing_count": h_cnt,
                    "away_missing_count": a_cnt,
                    "net_tactical_asymmetry": round(net_asymmetry, 3),
                    "adjusted_lambda_home": round(adj_lh, 3),
                    "adjusted_lambda_away": round(adj_la, 3),
                    "weather_rain_mm": rain_mm,
                    "weather_wind_kmh": wind_kmh,
                },
            )
            if sig is not None:
                signals.append(sig)

        return signals

    def _analyze_basketball(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        stats = match.stats
        h_missing = list(getattr(stats, "missing_key_players_home", []) or [])
        a_missing = list(getattr(stats, "missing_key_players_away", []) or [])
        if not h_missing and not a_missing:
            return []

        proj = BasketballQuantModel.project_game(stats, league_name=str(getattr(match, "league", "NBA")))
        # Basketbolda her kilit rotasyon/yıldız eksiği ortalama ~2.4 sayı net rating kaybı yaratır
        h_pen = min(9.5, len(h_missing) * 2.4)
        a_pen = min(9.5, len(a_missing) * 2.4)
        adj_margin = proj["proj_margin"] - h_pen + a_pen
        adj_total = proj["proj_total"] - (h_pen + a_pen) * 0.55

        candidates = self.get_iddaa_candidates(match)
        signals: List[schemas.AnalystSignal] = []

        for market_item in candidates:
            m_type = str(getattr(market_item, "market_type", "")).lower()
            sel = str(getattr(market_item, "selection", "")).lower()
            raw_prob: Optional[float] = None

            if m_type == "h2h":
                if sel == "home":
                    raw_prob = BasketballQuantModel.evaluate_line(adj_margin, proj["spread_std"], 0.0, "home")
                elif sel == "away":
                    raw_prob = BasketballQuantModel.evaluate_line(adj_margin, proj["spread_std"], 0.0, "away")
            elif m_type == "spreads" and "_" in sel:
                side, line_str = sel.split("_", 1)
                try:
                    raw_prob = BasketballQuantModel.evaluate_line(
                        adj_margin, proj["spread_std"], float(line_str), side
                    )
                except ValueError:
                    raw_prob = None
            elif m_type == "totals" and "_" in sel:
                side, line_str = sel.split("_", 1)
                try:
                    raw_prob = BasketballQuantModel.evaluate_line(
                        adj_total, proj["total_std"], float(line_str), side
                    )
                except ValueError:
                    raw_prob = None

            if raw_prob is None or not (0.06 <= raw_prob <= 0.92):
                continue

            sharp_prob, _ = self.get_sharp_benchmark(match, m_type, sel)
            reasoning = (
                f"Basketbol rotasyon eksikliği (Ev: {len(h_missing)}, Dep: {len(a_missing)}) sonrası "
                f"düzeltilmiş fark {adj_margin:+.1f} ve toplam {adj_total:.1f} sayı üzerinden "
                f"'{m_type}:{sel}' olasılığı %{raw_prob*100:.1f} hesaplandı."
            )
            sig = self.build_signal(
                match=match,
                market_item=market_item,
                raw_model_prob=raw_prob,
                sharp_prob=sharp_prob,
                reasoning=reasoning,
                extra_metrics={
                    "adjusted_margin": round(adj_margin, 2),
                    "adjusted_total": round(adj_total, 2),
                    "home_missing_count": len(h_missing),
                    "away_missing_count": len(a_missing),
                },
            )
            if sig is not None:
                signals.append(sig)

        return signals

    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        if not self.supports_match(match):
            return []
        sport = str(getattr(match, "sport", "")).lower()
        if sport == "football":
            sigs = self._analyze_football(match)
        elif sport == "basketball":
            sigs = self._analyze_basketball(match)
        else:
            sigs = []
        sigs.sort(key=lambda s: (getattr(s, "confidence_score", 0), getattr(s, "ev", 0.0)), reverse=True)
        return sigs
