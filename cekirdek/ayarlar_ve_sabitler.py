from datetime import datetime, timezone, timedelta
from typing import Dict, List, Tuple, Optional


TR_SAAT_DILIMI = timezone(timedelta(hours=3))


ZAMAN_KUSAKLARI: Dict[str, Dict] = {
    "gunduz": {
        "kod": "gunduz",
        "baslik": "09:00 – 23:00 TSİ (Gündüz / Akşam Kuşağı)",
        "kisa_ad": "Gündüz & Akşam",
        "baslangic_dakika": 9 * 60,        # 09:00 -> 540
        "bitis_dakika": 23 * 60,           # 23:00 -> 1380
        "gece_yarisi_asar": False,
        "aciklama": "Avrupa ligleri, erken EuroLeague seansları ve gündüz bülteni."
    },
    "gece": {
        "kod": "gece",
        "baslik": "23:45 – 08:45 TSİ (Gece / Sabaha Karşı Kuşağı)",
        "kisa_ad": "Gece & Sabah",
        "baslangic_dakika": 23 * 60 + 45,  # 23:45 -> 1425
        "bitis_dakika": 8 * 60 + 45,       # 08:45 -> 525
        "gece_yarisi_asar": True,
        "aciklama": "NBA, NHL, Güney Amerika ligleri ve Asya/Avustralya sabah seansları."
    }
}


SHARP_BURO_AGIRLIKLARI: Dict[str, float] = {
    "pinnacle": 1.00,
    "betfair_ex_eu": 0.96,
    "matchbook": 0.92,
    "sbobet": 0.89,
    "lowvig": 0.86,
    "betcris": 0.85,
    "bookmaker": 0.83
}


RETAIL_BURO_SETI = {
    "unibet", "bet365", "williamhill", "bwin", "betway", "1xbet",
    "marathonbet", "tipico", "betsson", "nordicbet", "ladbrokes",
    "coral", "paddypower", "draftkings", "fanduel", "betmgm", "caesars"
}


RISK_YONETIM_KURALLARI: Dict[str, float] = {
    "max_mac_sayisi": 3,
    "min_tekil_iddaa_orani": 1.30,
    "max_tekil_iddaa_orani": 4.80,
    "min_pozitif_ev_yuzde": 1.35,
    "max_kelly_kesri": 0.35,
    "kombine_korelasyon_cezasi": 0.65,
    "stake_alt_sinir": 1,
    "stake_ust_sinir": 20
}


LIG_KATMAN_PARAMETRELERI: Dict[str, Dict] = {
    "soccer_uefa_champs_league": {
        "ad": "UEFA Şampiyonlar Ligi",
        "brans": "futbol",
        "tier": 1,
        "tr_marj_carpani": 0.908,
        "varsayilan_tempo": 2.82,
        "ev_avantaji_katsayi": 0.535,
        "dixon_coles_rho": -0.105
    },
    "soccer_epl": {
        "ad": "İngiltere Premier Lig",
        "brans": "futbol",
        "tier": 1,
        "tr_marj_carpani": 0.906,
        "varsayilan_tempo": 2.88,
        "ev_avantaji_katsayi": 0.540,
        "dixon_coles_rho": -0.102
    },
    "soccer_spain_la_liga": {
        "ad": "İspanya La Liga",
        "brans": "futbol",
        "tier": 1,
        "tr_marj_carpani": 0.902,
        "varsayilan_tempo": 2.54,
        "ev_avantaji_katsayi": 0.548,
        "dixon_coles_rho": -0.122
    },
    "soccer_italy_serie_a": {
        "ad": "İtalya Serie A",
        "brans": "futbol",
        "tier": 1,
        "tr_marj_carpani": 0.902,
        "varsayilan_tempo": 2.61,
        "ev_avantaji_katsayi": 0.536,
        "dixon_coles_rho": -0.118
    },
    "soccer_germany_bundesliga": {
        "ad": "Almanya Bundesliga",
        "brans": "futbol",
        "tier": 1,
        "tr_marj_carpani": 0.904,
        "varsayilan_tempo": 3.12,
        "ev_avantaji_katsayi": 0.542,
        "dixon_coles_rho": -0.095
    },
    "soccer_france_ligue_one": {
        "ad": "Fransa Ligue 1",
        "brans": "futbol",
        "tier": 1,
        "tr_marj_carpani": 0.898,
        "varsayilan_tempo": 2.68,
        "ev_avantaji_katsayi": 0.544,
        "dixon_coles_rho": -0.114
    },
    "soccer_turkey_super_league": {
        "ad": "Türkiye Süper Lig",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.895,
        "varsayilan_tempo": 2.76,
        "ev_avantaji_katsayi": 0.556,
        "dixon_coles_rho": -0.110
    },
    "soccer_uefa_europa_league": {
        "ad": "UEFA Avrupa Ligi",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.896,
        "varsayilan_tempo": 2.79,
        "ev_avantaji_katsayi": 0.538,
        "dixon_coles_rho": -0.108
    },
    "soccer_uefa_europa_conference_league": {
        "ad": "UEFA Konferans Ligi",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.888,
        "varsayilan_tempo": 2.74,
        "ev_avantaji_katsayi": 0.545,
        "dixon_coles_rho": -0.112
    },
    "soccer_netherlands_eredivisie": {
        "ad": "Hollanda Eredivisie",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.892,
        "varsayilan_tempo": 3.08,
        "ev_avantaji_katsayi": 0.546,
        "dixon_coles_rho": -0.096
    },
    "soccer_portugal_primeira_liga": {
        "ad": "Portekiz Primeira Liga",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.890,
        "varsayilan_tempo": 2.62,
        "ev_avantaji_katsayi": 0.550,
        "dixon_coles_rho": -0.116
    },
    "soccer_belgium_first_div": {
        "ad": "Belçika Pro League",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.886,
        "varsayilan_tempo": 2.86,
        "ev_avantaji_katsayi": 0.542,
        "dixon_coles_rho": -0.104
    },
    "soccer_scotland_premiership": {
        "ad": "İskoçya Premiership",
        "brans": "futbol",
        "tier": 3,
        "tr_marj_carpani": 0.880,
        "varsayilan_tempo": 2.75,
        "ev_avantaji_katsayi": 0.548,
        "dixon_coles_rho": -0.109
    },
    "soccer_brazil_campeonato": {
        "ad": "Brezilya Serie A",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.888,
        "varsayilan_tempo": 2.44,
        "ev_avantaji_katsayi": 0.562,
        "dixon_coles_rho": -0.125
    },
    "soccer_argentina_primera_division": {
        "ad": "Arjantin Primera División",
        "brans": "futbol",
        "tier": 2,
        "tr_marj_carpani": 0.884,
        "varsayilan_tempo": 2.22,
        "ev_avantaji_katsayi": 0.565,
        "dixon_coles_rho": -0.132
    },
    "soccer_mexico_ligamx": {
        "ad": "Meksika Liga MX",
        "brans": "futbol",
        "tier": 3,
        "tr_marj_carpani": 0.878,
        "varsayilan_tempo": 2.71,
        "ev_avantaji_katsayi": 0.555,
        "dixon_coles_rho": -0.110
    },
    "soccer_japan_j_league": {
        "ad": "Japonya J1 League",
        "brans": "futbol",
        "tier": 3,
        "tr_marj_carpani": 0.878,
        "varsayilan_tempo": 2.58,
        "ev_avantaji_katsayi": 0.530,
        "dixon_coles_rho": -0.115
    },
    "soccer_australia_aleague": {
        "ad": "Avustralya A-League",
        "brans": "futbol",
        "tier": 3,
        "tr_marj_carpani": 0.876,
        "varsayilan_tempo": 3.05,
        "ev_avantaji_katsayi": 0.535,
        "dixon_coles_rho": -0.098
    },
    "basketball_nba": {
        "ad": "NBA",
        "brans": "basketbol",
        "tier": 1,
        "tr_marj_carpani": 0.912,
        "varsayilan_tempo": 226.5,
        "ev_avantaji_katsayi": 0.555,
        "dixon_coles_rho": 0.0
    },
    "basketball_euroleague": {
        "ad": "Turkish Airlines EuroLeague",
        "brans": "basketbol",
        "tier": 1,
        "tr_marj_carpani": 0.904,
        "varsayilan_tempo": 163.5,
        "ev_avantaji_katsayi": 0.575,
        "dixon_coles_rho": 0.0
    },
    "basketball_eurocup": {
        "ad": "BKT EuroCup",
        "brans": "basketbol",
        "tier": 2,
        "tr_marj_carpani": 0.892,
        "varsayilan_tempo": 165.0,
        "ev_avantaji_katsayi": 0.568,
        "dixon_coles_rho": 0.0
    },
    "icehockey_nhl": {
        "ad": "NHL Buz Hokeyi",
        "brans": "buz_hokeyi",
        "tier": 1,
        "tr_marj_carpani": 0.898,
        "varsayilan_tempo": 6.10,
        "ev_avantaji_katsayi": 0.542,
        "dixon_coles_rho": -0.060
    },
    "icehockey_sweden_hockey_league": {
        "ad": "İsveç SHL",
        "brans": "buz_hokeyi",
        "tier": 2,
        "tr_marj_carpani": 0.885,
        "varsayilan_tempo": 5.35,
        "ev_avantaji_katsayi": 0.548,
        "dixon_coles_rho": -0.065
    }
}


class ZamanVeLigYoneticisi:
    """Zaman kuşağı yönlendirmesi ve lig katman parametrelerini yönetir."""

    @staticmethod
    def kusak_cozumle(commence_time_iso: str) -> Tuple[Optional[str], str, datetime]:
        dt_utc = datetime.fromisoformat(commence_time_iso.replace("Z", "+00:00"))
        dt_tr = dt_utc.astimezone(TR_SAAT_DILIMI)
        dakika = dt_tr.hour * 60 + dt_tr.minute
        saat_etiket = dt_tr.strftime("%d.%m %H:%M")

        gunduz_cfg = ZAMAN_KUSAKLARI["gunduz"]
        if gunduz_cfg["baslangic_dakika"] <= dakika <= gunduz_cfg["bitis_dakika"]:
            return "gunduz", saat_etiket, dt_tr

        gece_cfg = ZAMAN_KUSAKLARI["gece"]
        if dakika >= gece_cfg["baslangic_dakika"] or dakika <= gece_cfg["bitis_dakika"]:
            return "gece", saat_etiket, dt_tr

        return None, saat_etiket, dt_tr

    @staticmethod
    def lig_profili_getir(sport_key: str, varsayilan_baslik: str = "") -> Dict:
        if sport_key in LIG_KATMAN_PARAMETRELERI:
            return dict(LIG_KATMAN_PARAMETRELERI[sport_key])

        sk = sport_key.lower()
        if "basketball" in sk:
            brans, tempo, marj = "basketbol", 168.0, 0.888
        elif "icehockey" in sk:
            brans, tempo, marj = "buz_hokeyi", 5.5, 0.880
        elif "tennis" in sk:
            brans, tempo, marj = "tenis", 22.5, 0.885
        else:
            brans, tempo, marj = "futbol", 2.65, 0.882

        return {
            "ad": varsayilan_baslik or sport_key,
            "brans": brans,
            "tier": 3,
            "tr_marj_carpani": marj,
            "varsayilan_tempo": tempo,
            "ev_avantaji_katsayi": 0.542,
            "dixon_coles_rho": -0.110
        }

    @staticmethod
    def oncelikli_sport_key_listesi() -> List[str]:
        return list(LIG_KATMAN_PARAMETRELERI.keys())

    @staticmethod
    def aktif_kusak_bilgisi_ver(su_an_tr: Optional[datetime] = None) -> str:
        simdi = su_an_tr or datetime.now(TR_SAAT_DILIMI)
        dakika = simdi.hour * 60 + simdi.minute
        if 540 <= dakika <= 1380:
            return "Şu an aktif pencere: Gündüz / Akşam Kuşağı (09:00 – 23:00 TSİ)"
        if dakika >= 1425 or dakika <= 525:
            return "Şu an aktif pencere: Gece / Sabaha Karşı Kuşağı (23:45 – 08:45 TSİ)"
        return "Şu an kuşak geçiş tamponunda (23:01 – 23:44 TSİ)"
