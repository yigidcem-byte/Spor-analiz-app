"""
BetQuant AI - analysts/base.py
==============================
Tüm 7 bağımsız kantitatif analist için ortak temel sınıf, şema adaptörü,
TR İddaa (1.40+ oran & MBS) filtreleri ve Kesirli Kelly / 1-20 güven ölçeği altyapısı.

Tek Yönlü Pipeline:
    config -> schemas -> database -> api_client -> math_engine -> analysts/*.py -> engine -> llm_reporter -> app
"""

from __future__ import annotations

import logging
import math
import os
from abc import ABC, abstractmethod
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import config
import schemas
from math_engine import (
    DevigEngine,
    ProbabilityCalibrator,
    RiskMathEngine,
)

logger = logging.getLogger("betquant.analysts")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)


def get_cfg(name: str, default: Any) -> Any:
    """config.py sabitlerini güvenli şekilde okur; yoksa ortam değişkeni veya varsayılanı döner."""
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


MIN_IDDAA_ODDS: float = float(get_cfg("MIN_IDDAA_ODDS", 1.40))
MIN_EV_THRESHOLD: float = float(get_cfg("MIN_EV_THRESHOLD", 0.03))
KELLY_FRACTION: float = float(get_cfg("KELLY_FRACTION", 0.25))
MAX_UNIT_CAP: int = int(get_cfg("MAX_UNIT_CAP", 20))


def build_schema_instance(cls: Any, payload: Dict[str, Any]) -> Any:
    """
    Pydantic v1/v2 BaseModel veya Python dataclass fark etmeksizin
    yalnızca şemada tanımlı alanları geçirerek nesne oluşturur.
    """
    if hasattr(cls, "model_fields"):
        allowed = set(cls.model_fields.keys())
        filtered = {k: v for k, v in payload.items() if k in allowed}
        return cls(**filtered)
    if hasattr(cls, "__fields__"):
        allowed = set(cls.__fields__.keys())
        filtered = {k: v for k, v in payload.items() if k in allowed}
        return cls(**filtered)
    if is_dataclass(cls):
        allowed = set(cls.__dataclass_fields__.keys())
        filtered = {k: v for k, v in payload.items() if k in allowed}
        return cls(**filtered)
    return cls(**payload)


def schema_to_dict(obj: Any) -> Dict[str, Any]:
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    if is_dataclass(obj):
        return asdict(obj)
    if isinstance(obj, dict):
        return dict(obj)
    return dict(vars(obj))


class BaseAnalyst(ABC):
    """
    7 özerk analistin tamamının miras aldığı soyut taban sınıf.
    Her analist bağımsız çalışır, oy birliği aramaz ve kendi matematiksel uzmanlık
    alanından gelen +EV sinyallerini schemas.AnalystSignal listesi olarak üretir.
    """

    ANALYST_ID: str = "base_analyst"
    ANALYST_NAME: str = "Base Quant Analyst"
    SPECIALTY: str = "Multi-Market Quantitative"
    SUPPORTED_SPORTS: Tuple[str, ...] = ("football", "basketball", "ice_hockey")

    def __init__(
        self,
        min_iddaa_odds: float = MIN_IDDAA_ODDS,
        min_ev_threshold: float = MIN_EV_THRESHOLD,
        kelly_fraction: float = KELLY_FRACTION,
        max_unit_cap: int = MAX_UNIT_CAP,
    ) -> None:
        self.min_iddaa_odds = float(min_iddaa_odds)
        self.min_ev_threshold = float(min_ev_threshold)
        self.kelly_fraction = float(kelly_fraction)
        self.max_unit_cap = int(max_unit_cap)

    @abstractmethod
    def analyze(self, match: schemas.MatchData) -> List[schemas.AnalystSignal]:
        """Tek bir maçı inceler ve kriterleri geçen tüm bağımsız sinyalleri döndürür."""
        raise NotImplementedError

    # -----------------------------------------------------------------------
    # Ortak Veri Çıkarma & Zaman / Kalite Yardımcıları
    # -----------------------------------------------------------------------

    def supports_match(self, match: schemas.MatchData) -> bool:
        sport = str(getattr(match, "sport", "")).lower().strip()
        return sport in self.SUPPORTED_SPORTS

    @staticmethod
    def hours_to_kickoff(match: schemas.MatchData) -> float:
        """Maç başlangıcına kalan süreyi saat cinsinden döndürür."""
        commence = getattr(match, "commence_time", None)
        if not isinstance(commence, datetime):
            return 12.0
        now_utc = datetime.now(timezone.utc)
        if commence.tzinfo is None:
            commence_utc = commence.replace(tzinfo=timezone.utc)
        else:
            commence_utc = commence.astimezone(timezone.utc)
        diff_hours = (commence_utc - now_utc).total_seconds() / 3600.0
        return max(0.1, round(diff_hours, 2))

    def get_iddaa_candidates(
        self,
        match: schemas.MatchData,
        allowed_markets: Optional[Sequence[str]] = None,
        min_odds_override: Optional[float] = None,
        max_odds_override: Optional[float] = None,
    ) -> List[schemas.MarketOdds]:
        """
        match.odds_list içinden 'iddaa_tr' oranlarını süzer;
        minimum 1.40 İddaa oran barajı ve pazar filtrelerini uygular.
        """
        floor_odds = max(self.min_iddaa_odds, float(min_odds_override or self.min_iddaa_odds))
        ceil_odds = float(max_odds_override) if max_odds_override is not None else 25.0
        allowed_set = set(allowed_markets) if allowed_markets else None

        # Aynı (market_type, selection) için en güncel iddaa_tr kaydını al
        latest_map: Dict[Tuple[str, str], schemas.MarketOdds] = {}
        for item in getattr(match, "odds_list", []) or []:
            bm = str(getattr(item, "bookmaker", "")).lower()
            if bm != "iddaa_tr":
                continue
            m_type = str(getattr(item, "market_type", "")).lower()
            sel = str(getattr(item, "selection", "")).lower()
            odd_val = float(getattr(item, "odds", 0.0))

            if allowed_set and m_type not in allowed_set:
                continue
            if odd_val < floor_odds or odd_val > ceil_odds:
                continue

            key = (m_type, sel)
            prev = latest_map.get(key)
            if prev is None:
                latest_map[key] = item
            else:
                prev_ts = getattr(prev, "timestamp", datetime.min.replace(tzinfo=timezone.utc))
                cur_ts = getattr(item, "timestamp", datetime.min.replace(tzinfo=timezone.utc))
                if cur_ts >= prev_ts:
                    latest_map[key] = item

        return list(latest_map.values())

    @staticmethod
    def get_sharp_benchmark(
        match: schemas.MatchData,
        market_type: str,
        selection: str,
    ) -> Tuple[Optional[float], Optional[float]]:
        """DevigEngine üzerinden Pinnacle/Betfair marjsız olasılığı ve adil oranı döndürür."""
        odds_list = getattr(match, "odds_list", []) or []
        p_sharp, fair_odds, _ = DevigEngine.extract_sharp_consensus(
            odds_list=odds_list,
            market_type=market_type,
            selection=selection,
        )
        return p_sharp, fair_odds

    @staticmethod
    def apply_estimation_haircut(
        prob: float,
        match: schemas.MatchData,
        extra_haircut: float = 0.0,
    ) -> float:
        """
        Alt liglerde xG tahmini (is_xg_estimated=True) kullanıldıysa aşırı iyimserliği
        %50'ye doğru hafifçe büzerek model hatası riskini düşürür.
        """
        stats = getattr(match, "stats", None)
        is_est = bool(getattr(stats, "is_xg_estimated", False)) if stats is not None else False
        shrink = (0.06 if is_est else 0.0) + max(0.0, extra_haircut)
        p_adj = prob * (1.0 - shrink) + 0.50 * shrink
        return float(np.clip(p_adj, 0.01, 0.99))

    def build_signal(
        self,
        match: schemas.MatchData,
        market_item: schemas.MarketOdds,
        raw_model_prob: float,
        sharp_prob: Optional[float],
        reasoning: str,
        confidence_bonus: float = 0.0,
        extra_metrics: Optional[Dict[str, Any]] = None,
        min_ev_override: Optional[float] = None,
    ) -> Optional[schemas.AnalystSignal]:
        """
        Model olasılığını piyasa keskinliğiyle kalibre eder, +EV ve 1.40+ İddaa
        kurallarını doğrular, Kesirli Kelly birimini hesaplar ve schemas.AnalystSignal döner.
        """
        iddaa_odds = float(getattr(market_item, "odds", 0.0))
        if iddaa_odds < self.min_iddaa_odds:
            return None

        m_type = str(getattr(market_item, "market_type", ""))
        selection = str(getattr(market_item, "selection", ""))
        mbs = int(getattr(market_item, "mbs", 1) or 1)

        hours_left = self.hours_to_kickoff(match)
        calibrated_prob = ProbabilityCalibrator.shrink_probability(
            p_model=raw_model_prob,
            p_sharp_devig=sharp_prob,
            hours_to_kickoff=hours_left,
        )

        ev = RiskMathEngine.calculate_ev(calibrated_prob, iddaa_odds)
        required_ev = float(min_ev_override if min_ev_override is not None else self.min_ev_threshold)
        if ev < required_ev:
            return None

        # Analist vs keskin piyasa belirsizlik farkı (sigma)
        analyst_samples = [raw_model_prob]
        if sharp_prob is not None:
            analyst_samples.append(sharp_prob)

        kelly_info = RiskMathEngine.uncertainty_penalized_kelly(
            calibrated_prob=calibrated_prob,
            iddaa_odds=iddaa_odds,
            analyst_probs=analyst_samples,
            kelly_fraction=self.kelly_fraction,
            max_unit_cap=self.max_unit_cap,
        )
        if not kelly_info["passes_filters"]:
            return None

        raw_conf = float(kelly_info["confidence_score"]) + float(confidence_bonus)
        confidence_20 = int(np.clip(round(raw_conf), 1, 20))
        fair_odds = round(1.0 / calibrated_prob, 3)

        metrics_payload: Dict[str, Any] = {
            "analyst_id": self.ANALYST_ID,
            "raw_model_prob": round(raw_model_prob, 4),
            "sharp_fair_prob": round(sharp_prob, 4) if sharp_prob is not None else None,
            "calibrated_prob": round(calibrated_prob, 4),
            "fair_odds": fair_odds,
            "iddaa_odds": round(iddaa_odds, 2),
            "ev_pct": round(ev * 100.0, 2),
            "kelly_pct": kelly_info["penalized_kelly_pct"],
            "suggested_units": kelly_info["suggested_units"],
            "mbs": mbs,
            "hours_to_kickoff": hours_left,
        }
        if extra_metrics:
            metrics_payload.update(extra_metrics)

        now_utc = datetime.now(timezone.utc)
        signal_payload: Dict[str, Any] = {
            # Ana kanonik alanlar
            "match_id": str(getattr(match, "match_id", "")),
            "analyst_id": self.ANALYST_ID,
            "analyst_name": self.ANALYST_NAME,
            "specialty": self.SPECIALTY,
            "sport": str(getattr(match, "sport", "")),
            "league": str(getattr(match, "league", "")),
            "home_team": str(getattr(match, "home_team", "")),
            "away_team": str(getattr(match, "away_team", "")),
            "commence_time": getattr(match, "commence_time", now_utc),
            "market_type": m_type,
            "selection": selection,
            "odds": round(iddaa_odds, 2),
            "iddaa_odds": round(iddaa_odds, 2),
            "fair_odds": fair_odds,
            "model_prob": round(raw_model_prob, 6),
            "true_prob": round(calibrated_prob, 6),
            "calibrated_prob": round(calibrated_prob, 6),
            "sharp_prob": round(sharp_prob, 6) if sharp_prob is not None else None,
            "ev": round(ev, 6),
            "expected_value": round(ev, 6),
            "ev_pct": round(ev * 100.0, 2),
            "kelly_fraction": round(kelly_info["penalized_kelly_pct"] / 100.0, 5),
            "suggested_units": kelly_info["suggested_units"],
            "units": kelly_info["suggested_units"],
            "confidence_score": confidence_20,
            "confidence": confidence_20,
            "mbs": mbs,
            "reasoning": reasoning,
            "rationale": reasoning,
            "metrics": metrics_payload,
            "metadata": metrics_payload,
            "timestamp": now_utc,
        }
        return build_schema_instance(schemas.AnalystSignal, signal_payload)
