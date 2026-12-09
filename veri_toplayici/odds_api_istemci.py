import requests
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from cekirdek.ayarlar_ve_sabitler import (
    TR_SAAT_DILIMI,
    LIG_KATALOGU,
    ZamanVeLigYoneticisi
)
from piyasa_mikroyapi.sharp_steam_analiz import PiyasaMikroYapiAnalizoru
from olasilik_motoru.devig_ve_piyasa import PiyasaOlasilikMotoru
from gol_modelleri.dixon_coles_poisson import DixonColesPoissonMotoru
from salon_ve_buz.nba_nhl_sim import SalonVeBuzSimulasyonMotoru
from monte_carlo.stokastik_motor import StokastikSimulasyonMotoru
from istihbarat_servisi.mac_derin_veri import MacIstihbaratServisi


class KureselVeriToplayici:
    """
    Küresel Bahis Bülteni Toplayıcı & 12 Saatlik Zaman Penceresi Motoru:
    - Sadece şu andan itibaren önümüzdeki 12 saat içinde başlayacak maçları çeker
    - The Odds API üzerinden h2h, totals ve spreads marketlerini tek istekte alır
    - Mikroyapı, Devig, Dixon-Coles/Gaussian ve 25K Monte Carlo paketini birleştirir
    - Maç başlangıç saatine göre Gündüz (09:00-23:00) ve Gece (23:45-08:45) havuzuna böler
    """

    BASE_URL = "https://api.the-odds-api.com/v4/sports"
    TARAMA_PENCERE_SAAT = 12.0

    @staticmethod
    def _iso_zamani_coz(commence_time_str: str) -> Optional[datetime]:
        """ISO-8601 UTC zaman damgasını Türkiye saat dilimine (UTC+3) çevirir."""
        if not commence_time_str:
            return None
        try:
            temiz = commence_time_str.replace("Z", "+00:00")
            dt_utc = datetime.fromisoformat(temiz)
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
            return dt_utc.astimezone(TR_SAAT_DILIMI)
        except Exception:
            return None

    @staticmethod
    def _kusak_belirle(dt_tr: datetime) -> str:
        """
        Maçın Türkiye başlangıç saatine göre Gündüz (09:00-23:00) veya
        Gece (23:45-08:45) kuşağını belirler. Ara geçiş saatlerini en yakın
        aktif bülten penceresine atar.
        """
        dakika_toplam = dt_tr.hour * 60 + dt_tr.minute
        if 540 <= dakika_toplam <= 1380:  # 09:00 - 23:00 TSİ
            return "gunduz"
        if dakika_toplam >= 1425 or dakika_toplam <= 525:  # 23:45 - 08:45 TSİ
            return "gece"
        if 1380 < dakika_toplam < 1425:  # 23:01 - 23:44 arası gece bültenine aktarılır
            return "gece"
        return "gunduz"  # 08:46 - 08:59 arası sabah açılışına aktarılır

    @classmethod
    def _tek_lig_cek(
        cls,
        odds_api_key: str,
        sport_key: str,
        simdi_tr: datetime,
        bitis_tr: datetime
    ) -> Dict:
        """Tek bir lig için önümüzdeki 12 saatteki maçları API'den çeker."""
        url = f"{cls.BASE_URL}/{sport_key}/odds"
        params = {
            "apiKey": odds_api_key.strip(),
            "regions": "eu,uk,us",
            "markets": "h2h,totals,spreads",
            "oddsFormat": "decimal",
            "commenceTimeFrom": simdi_tr.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "commenceTimeTo": bitis_tr.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        }

        try:
            resp = requests.get(url, params=params, timeout=12)
        except requests.RequestException as exc:
            return {"maclar": [], "kritik_hata": f"Ağ bağlantı hatası: {exc}", "kalan_kota": None}

        kalan_kota = resp.headers.get("x-requests-remaining")

        if resp.status_code == 401:
            return {
                "maclar": [],
                "kritik_hata": "The Odds API anahtarı geçersiz veya yetkisiz (HTTP 401).",
                "kalan_kota": kalan_kota
            }
        if resp.status_code == 429:
            return {
                "maclar": [],
                "kritik_hata": "The Odds API aylık/dakikalık istek kotası doldu (HTTP 429).",
                "kalan_kota": kalan_kota
            }
        if resp.status_code in (404, 422):
            # Sezon dışı veya o an bülteni kapalı lig sessizce atlanır
            return {"maclar": [], "kritik_hata": "", "kalan_kota": kalan_kota}
        if resp.status_code != 200:
            return {"maclar": [], "kritik_hata": "", "kalan_kota": kalan_kota}

        try:
            ham_liste = resp.json()
        except ValueError:
            return {"maclar": [], "kritik_hata": "", "kalan_kota": kalan_kota}

        if not isinstance(ham_liste, list):
            return {"maclar": [], "kritik_hata": "", "kalan_kota": kalan_kota}

        # İkinci güvenlik katmanı: sadece [simdi_tr, simdi_tr + 12 saat] aralığını tut
        filtreli_maclar: List[Dict] = []
        for item in ham_liste:
            dt_tr = cls._iso_zamani_coz(item.get("commence_time", ""))
            if not dt_tr:
                continue
            fark_saniye = (dt_tr - simdi_tr).total_seconds()
            if -300 <= fark_saniye <= (cls.TARAMA_PENCERE_SAAT * 3600.0):
                item["_dt_tr"] = dt_tr
                filtreli_maclar.append(item)

        return {
            "maclar": filtreli_maclar,
            "kritik_hata": "",
            "kalan_kota": kalan_kota
        }

    @classmethod
    def mac_paketini_isle(
        cls,
        ham_mac: Dict,
        sport_key: str,
        sports_api_key: str,
        lig_baslik: str
    ) -> Optional[Dict]:
        """Ham API maç verisini 15 modüllü kantitatif analiz nesnesine dönüştürür."""
        ev = str(ham_mac.get("home_team", "")).strip()
        dep = str(ham_mac.get("away_team", "")).strip()
        bookmakers = ham_mac.get("bookmakers", [])
        dt_tr: datetime = ham_mac.get("_dt_tr") or datetime.now(TR_SAAT_DILIMI)

        if not ev or not dep or not bookmakers:
            return None

        profil = ZamanVeLigYoneticisi.lig_profili_getir(sport_key)
        brans = profil["brans"]
        tier = int(profil.get("tier", 2))

        mikroyapi = PiyasaMikroYapiAnalizoru.tam_mikroyapi_analizi(bookmakers, ev, dep)
        sharp_ms = mikroyapi.get("sharp_ms", {})
        if not sharp_ms:
            return None

        if brans == "futbol":
            oran_sirali = [
                sharp_ms.get("MS 1", 2.40),
                sharp_ms.get("MS 0", 3.30),
                sharp_ms.get("MS 2", 2.90)
            ]
        else:
            oran_sirali = [
                sharp_ms.get("MS 1", 1.90),
                sharp_ms.get("MS 2", 1.90)
            ]

        hibrit = PiyasaOlasilikMotoru.hibrit_konsensus_olasilik(oran_sirali, tier=tier)
        konsensus = hibrit["konsensus_olasiliklar"]

        if brans == "futbol":
            p_ms1, p_ms0, p_ms2 = konsensus[0], konsensus[1], konsensus[2]
            matematik = DixonColesPoissonMotoru.futbol_mac_analizi(
                p_ms1=p_ms1,
                p_ms0=p_ms0,
                p_ms2=p_ms2,
                alt_ust_oranlar=mikroyapi.get("alt_ust", {}),
                handikap_oranlar=mikroyapi.get("handikap", {}),
                entropi=hibrit["entropi_skoru"],
                shin_z=hibrit["shin_z_endeksi"]
            )
            simulasyon = StokastikSimulasyonMotoru.futbol_monte_carlo_25k(
                ev_xg=matematik["ev_xg"],
                dep_xg=matematik["dep_xg"],
                rho=matematik.get("rho", -0.11)
            )
        else:
            p_ms1, p_ms2 = konsensus[0], konsensus[1]
            matematik = SalonVeBuzSimulasyonMotoru.salon_ve_buz_analizi(
                brans=brans,
                p_ms1=p_ms1,
                p_ms2=p_ms2,
                alt_ust_oranlar=mikroyapi.get("alt_ust", {}),
                handikap_oranlar=mikroyapi.get("handikap", {}),
                entropi=hibrit["entropi_skoru"],
                shin_z=hibrit["shin_z_endeksi"]
            )
            simulasyon = StokastikSimulasyonMotoru.gaussian_monte_carlo_25k(
                beklenen_fark=matematik.get("beklenen_sayi_farki", 0.0),
                toplam_projeksiyon=matematik.get("toplam_xg", 215.0),
                std_sapma=matematik.get("standart_sapma", 11.5),
                barem=matematik.get("toplam_barem", 215.0)
            )

        derin_veri = MacIstihbaratServisi.mac_istihbarati_getir(
            ev_takim=ev,
            dep_takim=dep,
            brans=brans,
            sport_key=sport_key,
            sports_api_key=sports_api_key
        )

        kusak = cls._kusak_belirle(dt_tr)

        return {
            "id": ham_mac.get("id", f"{ev}_{dep}"),
            "sport_key": sport_key,
            "brans": brans,
            "lig": lig_baslik,
            "ev": ev,
            "dep": dep,
            "mac": f"{ev} - {dep}",
            "saat_tr": dt_tr.strftime("%H:%M"),
            "tarih_saat_tr": dt_tr.strftime("%d.%m %H:%M"),
            "kusak": kusak,
            "sharp_ms": mikroyapi["sharp_ms"],
            "retail_ms": mikroyapi["retail_ms"],
            "en_yuksek_ms": mikroyapi["en_yuksek_ms"],
            "alt_ust": mikroyapi["alt_ust"],
            "handikap": mikroyapi["handikap"],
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
        Öncelikli ligleri tarar, yalnızca önümüzdeki 12 saat içinde başlayacak
        karşılaşmaları işler ve Gündüz / Gece havuzlarına dağıtır.
        """
        simdi_tr = datetime.now(TR_SAAT_DILIMI)
        bitis_tr = simdi_tr + timedelta(hours=cls.TARAMA_PENCERE_SAAT)

        secili_ligler = LIG_KATALOGU[: int(maks_lig_sayisi)]
        gunduz_havuz: List[Dict] = []
        gece_havuz: List[Dict] = []
        taranan_lig = 0
        kalan_kota_son = None

        for lig_bilgi in secili_ligler:
            sk = lig_bilgi["sport_key"]
            baslik = lig_bilgi["baslik"]
            taranan_lig += 1

            sonuc = cls._tek_lig_cek(
                odds_api_key=odds_api_key,
                sport_key=sk,
                simdi_tr=simdi_tr,
                bitis_tr=bitis_tr
            )

            if sonuc.get("kalan_kota") is not None:
                kalan_kota_son = sonuc["kalan_kota"]

            if sonuc.get("kritik_hata"):
                return {
                    "gunduz": [],
                    "gece": [],
                    "taranan_lig_sayisi": taranan_lig,
                    "hata": sonuc["kritik_hata"],
                    "kalan_kota": kalan_kota_son
                }

            for ham_mac in sonuc.get("maclar", []):
                islenmis = cls.mac_paketini_isle(
                    ham_mac=ham_mac,
                    sport_key=sk,
                    sports_api_key=sports_api_key,
                    lig_baslik=baslik
                )
                if not islenmis:
                    continue

                if islenmis["kusak"] == "gece":
                    gece_havuz.append(islenmis)
                else:
                    gunduz_havuz.append(islenmis)

        gunduz_havuz.sort(key=lambda x: x["saat_tr"])
        gece_havuz.sort(key=lambda x: x["saat_tr"])

        return {
            "gunduz": gunduz_havuz,
            "gece": gece_havuz,
            "taranan_lig_sayisi": taranan_lig,
            "hata": "",
            "kalan_kota": kalan_kota_son
        }

    @staticmethod
    def bulten_ozet_istatistikleri(havuz: Dict) -> Dict:
        """Üst kontrol paneli KPI kartları için özet sayaçları döndürür."""
        gunduz = havuz.get("gunduz", [])
        gece = havuz.get("gece", [])
        tum = gunduz + gece

        sharp_sayac = sum(
            1 for m in tum
            if float(m.get("steam_endeksi", {}).get("en_yuksek_steam", 0.0)) >= 0.95
        )

        return {
            "gunduz_sayisi": len(gunduz),
            "gece_sayisi": len(gece),
            "toplam_mac": len(tum),
            "sharp_hareketli": sharp_sayac,
            "taranan_lig": int(havuz.get("taranan_lig_sayisi", 0))
        }
