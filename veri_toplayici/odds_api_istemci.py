import requests
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple
from cekirdek.ayarlar_ve_sabitler import ZamanVeLigYoneticisi, TR_SAAT_DILIMI
from piyasa_mikroyapi.sharp_steam_analiz import PiyasaMikroYapiAnalizoru
from gol_modelleri.dixon_coles_poisson import FutbolGolModeli
from salon_ve_buz.nba_nhl_sim import SalonVeBuzModeli
from monte_carlo.stokastik_motor import StokastikSimulasyonMotoru
from istihbarat_servisi.mac_derin_veri import DerinIstihbaratServisi


ODDS_API_BASE_URL = "https://api.the-odds-api.com/v4"
VARSAYILAN_BOLGELER = "eu,us,uk,au"
VARSAYILAN_MARKETLER = "h2h,totals,spreads"


class KureselVeriToplayici:
    """
    Küresel Bahis Piyasası Veri Toplayıcı ve Kantitatif İşlem Hattı (Pipeline):
    - The Odds API üzerinden aktif ligleri ve çok bölgeli (eu, us, uk, au) oranları çeker
    - Karşılaşmaları TSİ 09:00–23:00 (Gündüz) ve 23:45–08:45 (Gece) kuşaklarına ayırır
    - Her maç için Mikro-Yapı (Sharp/Steam), Dixon-Coles/Gaussian Matematik Modeli,
      25.000 Monte Carlo Simülasyonu ve Takım Derin İstihbaratını tek pakette birleştirir.
    """

    @staticmethod
    def aktif_sporlari_getir(api_key: str) -> Tuple[List[Dict], str]:
        """The Odds API üzerinde o an aktif bülteni bulunan spor ve ligleri listeler."""
        if not api_key or len(api_key.strip()) < 8:
            return [], "Geçersiz veya eksik Odds API anahtarı."

        url = f"{ODDS_API_BASE_URL}/sports"
        try:
            resp = requests.get(url, params={"apiKey": api_key.strip()}, timeout=12)
            if resp.status_code == 401:
                return [], "Odds API anahtarı yetkilendirilemedi (401 Unauthorized)."
            if resp.status_code == 429:
                return [], "Odds API aylık/dakikalık istek kotası doldu (429 Rate Limit)."
            if resp.status_code != 200:
                return [], f"Odds API beklenmeyen yanıt kodu: {resp.status_code}"

            veri = resp.json()
            aktifler = [s for s in veri if s.get("active") and not s.get("has_outrights")]
            return aktifler, ""
        except requests.RequestException as exc:
            return [], f"Ağ bağlantı hatası: {str(exc)}"

    @classmethod
    def hedef_ligleri_belirle(cls, api_key: str, maks_lig_sayisi: int = 12) -> Tuple[List[Dict], str]:
        """
        Aktif ligler arasından kurumsal likiditesi en yüksek öncelikli futbol,
        basketbol ve buz hokeyi liglerini seçer.
        """
        aktif_sporlar, hata = cls.aktif_sporlari_getir(api_key)
        if hata:
            return [], hata

        aktif_harita = {s["key"]: s for s in aktif_sporlar}
        oncelik_listesi = ZamanVeLigYoneticisi.oncelikli_sport_key_listesi()

        secilenler: List[Dict] = []
        eklenen_keyler = set()

        for sk in oncelik_listesi:
            if sk in aktif_harita and sk not in eklenen_keyler:
                secilenler.append({
                    "key": sk,
                    "title": aktif_harita[sk].get("title", sk)
                })
                eklenen_keyler.add(sk)
            if len(secilenler) >= maks_lig_sayisi:
                return secilenler, ""

        # Öncelikli listede olmayan ancak aktif olan majör liglerle tamamla
        izinli_onekler = ("soccer_", "basketball_", "icehockey_")
        for s in aktif_sporlar:
            sk = s.get("key", "")
            if sk not in eklenen_keyler and sk.startswith(izinli_onekler):
                secilenler.append({"key": sk, "title": s.get("title", sk)})
                eklenen_keyler.add(sk)
            if len(secilenler) >= maks_lig_sayisi:
                break

        return secilenler, ""

    @staticmethod
    def tek_lig_oranlarini_cek(api_key: str, sport_key: str) -> List[Dict]:
        """Belirli bir lig için tüm büroların 1X2, Alt/Üst ve Handikap oranlarını çeker."""
        url = f"{ODDS_API_BASE_URL}/sports/{sport_key}/odds"
        params = {
            "apiKey": api_key.strip(),
            "regions": VARSAYILAN_BOLGELER,
            "markets": VARSAYILAN_MARKETLER,
            "oddsFormat": "decimal"
        }
        try:
            resp = requests.get(url, params=params, timeout=14)
            if resp.status_code != 200:
                return []
            return resp.json()
        except requests.RequestException:
            return []

    @staticmethod
    def mac_paketini_isle(
        ham_mac: Dict,
        sport_key: str,
        lig_baslik: str,
        sports_api_key: str = ""
    ) -> Optional[Dict]:
        """
        Tek bir karşılaşmayı zaman kuşağı kontrolünden geçirir ve 4 kantitatif
        katmandan (Mikro-Yapı, Matematik, Monte Carlo, İstihbarat) geçirerek paketler.
        """
        commence_iso = ham_mac.get("commence_time", "")
        if not commence_iso:
            return None

        kusak, saat_etiket, dt_tr = ZamanVeLigYoneticisi.kusak_cozumle(commence_iso)
        if kusak is None:
            return None

        simdi_tr = datetime.now(TR_SAAT_DILIMI)
        # Başlamış maçları veya 32 saatten uzak maçları ele
        if dt_tr < (simdi_tr - timedelta(minutes=10)):
            return None
        if dt_tr > (simdi_tr + timedelta(hours=32)):
            return None

        ev_takim = ham_mac.get("home_team", "").strip()
        dep_takim = ham_mac.get("away_team", "").strip()
        bookmakers = ham_mac.get("bookmakers", [])
        if not ev_takim or not dep_takim or not bookmakers:
            return None

        mikroyapi = PiyasaMikroYapiAnalizoru.tam_mikroyapi_analizi(bookmakers, ev_takim, dep_takim)
        sharp_ms = mikroyapi["sharp_ms"]
        if not sharp_ms:
            return None

        profil = ZamanVeLigYoneticisi.lig_profili_getir(sport_key, lig_baslik)
        brans = profil["brans"]

        derin_veri = DerinIstihbaratServisi.mac_istihbarati_getir(
            sport_key=sport_key,
            ev_takim=ev_takim,
            dep_takim=dep_takim,
            sharp_ms=sharp_ms,
            alt_ust=mikroyapi["alt_ust"],
            sports_api_key=sports_api_key
        )

        if brans == "futbol":
            matematik = FutbolGolModeli.analiz_et(
                sport_key=sport_key,
                sharp_ms=sharp_ms,
                alt_ust=mikroyapi["alt_ust"],
                derin_veri=derin_veri
            )
            simulasyon = StokastikSimulasyonMotoru.futbol_simule_et(
                lam_ev=matematik["ev_xg"],
                lam_dep=matematik["dep_xg"],
                rho=matematik["dixon_coles_rho"]
            )
        elif brans == "buz_hokeyi":
            matematik = SalonVeBuzModeli.analiz_et(
                sport_key=sport_key,
                sharp_ms=sharp_ms,
                alt_ust=mikroyapi["alt_ust"],
                handikap=mikroyapi["handikap"]
            )
            simulasyon = StokastikSimulasyonMotoru.buz_hokeyi_simule_et(
                lam_ev=matematik["ev_xg"],
                lam_dep=matematik["dep_xg"],
                barem=matematik["toplam_barem"]
            )
        else:
            matematik = SalonVeBuzModeli.analiz_et(
                sport_key=sport_key,
                sharp_ms=sharp_ms,
                alt_ust=mikroyapi["alt_ust"],
                handikap=mikroyapi["handikap"]
            )
            simulasyon = StokastikSimulasyonMotoru.basketbol_simule_et(
                ev_beklenen=matematik["ev_xg"],
                dep_beklenen=matematik["dep_xg"],
                std_fark=matematik["standart_sapma"],
                std_toplam=16.2 if "nba" in sport_key.lower() else 13.8,
                barem=matematik["toplam_barem"]
            )

        return {
            "id": ham_mac.get("id", f"{ev_takim}_{dep_takim}_{saat_etiket}"),
            "sport_key": sport_key,
            "brans": brans,
            "lig": profil["ad"],
            "tier": profil["tier"],
            "kusak": kusak,
            "saat_tr": saat_etiket,
            "timestamp": dt_tr.timestamp(),
            "ev": ev_takim,
            "dep": dep_takim,
            "mac": f"{ev_takim} - {dep_takim}",
            "sharp_ms": sharp_ms,
            "retail_ms": mikroyapi["retail_ms"],
            "en_yuksek_ms": mikroyapi["en_yuksek_ms"],
            "alt_ust": mikroyapi["alt_ust"],
            "handikap": mikroyapi["handikap"],
            "buro_sayisi": mikroyapi["buro_sayisi"],
            "sharp_buro_sayisi": mikroyapi["sharp_buro_sayisi"],
            "kasa_marji": mikroyapi["kasa_marji"],
            "steam_endeksi": mikroyapi["steam"],
            "likidite": mikroyapi["likidite"],
            "matematik": matematik,
            "simulasyon": simulasyon,
            "derin_veri": derin_veri
        }

    @classmethod
    def bulteni_tara_ve_dagit(
        cls,
        odds_api_key: str,
        sports_api_key: str = "",
        maks_lig_sayisi: int = 12
    ) -> Dict:
        """
        Tüm hedef ligleri tarar ve işlenmiş karşılaşmaları 'gunduz' (09:00-23:00)
        ve 'gece' (23:45-08:45) havuzlarına ayırarak döndürür.
        """
        ligler, hata = cls.hedef_ligleri_belirle(odds_api_key, maks_lig_sayisi)
        if hata:
            return {
                "gunduz": [],
                "gece": [],
                "taranan_lig_sayisi": 0,
                "hata": hata
            }

        gunduz_havuzu: List[Dict] = []
        gece_havuzu: List[Dict] = []

        for lig in ligler:
            sk = lig["key"]
            baslik = lig["title"]
            ham_maclar = cls.tek_lig_oranlarini_cek(odds_api_key, sk)
            for hm in ham_maclar:
                islenmis = cls.mac_paketini_isle(hm, sk, baslik, sports_api_key)
                if not islenmis:
                    continue
                if islenmis["kusak"] == "gunduz":
                    gunduz_havuzu.append(islenmis)
                elif islenmis["kusak"] == "gece":
                    gece_havuzu.append(islenmis)

        gunduz_havuzu.sort(key=lambda x: (x["tier"], x["timestamp"]))
        gece_havuzu.sort(key=lambda x: (x["tier"], x["timestamp"]))

        return {
            "gunduz": gunduz_havuzu,
            "gece": gece_havuzu,
            "taranan_lig_sayisi": len(ligler),
            "hata": ""
        }

    @staticmethod
    def bulten_ozet_istatistikleri(havuz: Dict) -> Dict:
        """Arayüz üst paneli için havuz özet metriklerini hesaplar."""
        g = havuz.get("gunduz", [])
        n = havuz.get("gece", [])
        tum = g + n
        sharp_mac = sum(1 for m in tum if m.get("steam_endeksi", {}).get("en_yuksek_steam", 0) >= 1.5)
        return {
            "gunduz_sayisi": len(g),
            "gece_sayisi": len(n),
            "toplam_mac": len(tum),
            "sharp_hareketli_mac": sharp_mac,
            "taranan_lig": havuz.get("taranan_lig_sayisi", 0)
        }
