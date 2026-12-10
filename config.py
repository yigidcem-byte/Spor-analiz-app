"""
BetQuant AI — config.py
=======================
Pipeline (tek yönlü, döngüsel import YOK):

    config -> schemas -> database -> api_client -> math_engine
           -> analysts/*.py -> engine -> llm_reporter -> app

Bu modül pipeline'ın kökündedir: proje içindeki hiçbir modülü içe aktarmaz.
Tüm strateji sabitleri, API uç noktaları ve model hiperparametreleri burada tutulur.
"""
from __future__ import annotations

import os
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Final, NamedTuple, Optional
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

# ──────────────────────────────────────────────────────────────────────────────
# Yollar
# ──────────────────────────────────────────────────────────────────────────────
BASE_DIR: Final[Path] = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR: Final[Path] = BASE_DIR / "data"
DB_PATH: Final[Path] = Path(os.getenv("BETQUANT_DB_PATH", str(DATA_DIR / "betquant.db")))
DB_BUSY_TIMEOUT_MS: Final[int] = 5000

# ──────────────────────────────────────────────────────────────────────────────
# API anahtarları (.env)
# ──────────────────────────────────────────────────────────────────────────────
THE_ODDS_API_KEY: Final[str] = os.getenv("THE_ODDS_API_KEY", "").strip()
API_SPORTS_KEY: Final[str] = os.getenv("API_SPORTS_KEY", "").strip()
GEMINI_API_KEY: Final[str] = os.getenv("GEMINI_API_KEY", "").strip()

# ──────────────────────────────────────────────────────────────────────────────
# Strateji sabitleri
# ──────────────────────────────────────────────────────────────────────────────
MIN_IDDAA_ODDS: Final[float] = 1.40
MIN_EV_THRESHOLD: Final[float] = 0.03          # kesir: %3 minimum pozitif beklenen değer
MAX_DAILY_PICKS: Final[int] = 2                # Top-2 Sniper limiti (kuşak başına)
KELLY_FRACTION: Final[float] = 0.25            # Çeyrek Kelly (γ)
MAX_UNIT_CAP: Final[int] = 20                  # 1–20 disiplinli birim ölçeği
SINGLE_EVENT_EXPOSURE_CAP: Final[int] = 20     # Aynı maça tüm analistlerin toplam birim sınırı

DAY_SHIFT: Final[tuple[str, str]] = ("09:00", "23:00")     # TSİ / Europe/Istanbul
NIGHT_SHIFT: Final[tuple[str, str]] = ("23:45", "08:45")   # TSİ / Europe/Istanbul
TIMEZONE: Final[ZoneInfo] = ZoneInfo("Europe/Istanbul")

CACHE_TTL_SECONDS: Final[int] = 1800           # 30 dakika

# ──────────────────────────────────────────────────────────────────────────────
# Kasa / birim ölçeği
#   1 birim = kasanın %0.1'i  ->  20 birim (üst sınır) = kasanın %2'si
# ──────────────────────────────────────────────────────────────────────────────
STARTING_BANKROLL_UNITS: Final[float] = 1000.0
UNIT_BANKROLL_FRACTION: Final[float] = 0.001

# ──────────────────────────────────────────────────────────────────────────────
# Piyasa / bookmaker kimlikleri
# ──────────────────────────────────────────────────────────────────────────────
SHARP_BOOKMAKER: Final[str] = "pinnacle"
EXCHANGE_BOOKMAKER: Final[str] = "betfair_ex_eu"
IDDAA_BOOKMAKER: Final[str] = "iddaa_tr"

# TR İddaa verisi yoksa Pinnacle marjsız olasılığına uygulanacak dinamik marj aralığı
TR_MARGIN_MIN: Final[float] = 0.14
TR_MARGIN_MAX: Final[float] = 0.16

# Bora (underdog) bu İddaa oran aralığında otomatik pasif kalır
BORA_PASSIVE_ODDS_RANGE: Final[tuple[float, float]] = (1.40, 1.55)

# ──────────────────────────────────────────────────────────────────────────────
# Matematik motoru hiperparametreleri
# ──────────────────────────────────────────────────────────────────────────────
TIME_DECAY_XI: Final[float] = 0.0025           # φ(t) = exp(-ξ·t), t = gün
HYBRID_NPXG_WEIGHT: Final[float] = 0.75        # λ = 0.75·npxG + 0.25·Goals
HYBRID_GOALS_WEIGHT: Final[float] = 0.25
DIXON_COLES_RHO: Final[float] = -0.08          # düşük skor düzeltme parametresi (ρ)
FOOTBALL_MAX_GOALS: Final[int] = 10            # skor matrisi boyutu (0..10)
MONTE_CARLO_SIMULATIONS: Final[int] = 25_000

SHRINK_MODEL_WEIGHT: Final[float] = 0.70       # P_cal = 0.70·P_model + 0.30·P_pinnacle_devig
SHRINK_MARKET_WEIGHT: Final[float] = 0.30

# Belirsizlik cezalı Kelly: f* = γ·(P·O − 1) / ((O − 1)·(1 + κ·σ²))
# σ = analistlerin olasılık tahminlerinin standart sapması (olasılık birimi, örn. 0.03)
KELLY_UNCERTAINTY_KAPPA: Final[float] = 200.0

BASKETBALL_BASE_SIGMA: Final[float] = 11.5     # lig tabanlı maç skor farkı σ_baz
BASKETBALL_LEAGUE_PACE: Final[float] = 99.0    # σ_maç = σ_baz·√(Pace_maç / Pace_lig)
HOCKEY_OVERDISPERSION: Final[float] = 0.15     # Negatif Binom aşırı yayılım (α)

# Cooldown / Stop-Loss (Hakan)
STOP_LOSS_LOOKBACK_DAYS: Final[int] = 3
STOP_LOSS_UNIT_MULTIPLIER: Final[float] = 0.5

# CLV
CLV_CAPTURE_MINUTES_BEFORE: Final[int] = 2     # düdükten 2 dk önce Pinnacle kapanış oranı

# ──────────────────────────────────────────────────────────────────────────────
# Dış servisler
# ──────────────────────────────────────────────────────────────────────────────
ODDS_API_BASE_URL: Final[str] = "https://api.the-odds-api.com/v4"
ODDS_API_REGIONS: Final[str] = "eu,uk"
ODDS_API_BOOKMAKERS: Final[tuple[str, ...]] = (SHARP_BOOKMAKER, EXCHANGE_BOOKMAKER)
ODDS_API_MARKETS: Final[tuple[str, ...]] = ("h2h", "totals", "spreads")

# The Odds API sport key'leri. Güncel listeyi GET /v4/sports ile doğrulayabilirsin.
ODDS_SPORT_KEYS: Final[dict[str, tuple[str, ...]]] = {
    "football": (
        "soccer_turkey_super_league",
        "soccer_epl",
        "soccer_spain_la_liga",
        "soccer_italy_serie_a",
        "soccer_germany_bundesliga",
        "soccer_france_ligue_one",
        "soccer_uefa_champs_league",
        "soccer_uefa_europa_league",
    ),
    "basketball": ("basketball_nba", "basketball_euroleague"),
    "ice_hockey": ("icehockey_nhl", "icehockey_sweden_hockey_league", "icehockey_liiga"),
}

API_SPORTS_BASE_URLS: Final[dict[str, str]] = {
    "football": "https://v3.football.api-sports.io",
    "basketball": "https://v1.basketball.api-sports.io",
    "ice_hockey": "https://v1.hockey.api-sports.io",
}
API_SPORTS_DAILY_REQUEST_LIMIT: Final[int] = 100   # ücretsiz plan kota koruması

OPEN_METEO_URL: Final[str] = "https://api.open-meteo.com/v1/forecast"

HTTP_TIMEOUT_SECONDS: Final[float] = 15.0
HTTP_MAX_RETRIES: Final[int] = 2

GEMINI_MODEL: Final[str] = "gemini-2.5-flash"
GEMINI_TEMPERATURE: Final[float] = 0.4
GEMINI_MAX_OUTPUT_TOKENS: Final[int] = 1200

# ──────────────────────────────────────────────────────────────────────────────
# Analistler
# ──────────────────────────────────────────────────────────────────────────────
ANALYST_NAMES: Final[tuple[str, ...]] = (
    "Kerem", "Mert", "Cem", "Selim", "Bora", "Kaan", "Hakan",
)


# ──────────────────────────────────────────────────────────────────────────────
# Yardımcılar
# ──────────────────────────────────────────────────────────────────────────────
def ensure_directories() -> None:
    """Veri klasörünü (SQLite dosyası için) oluşturur."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def missing_api_keys() -> list[str]:
    """Tanımlı olmayan API anahtarlarının adlarını döndürür."""
    keys = {
        "THE_ODDS_API_KEY": THE_ODDS_API_KEY,
        "API_SPORTS_KEY": API_SPORTS_KEY,
        "GEMINI_API_KEY": GEMINI_API_KEY,
    }
    return [name for name, value in keys.items() if not value]


class ShiftInfo(NamedTuple):
    """shift: 'DAY' | 'NIGHT' — kuşak boşluğundaysa (23:00-23:45, 08:45-09:00) YAKLAŞAN kuşak.
    shift_date: kuşağın BAŞLADIĞI TSİ takvim günü (ISO). Gece kuşağında 00:00-08:45 arası
                bir önceki günün tarihi döner.
    is_active: şu an kuşağın içinde miyiz?"""
    shift: str
    shift_date: str
    is_active: bool


def _hhmm(value: str) -> time:
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def resolve_shift(now: Optional[datetime] = None) -> ShiftInfo:
    """Verilen anı (varsayılan: şimdi, TSİ) DAY / NIGHT kuşağına eşler.
    Naive datetime TSİ kabul edilir."""
    local = now or datetime.now(TIMEZONE)
    if local.tzinfo is None:
        local = local.replace(tzinfo=TIMEZONE)
    local = local.astimezone(TIMEZONE)

    t = local.time()
    today = local.date()
    day_start, day_end = _hhmm(DAY_SHIFT[0]), _hhmm(DAY_SHIFT[1])
    night_start, night_end = _hhmm(NIGHT_SHIFT[0]), _hhmm(NIGHT_SHIFT[1])

    if day_start <= t < day_end:
        return ShiftInfo("DAY", today.isoformat(), True)
    if t >= night_start:
        return ShiftInfo("NIGHT", today.isoformat(), True)
    if t < night_end:
        return ShiftInfo("NIGHT", (today - timedelta(days=1)).isoformat(), True)
    if day_end <= t < night_start:
        return ShiftInfo("NIGHT", today.isoformat(), False)
    return ShiftInfo("DAY", today.isoformat(), False)
