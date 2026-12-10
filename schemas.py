"""
BetQuant AI — schemas.py
========================
Modüller arası veri sözleşmesi (Pydantic v2).

Konvansiyonlar
--------------
* Tüm datetime alanları UTC'ye normalize edilir (naive gelirse UTC kabul edilir).
* `ev_percent` YÜZDE cinsindendir (4.2 = %4.2); kesir karşılığı `AnalystSignal.ev`.
  config.MIN_EV_THRESHOLD kesir (0.03) olduğundan karşılaştırmalar `signal.ev` ile yapılır.
* `selection` isimlendirmesi:
    h2h     -> "home" | "draw" | "away"
    totals  -> "over_2.5" | "under_2.5"
    spreads -> "home_-1.5" | "away_+1.5"
* bookmaker isimleri küçük harfe normalize edilir ("pinnacle", "betfair_ex_eu", "iddaa_tr").
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

import config

Sport = Literal["football", "basketball", "ice_hockey"]
MarketType = Literal["h2h", "totals", "spreads"]
Shift = Literal["DAY", "NIGHT"]
PickStatus = Literal["PENDING", "WON", "LOST", "VOID", "PASSED"]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_utc(value: datetime) -> datetime:
    """Naive datetime'ı UTC kabul eder; aware olanı UTC'ye çevirir."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)


# ──────────────────────────────────────────────────────────────────────────────
# 1) MarketOdds
# ──────────────────────────────────────────────────────────────────────────────
class MarketOdds(_Base):
    bookmaker: str
    market_type: MarketType
    selection: str
    odds: float = Field(gt=1.0)
    mbs: int = Field(default=1, ge=1)
    timestamp: datetime = Field(default_factory=utcnow)

    @field_validator("bookmaker", "selection")
    @classmethod
    def _normalize_text(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("timestamp")
    @classmethod
    def _utc_timestamp(cls, v: datetime) -> datetime:
        return to_utc(v)


# ──────────────────────────────────────────────────────────────────────────────
# 2) MatchStats
# ──────────────────────────────────────────────────────────────────────────────
class MatchStats(_Base):
    home_xg: Optional[float] = Field(default=None, ge=0)
    away_xg: Optional[float] = Field(default=None, ge=0)
    home_npxg: Optional[float] = Field(default=None, ge=0)
    away_npxg: Optional[float] = Field(default=None, ge=0)
    home_goals_avg: Optional[float] = Field(default=None, ge=0)
    away_goals_avg: Optional[float] = Field(default=None, ge=0)
    home_pace: Optional[float] = Field(default=None, ge=0)
    away_pace: Optional[float] = Field(default=None, ge=0)
    home_ortg: Optional[float] = Field(default=None, ge=0)
    away_ortg: Optional[float] = Field(default=None, ge=0)
    home_drtg: Optional[float] = Field(default=None, ge=0)
    away_drtg: Optional[float] = Field(default=None, ge=0)
    missing_key_players_home: list[str] = Field(default_factory=list)
    missing_key_players_away: list[str] = Field(default_factory=list)
    weather_rain_mm: float = Field(default=0.0, ge=0)
    weather_wind_kmh: float = Field(default=0.0, ge=0)
    referee_cards_avg: Optional[float] = Field(default=None, ge=0)

    # api_client fallback bayrağı: xG/npxG yoksa gerçekleşen gol ortalamasından türetildi
    is_xg_estimated: bool = False

    @property
    def has_football_inputs(self) -> bool:
        return None not in (
            self.home_npxg, self.away_npxg, self.home_goals_avg, self.away_goals_avg,
        )

    @property
    def has_goal_rates(self) -> bool:
        return self.home_goals_avg is not None and self.away_goals_avg is not None

    @property
    def has_basketball_inputs(self) -> bool:
        return None not in (
            self.home_pace, self.away_pace,
            self.home_ortg, self.away_ortg,
            self.home_drtg, self.away_drtg,
        )


# ──────────────────────────────────────────────────────────────────────────────
# 3) MatchData
# ──────────────────────────────────────────────────────────────────────────────
class MatchData(_Base):
    match_id: str
    sport: Sport
    league: str
    home_team: str
    away_team: str
    commence_time: datetime
    odds_list: list[MarketOdds] = Field(default_factory=list)
    stats: MatchStats = Field(default_factory=MatchStats)

    @field_validator("commence_time")
    @classmethod
    def _utc_commence(cls, v: datetime) -> datetime:
        return to_utc(v)

    # -- Yardımcılar (analistler / engine / database kullanır) ------------------
    def odds_history(self, bookmaker: str, market_type: str, selection: str) -> list[MarketOdds]:
        """Bir seçimin zaman sıralı oran geçmişi (Sharp Steam takibi için)."""
        book, sel = bookmaker.strip().lower(), selection.strip().lower()
        rows = [
            o for o in self.odds_list
            if o.bookmaker == book and o.market_type == market_type and o.selection == sel
        ]
        return sorted(rows, key=lambda o: o.timestamp)

    def odds_map(self, bookmaker: str, market_type: str) -> dict[str, MarketOdds]:
        """Bookmaker + pazar için seçim başına EN GÜNCEL oran kaydı."""
        book = bookmaker.strip().lower()
        latest: dict[str, MarketOdds] = {}
        for o in sorted(self.odds_list, key=lambda x: x.timestamp):
            if o.bookmaker == book and o.market_type == market_type:
                latest[o.selection] = o
        return latest

    def get_market_odds(self, bookmaker: str, market_type: str, selection: str) -> Optional[MarketOdds]:
        return self.odds_map(bookmaker, market_type).get(selection.strip().lower())

    def get_odds(self, bookmaker: str, market_type: str, selection: str) -> Optional[float]:
        rec = self.get_market_odds(bookmaker, market_type, selection)
        return rec.odds if rec else None

    def get_mbs(self, bookmaker: str, market_type: str, selection: str) -> int:
        rec = self.get_market_odds(bookmaker, market_type, selection)
        return rec.mbs if rec else 1

    def minutes_to_kickoff(self, now: Optional[datetime] = None) -> float:
        ref = to_utc(now) if now else utcnow()
        return (self.commence_time - ref).total_seconds() / 60.0


# ──────────────────────────────────────────────────────────────────────────────
# 4) AnalystSignal
# ──────────────────────────────────────────────────────────────────────────────
class AnalystSignal(_Base):
    analyst_name: str
    match_id: str
    market_type: MarketType
    selection: str
    model_prob: float = Field(ge=0.0, le=1.0)
    calibrated_prob: float = Field(ge=0.0, le=1.0)
    pinnacle_fair_prob: float = Field(ge=0.0, le=1.0)
    iddaa_odds: float = Field(gt=1.0)
    ev_percent: float
    confidence_score: int = Field(ge=1, le=20)
    suggested_units: float = Field(ge=0.0, le=float(config.MAX_UNIT_CAP))
    reasoning_metrics: dict[str, Any] = Field(default_factory=dict)

    @field_validator("selection")
    @classmethod
    def _normalize_selection(cls, v: str) -> str:
        return v.strip().lower()

    @property
    def ev(self) -> float:
        """EV kesir olarak (0.042 = %4.2)."""
        return self.ev_percent / 100.0

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.match_id, self.market_type, self.selection)


# ──────────────────────────────────────────────────────────────────────────────
# 5) FinalPick
# ──────────────────────────────────────────────────────────────────────────────
def _new_pick_id() -> str:
    return uuid.uuid4().hex[:12]


class FinalPick(_Base):
    pick_id: str = Field(default_factory=_new_pick_id)
    shift: Shift
    rank: int = Field(ge=1, le=config.MAX_DAILY_PICKS)
    match_data: MatchData
    primary_signal: AnalystSignal
    supporting_analysts: list[str] = Field(default_factory=list)
    consensus_std: float = Field(default=0.0, ge=0.0)
    final_units: float = Field(ge=0.0, le=float(config.MAX_UNIT_CAP))
    llm_report: str = ""
    status: PickStatus = "PENDING"
    created_at: datetime = Field(default_factory=utcnow)

    @field_validator("created_at")
    @classmethod
    def _utc_created(cls, v: datetime) -> datetime:
        return to_utc(v)
