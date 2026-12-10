"""
BetQuant AI - analysts/__init__.py
===================================
7 bağımsız analist modülünün merkezi kayıt ve toplu çalıştırma arayüzü.
"""

from __future__ import annotations

from typing import Any, Dict, List

import schemas
from analysts.base import BaseAnalyst
from analysts.bora_underdog import BoraUnderdogAnalyst
from analysts.cem_tempo import CemTempoAnalyst
from analysts.hakan_kasa import HakanKasaAnalyst
from analysts.kaan_buzul import KaanBuzulAnalyst
from analysts.kerem_poisson import KeremPoissonAnalyst
from analysts.mert_keskin import MertKeskinAnalyst
from analysts.selim_taktik import SelimTaktikAnalyst

ANALYST_CLASSES = [
    KeremPoissonAnalyst,
    MertKeskinAnalyst,
    CemTempoAnalyst,
    SelimTaktikAnalyst,
    BoraUnderdogAnalyst,
    KaanBuzulAnalyst,
    HakanKasaAnalyst,
]


def get_all_analysts() -> List[BaseAnalyst]:
    """Tüm 7 özerk analist örneğini döndürür."""
    return [cls() for cls in ANALYST_CLASSES]


def collect_raw_signals(match: schemas.MatchData) -> List[schemas.AnalystSignal]:
    """Tek bir maç için 7 analistin tamamını oylama olmaksızın bağımsız çalıştırır."""
    raw: List[schemas.AnalystSignal] = []
    for analyst in get_all_analysts():
        raw.extend(analyst.analyze(match))
    return raw


def run_daily_slate(
    matches: List[schemas.MatchData],
    bankroll_tl: float = 10000.0,
    current_drawdown_pct: float = 0.0,
    max_daily_picks: int = 2,
) -> Dict[str, Any]:
    """
    Günün tüm maçlarını 7 bağımsız analiste taratır ve Hakan'ın merkezi risk
    denetiminden geçirerek sabah rutini için en iyi 1-2 tercihi döndürür.
    """
    all_raw_signals: List[schemas.AnalystSignal] = []
    for match in matches:
        all_raw_signals.extend(collect_raw_signals(match))

    auditor = HakanKasaAnalyst()
    return auditor.audit_daily_signals(
        raw_signals=all_raw_signals,
        bankroll_tl=bankroll_tl,
        current_drawdown_pct=current_drawdown_pct,
        max_daily_picks=max_daily_picks,
    )


__all__ = [
    "BaseAnalyst",
    "KeremPoissonAnalyst",
    "MertKeskinAnalyst",
    "CemTempoAnalyst",
    "SelimTaktikAnalyst",
    "BoraUnderdogAnalyst",
    "KaanBuzulAnalyst",
    "HakanKasaAnalyst",
    "ANALYST_CLASSES",
    "get_all_analysts",
    "collect_raw_signals",
    "run_daily_slate",
]
