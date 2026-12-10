"""
BetQuant AI - math_engine.py (Adım 2/4)
=======================================
Kurumsal Seviye Kantitatif Olasılık, Devigging, Dağılım ve Risk Motoru.

Tek Yönlü Pipeline:
    config -> schemas -> database -> api_client -> math_engine -> analysts/*.py -> engine -> llm_reporter -> app

İçerdiği Modeller:
1. DevigEngine:
   - 3 yönlü pazarlar (1-X-2) için Hyun Song Shin (1991/1993) Insider-Trading Devigging
   - 2 yönlü pazarlar (Alt/Üst, Handikap, KG) için Power Devigging (sum(p_i^k) = 1)
   - Logit (Odds-Ratio) Devigging ve Log-Opinion Pool keskin büro konsensüsü
2. FootballQuantModel:
   - Zaman çürümeli (exp(-0.0025 * t)) ve npxG ağırlıklı (0.75 * npxG + 0.25 * Goals) hibrit lambda
   - Dixon-Coles (1997) düşük skor bağımlılık düzeltmeli (rho) 11x11 ortak gol matrisi
   - Analitik Skellam dağılımı (scipy.stats.skellam) ile kesin maç sonucu ve handikap çözümleri
   - 25.000 tekrarlı vektörize NumPy Monte Carlo simülasyonu (birleşik bahisler & güven aralıkları)
3. BasketballQuantModel & HockeyQuantModel:
   - Basketbol: PACE + ORTG/DRTG verimlilik modeli ve heteroskedastik standart sapma
   - Buz Hokeyi: Aşırı yayılımlı (overdispersed) Negatif Binom dağılımı (scipy.stats.nbinom)
4. ProbabilityCalibrator & RiskMathEngine:
   - Dinamik zaman duyarlı Probability Shrinkage (model + Pinnacle keskin olasılık harmanı)
   - Analist belirsizliği (sigma_analysts^2) cezalı Kesirli Kelly (1-20 disiplinli birim ölçeği)
   - Çoklu bahis (MBS > 1) bileşik marj erimesi ve korelasyon cezası hesabı
"""

from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import brentq
from scipy.stats import nbinom, norm, poisson, skellam

import config
import schemas

logger = logging.getLogger("betquant.math_engine")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


def _cfg(name: str, default: Any) -> Any:
    if hasattr(config, name):
        val = getattr(config, name)
        if val is not None and val != "":
            return val
    env_val = os.getenv(name)
    if env_val is not None and env_val != "":
        if isinstance(default, int):
            return int(env_val)
        if isinstance(default, float):
            return float(env_val)
        return env_val
    return default


MIN_IDDAA_ODDS: float = float(_cfg("MIN_IDDAA_ODDS", 1.40))
MIN_EV_THRESHOLD: float = float(_cfg("MIN_EV_THRESHOLD", 0.03))
KELLY_FRACTION: float = float(_cfg("KELLY_FRACTION", 0.25))
MAX_UNIT_CAP: int = int(_cfg("MAX_UNIT_CAP", 20))
MONTE_CARLO_ITERATIONS: int = int(_cfg("MONTE_CARLO_ITERATIONS", 25000))

SHARP_WEIGHTS: Dict[str, float] = {
    "pinnacle": 0.65,
    "betfair_ex_eu": 0.25,
    "matchbook": 0.06,
    "lowvig": 0.04,
}


# ---------------------------------------------------------------------------
# 1. Devigging ve Keskin Piyasa Konsensüs Motoru
# ---------------------------------------------------------------------------

class DevigEngine:
    """
    Bahis bürolarının oranlarına gömdüğü komisyon marjını (overround) ve
    favori-underdog yanlılığını (favorite-longshot bias) temizleyen sayısal çözücüler.
    """

    @staticmethod
    def multiplicative_devig(odds: Sequence[float]) -> np.ndarray:
        arr = np.asarray(odds, dtype=float)
        if np.any(arr <= 1.0):
            raise ValueError(f"Tüm oranlar 1.00'dan büyük olmalıdır: {odds}")
        implied = 1.0 / arr
        return implied / np.sum(implied)

    @staticmethod
    def power_devig(odds: Sequence[float]) -> np.ndarray:
        """
        2 yönlü pazarlar (Alt/Üst, Handikap, KG Var/Yok) için Power Devig:
            sum((1 / O_i)^k) = 1
        """
        arr = np.asarray(odds, dtype=float)
        if np.any(arr <= 1.0):
            raise ValueError(f"Tüm oranlar 1.00'dan büyük olmalıdır: {odds}")
        implied = 1.0 / arr
        overround = float(np.sum(implied))
        if overround <= 1.0 + 1e-9:
            return implied / overround

        def objective(k: float) -> float:
            return float(np.sum(implied ** k) - 1.0)

        try:
            k_opt = brentq(objective, 0.05, 10.0, xtol=1e-10)
            probs = implied ** k_opt
            return probs / np.sum(probs)
        except ValueError:
            return DevigEngine.multiplicative_devig(arr)

    @staticmethod
    def logit_devig(odds: Sequence[float]) -> np.ndarray:
        """
        Odds-Ratio (Logit) Devigging:
            sum( 1 / (1 + c * (O_i - 1)) ) = 1
        """
        arr = np.asarray(odds, dtype=float)
        if np.any(arr <= 1.0):
            raise ValueError(f"Tüm oranlar 1.00'dan büyük olmalıdır: {odds}")
        implied = 1.0 / arr
        if float(np.sum(implied)) <= 1.0 + 1e-9:
            return implied / np.sum(implied)

        def objective(c: float) -> float:
            return float(np.sum(1.0 / (1.0 + c * (arr - 1.0))) - 1.0)

        try:
            c_opt = brentq(objective, 1e-6, 100.0, xtol=1e-10)
            probs = 1.0 / (1.0 + c_opt * (arr - 1.0))
            return probs / np.sum(probs)
        except ValueError:
            return DevigEngine.power_devig(arr)

    @staticmethod
    def shin_devig(odds: Sequence[float]) -> np.ndarray:
        """
        3 yönlü pazarlar (1-X-2) için Hyun Song Shin (1991, 1993) modeli.
        İçeriden bilgi sahibi bahisçi oranını (z) sayısal olarak çözerek
        uzun oranlı sürprizlere yüklenen asimetrik marjı temizler.
        """
        arr = np.asarray(odds, dtype=float)
        if np.any(arr <= 1.0):
            raise ValueError(f"Tüm oranlar 1.00'dan büyük olmalıdır: {odds}")
        q = 1.0 / arr
        sum_q = float(np.sum(q))
        if sum_q <= 1.0 + 1e-9:
            return q / sum_q

        # Standart Shin dönüşümü: p_i(z) = (sqrt(z^2 + 4*(1-z)*(q_i^2 / sum_q)) - z) / (2*(1-z))
        def shin_probs(z: float) -> np.ndarray:
            numer = np.sqrt(z * z + 4.0 * (1.0 - z) * (q * q / sum_q)) - z
            denom = 2.0 * (1.0 - z)
            return numer / denom

        def objective(z: float) -> float:
            return float(np.sum(shin_probs(z)) - 1.0)

        try:
            z_opt = brentq(objective, 1e-9, 0.999999, xtol=1e-10)
            probs = shin_probs(z_opt)
            return probs / np.sum(probs)
        except ValueError:
            return DevigEngine.power_devig(arr)

    @classmethod
    def devig_market(cls, odds: Sequence[float], market_type: str = "h2h") -> np.ndarray:
        """Pazar türüne göre otomatik en uygun Devig algoritmasını seçer."""
        if len(odds) >= 3 or market_type == "h2h":
            if len(odds) >= 3:
                return cls.shin_devig(odds)
        return cls.power_devig(odds)

    @classmethod
    def extract_sharp_consensus(
        cls,
        odds_list: Sequence[schemas.MarketOdds],
        market_type: str,
        selection: str,
    ) -> Tuple[Optional[float], Optional[float], Optional[float]]:
        """
        Verilen maç ve pazar için keskin bürolardan (Pinnacle, Betfair Exchange vb.)
        marjsız adil olasılığı ve TR İddaa oranını döndürür.

        Returns:
            (sharp_fair_prob, sharp_fair_odds, iddaa_odds)
        """
        iddaa_odds: Optional[float] = None
        by_bookmaker: Dict[str, Dict[str, float]] = {}

        line_suffix = selection.split("_", 1)[1] if "_" in selection else ""

        for item in odds_list:
            m_type = getattr(item, "market_type", "")
            if m_type != market_type:
                continue
            bm = getattr(item, "bookmaker", "").lower()
            sel = getattr(item, "selection", "")
            odd_val = float(getattr(item, "odds", 0.0))
            if odd_val <= 1.0:
                continue

            if bm == "iddaa_tr" and sel == selection:
                iddaa_odds = odd_val
                continue

            # Aynı pazar çizgisine ait tüm sonuçları (örn. over_2.5 & under_2.5) birlikte topla
            if market_type == "totals" and line_suffix:
                if not sel.endswith(f"_{line_suffix}"):
                    continue
            elif market_type == "spreads" and line_suffix:
                try:
                    target_abs = abs(float(line_suffix))
                    item_abs = abs(float(sel.split("_", 1)[1]))
                    if not math.isclose(target_abs, item_abs, abs_tol=1e-4):
                        continue
                except (ValueError, IndexError):
                    continue

            by_bookmaker.setdefault(bm, {})[sel] = odd_val

        weighted_probs: List[float] = []
        weights: List[float] = []

        for bm, sel_odds in by_bookmaker.items():
            if selection not in sel_odds or len(sel_odds) < 2:
                continue
            ordered_sels = sorted(sel_odds.keys())
            ordered_vals = [sel_odds[s] for s in ordered_sels]
            devigged = cls.devig_market(ordered_vals, market_type=market_type)
            target_idx = ordered_sels.index(selection)
            p_clean = float(np.clip(devigged[target_idx], 1e-4, 1.0 - 1e-4))

            w = SHARP_WEIGHTS.get(bm, 0.03)
            weighted_probs.append(p_clean)
            weights.append(w)

        if not weighted_probs:
            return None, None, iddaa_odds

        p_consensus = ProbabilityCalibrator.log_opinion_pool(weighted_probs, weights)
        fair_odds = round(1.0 / p_consensus, 4)
        return round(p_consensus, 6), fair_odds, iddaa_odds


# ---------------------------------------------------------------------------
# 2. Futbol Kantitatif Modeli (Time-Decay Dixon-Coles + Skellam + Monte Carlo)
# ---------------------------------------------------------------------------

@dataclass
class FootballMatchProjection:
    lambda_home: float
    lambda_away: float
    rho: float
    prob_home: float
    prob_draw: float
    prob_away: float
    prob_over_1_5: float
    prob_under_1_5: float
    prob_over_2_5: float
    prob_under_2_5: float
    prob_over_3_5: float
    prob_under_3_5: float
    prob_btts_yes: float
    prob_btts_no: float
    prob_home_and_over_2_5: float
    prob_away_and_over_2_5: float
    score_matrix: np.ndarray


class FootballQuantModel:
    """
    Zaman çürümeli hibrit xG + Dixon-Coles bivariate Poisson + analitik Skellam
    ve 25.000 tekrarlı vektörize Monte Carlo futbol motoru.
    """

    MAX_GOALS: int = 10
    DEFAULT_XI: float = 0.0025  # Günlük zaman çürümesi katsayısı

    @classmethod
    def compute_hybrid_lambdas(
        cls,
        stats: schemas.MatchStats,
        days_since_last_update: float = 0.0,
        xi: float = DEFAULT_XI,
    ) -> Tuple[float, float]:
        """
        lambda_hibrit = (0.75 * npxG + 0.25 * Gerçekleşen Gol) * zaman_ağırlığı
        Hava durumu (yağmur/rüzgar) ve eksik kilit oyuncu cezalarını uygular.
        """
        decay = math.exp(-xi * max(0.0, days_since_last_update))

        h_npxg = float(getattr(stats, "home_npxg", 0.0) or getattr(stats, "home_xg", 1.35))
        a_npxg = float(getattr(stats, "away_npxg", 0.0) or getattr(stats, "away_xg", 1.15))
        h_goals = float(getattr(stats, "home_goals_avg", 0.0) or h_npxg)
        a_goals = float(getattr(stats, "away_goals_avg", 0.0) or a_npxg)

        lam_h = (0.75 * h_npxg + 0.25 * h_goals) * (0.85 + 0.15 * decay)
        lam_a = (0.75 * a_npxg + 0.25 * a_goals) * (0.85 + 0.15 * decay)

        # Kadro eksikliği cezası: her kilit eksik hücum/orta saha oyuncusu için ~%4.5 etki
        missing_h = len(getattr(stats, "missing_key_players_home", []) or [])
        missing_a = len(getattr(stats, "missing_key_players_away", []) or [])
        lam_h *= max(0.75, 1.0 - 0.045 * min(5, missing_h))
        lam_a *= max(0.75, 1.0 - 0.045 * min(5, missing_a))

        # Hava durumu düzeltmesi (Open-Meteo): şiddetli yağmur ve rüzgar xG'yi baskılar
        rain_mm = float(getattr(stats, "weather_rain_mm", 0.0) or 0.0)
        wind_kmh = float(getattr(stats, "weather_wind_kmh", 0.0) or 0.0)
        weather_factor = 1.0
        if rain_mm > 2.0:
            weather_factor -= min(0.12, (rain_mm - 2.0) * 0.02)
        if wind_kmh > 25.0:
            weather_factor -= min(0.10, (wind_kmh - 25.0) * 0.004)

        lam_h = float(np.clip(lam_h * weather_factor, 0.20, 4.50))
        lam_a = float(np.clip(lam_a * weather_factor, 0.20, 4.50))
        return round(lam_h, 4), round(lam_a, 4)

    @staticmethod
    def _dixon_coles_tau(i: int, j: int, lam: float, mu: float, rho: float) -> float:
        """Mark Dixon & Stuart Coles (1997) düşük skor bağımlılık düzeltmesi."""
        if i == 0 and j == 0:
            return 1.0 - (lam * mu * rho)
        if i == 0 and j == 1:
            return 1.0 + (lam * rho)
        if i == 1 and j == 0:
            return 1.0 + (mu * rho)
        if i == 1 and j == 1:
            return 1.0 - rho
        return 1.0

    @classmethod
    def dixon_coles_matrix(
        cls,
        lambda_home: float,
        lambda_away: float,
        rho: float = -0.11,
    ) -> np.ndarray:
        """
        0..10 gol aralığında 11x11 ortak olasılık matrisi oluşturur ve normalize eder.
        rho parametresi olasılıkların negatif olmamasını garanti edecek sınırlar içinde tutulur.
        """
        # Pozitiflik koşulu: 1 - lam*mu*rho >= 0 ve 1 - rho >= 0
        rho_upper = min(0.25, 0.95 / max(1e-6, lambda_home * lambda_away))
        rho_lower = max(-0.25, -0.95 / max(lambda_home, lambda_away, 1e-6))
        rho_safe = float(np.clip(rho, rho_lower, rho_upper))

        goals = np.arange(cls.MAX_GOALS + 1)
        pmf_h = poisson.pmf(goals, lambda_home)
        pmf_a = poisson.pmf(goals, lambda_away)
        matrix = np.outer(pmf_h, pmf_a)

        for i in (0, 1):
            for j in (0, 1):
                matrix[i, j] *= cls._dixon_coles_tau(i, j, lambda_home, lambda_away, rho_safe)

        matrix = np.maximum(matrix, 0.0)
        total_prob = float(np.sum(matrix))
        if total_prob > 0:
            matrix /= total_prob
        return matrix

    @staticmethod
    def skellam_handicap_probs(
        lambda_home: float,
        lambda_away: float,
        handicap_line: float = -0.5,
    ) -> Dict[str, float]:
        """
        Analitik Skellam dağılımı (X - Y ~ Skellam(lambda_home, lambda_away)) ile
        kesin maç sonucu ve Asya handikap olasılıklarını sıfır simülasyon hatasıyla çözer.
        """
        prob_home_win = float(1.0 - skellam.cdf(0, lambda_home, lambda_away))
        prob_draw = float(skellam.pmf(0, lambda_home, lambda_away))
        prob_away_win = float(skellam.cdf(-1, lambda_home, lambda_away))

        # Ev sahibi handikapı: (X - Y) + handicap_line > 0  =>  (X - Y) > -handicap_line
        threshold = -handicap_line
        if math.isclose(threshold, round(threshold), abs_tol=1e-6):
            k_int = int(round(threshold))
            p_cover = float(1.0 - skellam.cdf(k_int, lambda_home, lambda_away))
            p_push = float(skellam.pmf(k_int, lambda_home, lambda_away))
            p_lose = float(skellam.cdf(k_int - 1, lambda_home, lambda_away))
        else:
            k_floor = math.floor(threshold)
            p_cover = float(1.0 - skellam.cdf(k_floor, lambda_home, lambda_away))
            p_push = 0.0
            p_lose = float(skellam.cdf(k_floor, lambda_home, lambda_away))

        return {
            "skellam_home": round(prob_home_win, 6),
            "skellam_draw": round(prob_draw, 6),
            "skellam_away": round(prob_away_win, 6),
            "handicap_cover": round(p_cover, 6),
            "handicap_push": round(p_push, 6),
            "handicap_lose": round(p_lose, 6),
        }

    @classmethod
    def monte_carlo_simulate(
        cls,
        matrix: np.ndarray,
        n_sims: int = MONTE_CARLO_ITERATIONS,
        seed: int = 42,
    ) -> Dict[str, float]:
        """
        Dixon-Coles ortak skor matrisinden 25.000 tekrarlı vektörize örnekleme yaparak
        birleşik pazarların (MS + Alt/Üst, MS + KG Var) olasılıklarını hesaplar.
        """
        rng = np.random.default_rng(seed)
        flat_probs = matrix.ravel()
        flat_probs = flat_probs / np.sum(flat_probs)
        n_cols = matrix.shape[1]

        sampled_idx = rng.choice(flat_probs.size, size=n_sims, p=flat_probs)
        home_goals = sampled_idx // n_cols
        away_goals = sampled_idx % n_cols
        total_goals = home_goals + away_goals

        home_win = home_goals > away_goals
        away_win = away_goals > home_goals
        over_2_5 = total_goals >= 3
        btts_yes = (home_goals >= 1) & (away_goals >= 1)

        return {
            "mc_home_and_over_2_5": float(np.mean(home_win & over_2_5)),
            "mc_away_and_over_2_5": float(np.mean(away_win & over_2_5)),
            "mc_home_and_btts": float(np.mean(home_win & btts_yes)),
            "mc_away_and_btts": float(np.mean(away_win & btts_yes)),
        }

    @classmethod
    def project_match(
        cls,
        stats: schemas.MatchStats,
        rho: float = -0.11,
        n_sims: int = MONTE_CARLO_ITERATIONS,
    ) -> FootballMatchProjection:
        lam_h, lam_a = cls.compute_hybrid_lambdas(stats)
        mat = cls.dixon_coles_matrix(lam_h, lam_a, rho=rho)

        # 1X2 olasılıkları
        prob_home = float(np.sum(np.tril(mat, -1)))
        prob_draw = float(np.sum(np.diag(mat)))
        prob_away = float(np.sum(np.triu(mat, 1)))

        # Toplam gol matrisi maskeleri
        idx_i, idx_j = np.indices(mat.shape)
        tot = idx_i + idx_j

        p_u15 = float(np.sum(mat[tot <= 1]))
        p_u25 = float(np.sum(mat[tot <= 2]))
        p_u35 = float(np.sum(mat[tot <= 3]))
        p_btts_yes = float(np.sum(mat[(idx_i >= 1) & (idx_j >= 1)]))

        mc = cls.monte_carlo_simulate(mat, n_sims=n_sims)

        return FootballMatchProjection(
            lambda_home=lam_h,
            lambda_away=lam_a,
            rho=rho,
            prob_home=round(prob_home, 6),
            prob_draw=round(prob_draw, 6),
            prob_away=round(prob_away, 6),
            prob_over_1_5=round(1.0 - p_u15, 6),
            prob_under_1_5=round(p_u15, 6),
            prob_over_2_5=round(1.0 - p_u25, 6),
            prob_under_2_5=round(p_u25, 6),
            prob_over_3_5=round(1.0 - p_u35, 6),
            prob_under_3_5=round(p_u35, 6),
            prob_btts_yes=round(p_btts_yes, 6),
            prob_btts_no=round(1.0 - p_btts_yes, 6),
            prob_home_and_over_2_5=round(mc["mc_home_and_over_2_5"], 6),
            prob_away_and_over_2_5=round(mc["mc_away_and_over_2_5"], 6),
            score_matrix=mat,
        )


# ---------------------------------------------------------------------------
# 3. Basketbol (PACE + Heteroskedastik Gaussian) & Buz Hokeyi (Negatif Binom)
# ---------------------------------------------------------------------------

class BasketballQuantModel:
    """
    Hücum/Savunma Verimliliği (ORTG/DRTG) ve Tempo (PACE) tabanlı basketbol motoru.
    Maç temposu arttıkça puan farkı standart sapmasını heteroskedastik olarak ölçekler.
    """

    @staticmethod
    def project_game(
        stats: schemas.MatchStats,
        league_name: str = "NBA",
    ) -> Dict[str, float]:
        is_euro = "euro" in league_name.lower()
        league_pace = 71.5 if is_euro else 99.5
        league_eff = 111.0 if is_euro else 113.5
        base_spread_std = 10.2 if is_euro else 11.8
        base_total_std = 13.5 if is_euro else 16.5
        home_court_adv = 3.3 if is_euro else 2.7

        h_pace = float(getattr(stats, "home_pace", 0.0) or league_pace)
        a_pace = float(getattr(stats, "away_pace", 0.0) or league_pace)
        expected_pace = (h_pace * a_pace) / league_pace

        h_ortg = float(getattr(stats, "home_ortg", 0.0) or league_eff)
        a_ortg = float(getattr(stats, "away_ortg", 0.0) or league_eff)
        h_drtg = float(getattr(stats, "home_drtg", 0.0) or league_eff)
        a_drtg = float(getattr(stats, "away_drtg", 0.0) or league_eff)

        exp_h_eff = (h_ortg * a_drtg) / league_eff
        exp_a_eff = (a_ortg * h_drtg) / league_eff

        proj_home_pts = (expected_pace / 100.0) * exp_h_eff + (home_court_adv / 2.0)
        proj_away_pts = (expected_pace / 100.0) * exp_a_eff - (home_court_adv / 2.0)
        proj_margin = proj_home_pts - proj_away_pts
        proj_total = proj_home_pts + proj_away_pts

        # Heteroskedastik standart sapma: tempo arttıkça varyans büyür
        pace_ratio = max(0.75, min(1.30, expected_pace / league_pace))
        spread_std = base_spread_std * math.sqrt(pace_ratio)
        total_std = base_total_std * math.sqrt(pace_ratio)

        prob_home_ml = float(1.0 - norm.cdf(0.0, loc=proj_margin, scale=spread_std))
        prob_away_ml = 1.0 - prob_home_ml

        return {
            "expected_pace": round(expected_pace, 2),
            "proj_home_pts": round(proj_home_pts, 2),
            "proj_away_pts": round(proj_away_pts, 2),
            "proj_margin": round(proj_margin, 2),
            "proj_total": round(proj_total, 2),
            "spread_std": round(spread_std, 3),
            "total_std": round(total_std, 3),
            "prob_home": round(prob_home_ml, 6),
            "prob_away": round(prob_away_ml, 6),
        }

    @staticmethod
    def evaluate_line(
        proj_mean: float,
        proj_std: float,
        line: float,
        side: str,
    ) -> float:
        """
        Handikap (spread) veya Toplam Sayı (totals) çizgisi için olasılık döndürür.
        side: 'over', 'under', 'home', 'away'
        """
        s = side.lower()
        if s == "over":
            return float(1.0 - norm.cdf(line, loc=proj_mean, scale=proj_std))
        if s == "under":
            return float(norm.cdf(line, loc=proj_mean, scale=proj_std))
        if s == "home":
            # Ev sahibi handikapı (örneğin -4.5): margin > -line
            return float(1.0 - norm.cdf(-line, loc=proj_mean, scale=proj_std))
        if s == "away":
            # Deplasman handikapı (örneğin +4.5): margin < line
            return float(norm.cdf(line, loc=proj_mean, scale=proj_std))
        raise ValueError(f"Desteklenmeyen basketbol tarafı: {side}")


class HockeyQuantModel:
    """
    Buz hokeyinde boş kale golleri (empty-netters) ve güç oyunu (power-play) kümelenmesinin
    yarattığı aşırı yayılımı (overdispersion) Negatif Binom dağılımı ile modelleyen motor.
    """

    DEFAULT_DISPERSION_ALPHA: float = 0.14  # Var(X) = mu + alpha * mu^2

    @classmethod
    def _nb_pmf(cls, max_goals: int, mu: float, alpha: float) -> np.ndarray:
        goals = np.arange(max_goals + 1)
        if alpha <= 1e-6:
            return poisson.pmf(goals, mu)
        r = 1.0 / alpha
        p = r / (r + mu)
        return nbinom.pmf(goals, r, p)

    @classmethod
    def project_game(
        cls,
        stats: schemas.MatchStats,
        alpha: float = DEFAULT_DISPERSION_ALPHA,
    ) -> Dict[str, float]:
        mu_h = float(getattr(stats, "home_xg", 0.0) or getattr(stats, "home_goals_avg", 3.10))
        mu_a = float(getattr(stats, "away_xg", 0.0) or getattr(stats, "away_goals_avg", 2.85))
        mu_h = float(np.clip(mu_h, 0.8, 6.0))
        mu_a = float(np.clip(mu_a, 0.8, 6.0))

        max_g = 14
        pmf_h = cls._nb_pmf(max_g, mu_h, alpha)
        pmf_a = cls._nb_pmf(max_g, mu_a, alpha)
        mat = np.outer(pmf_h, pmf_a)
        mat /= np.sum(mat)

        p_reg_home = float(np.sum(np.tril(mat, -1)))
        p_reg_draw = float(np.sum(np.diag(mat)))
        p_reg_away = float(np.sum(np.triu(mat, 1)))

        # Uzatma + Penaltılar (OT/SO): beraberlik olasılığı ev sahibi hafif avantajıyla (%52/%48) bölünür
        p_ml_home = p_reg_home + 0.52 * p_reg_draw
        p_ml_away = p_reg_away + 0.48 * p_reg_draw

        idx_i, idx_j = np.indices(mat.shape)
        tot = idx_i + idx_j
        diff = idx_i - idx_j

        p_over_5_5 = float(np.sum(mat[tot >= 6]))
        p_over_6_5 = float(np.sum(mat[tot >= 7]))
        p_home_puckline_minus_1_5 = float(np.sum(mat[diff >= 2]))
        p_away_puckline_plus_1_5 = float(np.sum(mat[diff <= 1]))

        return {
            "mu_home": round(mu_h, 3),
            "mu_away": round(mu_a, 3),
            "prob_reg_home": round(p_reg_home, 6),
            "prob_reg_draw": round(p_reg_draw, 6),
            "prob_reg_away": round(p_reg_away, 6),
            "prob_home": round(p_ml_home, 6),
            "prob_away": round(p_ml_away, 6),
            "prob_over_5.5": round(p_over_5_5, 6),
            "prob_under_5.5": round(1.0 - p_over_5_5, 6),
            "prob_over_6.5": round(p_over_6_5, 6),
            "prob_under_6.5": round(1.0 - p_over_6_5, 6),
            "prob_home_-1.5": round(p_home_puckline_minus_1_5, 6),
            "prob_away_+1.5": round(p_away_puckline_plus_1_5, 6),
        }


# ---------------------------------------------------------------------------
# 4. Olasılık Kalibrasyonu, Shrinkage ve Log-Opinion Pool
# ---------------------------------------------------------------------------

class ProbabilityCalibrator:
    """
    Model tahminlerini piyasa keskinliği ile birleştirir ve aşırı özgüveni törpüler.
    """

    @staticmethod
    def log_opinion_pool(
        probs: Sequence[float],
        weights: Optional[Sequence[float]] = None,
    ) -> float:
        """
        Log-odds uzayında ağırlıklı olasılık birleştirme:
            logit(P) = sum(w_i * ln(p_i / (1 - p_i)))
        """
        p_arr = np.clip(np.asarray(probs, dtype=float), 1e-5, 1.0 - 1e-5)
        if weights is None:
            w_arr = np.ones_like(p_arr) / len(p_arr)
        else:
            w_arr = np.asarray(weights, dtype=float)
            w_sum = float(np.sum(w_arr))
            w_arr = (w_arr / w_sum) if w_sum > 0 else (np.ones_like(p_arr) / len(p_arr))

        logits = np.log(p_arr / (1.0 - p_arr))
        pooled_logit = float(np.sum(w_arr * logits))
        return float(1.0 / (1.0 + math.exp(-pooled_logit)))

    @staticmethod
    def shrink_probability(
        p_model: float,
        p_sharp_devig: Optional[float],
        hours_to_kickoff: float = 12.0,
    ) -> float:
        """
        Standart büzüşme: P_kalibre = 0.70 * P_model + 0.30 * P_pinnacle_devig.
        Maç başlangıcına (T < 2 saat) yaklaşıldıkça piyasa bilgisi ağırlığı dinamik artar.
        """
        p_m = float(np.clip(p_model, 0.01, 0.99))
        if p_sharp_devig is None:
            return round(p_m, 6)

        p_s = float(np.clip(p_sharp_devig, 0.01, 0.99))
        if hours_to_kickoff <= 1.5:
            w_model, w_sharp = 0.35, 0.65
        elif hours_to_kickoff <= 4.0:
            w_model, w_sharp = 0.55, 0.45
        else:
            w_model, w_sharp = 0.70, 0.30

        calibrated = w_model * p_m + w_sharp * p_s
        return round(float(np.clip(calibrated, 0.01, 0.99)), 6)


# ---------------------------------------------------------------------------
# 5. Beklenen Değer (+EV), Belirsizlik Cezalı Kesirli Kelly & MBS Risk Motoru
# ---------------------------------------------------------------------------

class RiskMathEngine:
    """
    +EV hesaplama, analist standart sapması cezalı Kesirli Kelly birim boyutlandırma
    ve TR İddaa MBS birleşik kupon marj erimesi kontrolleri.
    """

    @staticmethod
    def calculate_ev(calibrated_prob: float, iddaa_odds: float) -> float:
        """EV = (P_calibrated * O_iddaa) - 1"""
        if iddaa_odds <= 1.0:
            return -1.0
        return round((float(calibrated_prob) * float(iddaa_odds)) - 1.0, 6)

    @staticmethod
    def minimum_required_prob(iddaa_odds: float) -> float:
        """Verilen oranın başa baş (EV = 0) olması için gereken minimum gerçek olasılık."""
        if iddaa_odds <= 1.0:
            return 1.0
        return round(1.0 / float(iddaa_odds), 6)

    @staticmethod
    def confidence_score_1_to_20(
        ev_percent: float,
        calibrated_prob: float,
        consensus_std: float = 0.0,
    ) -> int:
        """
        EV büyüklüğü, kazanma olasılığı ve analist tutarlılığından 1-20 arası disiplinli güven skoru üretir.
        """
        if ev_percent <= 0:
            return 1
        raw_score = (
            6.0
            + min(8.0, ev_percent * 95.0)
            + max(0.0, (calibrated_prob - 0.50) * 14.0)
            - min(5.0, consensus_std * 45.0)
        )
        return int(np.clip(round(raw_score), 1, 20))

    @classmethod
    def uncertainty_penalized_kelly(
        cls,
        calibrated_prob: float,
        iddaa_odds: float,
        analyst_probs: Optional[Sequence[float]] = None,
        kelly_fraction: float = KELLY_FRACTION,
        uncertainty_kappa: float = 25.0,
        max_unit_cap: int = MAX_UNIT_CAP,
        bankroll_units: float = 100.0,
    ) -> Dict[str, Any]:
        """
        Belirsizlik Cezalı Kesirli Kelly Formülü:
            f* = gamma * (P * O - 1) / ((O - 1) * (1 + kappa * sigma_analysts^2))

        1-20 birim ölçeğine dönüştürülmüş önerilen birimi ve tüm ara metrikleri döndürür.
        """
        ev = cls.calculate_ev(calibrated_prob, iddaa_odds)
        if analyst_probs and len(analyst_probs) >= 2:
            sigma = float(np.std(np.asarray(analyst_probs, dtype=float), ddof=0))
        else:
            sigma = 0.0

        if ev <= 0.0 or iddaa_odds <= 1.0:
            return {
                "ev": ev,
                "analyst_std": round(sigma, 6),
                "full_kelly_pct": 0.0,
                "penalized_kelly_pct": 0.0,
                "suggested_units": 0.0,
                "confidence_score": 1,
                "passes_filters": False,
            }

        b = iddaa_odds - 1.0
        full_kelly = ev / b
        penalty_denom = 1.0 + uncertainty_kappa * (sigma ** 2)
        penalized_f = kelly_fraction * (full_kelly / penalty_denom)

        # Bankroll yüzdesini 1-20 birim ölçeğine çevir (100 birimlik kasa tabanında)
        raw_units = penalized_f * bankroll_units
        capped_units = round(float(np.clip(raw_units, 1.0, float(max_unit_cap))), 2)

        passes = (iddaa_odds >= MIN_IDDAA_ODDS) and (ev >= MIN_EV_THRESHOLD)
        conf_score = cls.confidence_score_1_to_20(ev, calibrated_prob, sigma)

        return {
            "ev": ev,
            "analyst_std": round(sigma, 6),
            "full_kelly_pct": round(full_kelly * 100.0, 3),
            "penalized_kelly_pct": round(penalized_f * 100.0, 3),
            "suggested_units": capped_units if passes else 0.0,
            "confidence_score": conf_score,
            "passes_filters": passes,
        }

    @classmethod
    def evaluate_combo_mbs(
        cls,
        legs: Sequence[Tuple[float, float]],
        correlation_penalty: float = 0.0,
        kelly_fraction: float = KELLY_FRACTION,
        max_unit_cap: int = MAX_UNIT_CAP,
    ) -> Dict[str, Any]:
        """
        MBS > 1 zorunluluğunda çoklu kuponun bileşik gerçek olasılığını,
        bileşik İddaa oranını ve kümülatif marj erimesi sonrası net +EV'yi hesaplar.

        Args:
            legs: [(calibrated_prob_1, iddaa_odds_1), (calibrated_prob_2, iddaa_odds_2), ...]
            correlation_penalty: Aynı lig/maç içi korelasyon cezası (0.0 - 0.15)
        """
        if not legs:
            return {"joint_prob": 0.0, "combined_odds": 1.0, "combo_ev": -1.0, "suggested_units": 0.0}

        joint_prob = 1.0
        combined_odds = 1.0
        for p_leg, o_leg in legs:
            joint_prob *= float(np.clip(p_leg, 0.01, 0.99))
            combined_odds *= float(max(1.01, o_leg))

        joint_prob *= max(0.75, 1.0 - max(0.0, correlation_penalty))
        combo_ev = cls.calculate_ev(joint_prob, combined_odds)

        if combo_ev < MIN_EV_THRESHOLD or combined_odds < MIN_IDDAA_ODDS:
            return {
                "joint_prob": round(joint_prob, 6),
                "combined_odds": round(combined_odds, 4),
                "combo_ev": combo_ev,
                "suggested_units": 0.0,
                "is_profitable": False,
            }

        kelly_res = cls.uncertainty_penalized_kelly(
            calibrated_prob=joint_prob,
            iddaa_odds=combined_odds,
            kelly_fraction=kelly_fraction * 0.75,  # Kombine kuponlarda ekstra %25 muhafazakarlık
            max_unit_cap=max_unit_cap,
        )
        return {
            "joint_prob": round(joint_prob, 6),
            "combined_odds": round(combined_odds, 4),
            "combo_ev": combo_ev,
            "suggested_units": kelly_res["suggested_units"],
            "is_profitable": True,
        }
