import numpy as np
from typing import Dict, List, Tuple
from cekirdek.ayarlar_ve_sabitler import SHARP_BURO_AGIRLIKLARI, RETAIL_BURO_SETI
from olasilik_motoru.devig_ve_piyasa import PiyasaOlasilikMotoru


class PiyasaMikroYapiAnalizoru:
    """
    Küresel Bahis Piyasası Mikro-Yapı ve Akıllı Para (Sharp Steam) Analizörü:
    - Pinnacle, Betfair Exchange, Matchbook, SBObet gibi keskin büroları ağırlıklı ayırır
    - Perakende (soft/retail) bürolarla keskin bürolar arasındaki örtük olasılık farkını ölçer
    - Reverse Line Movement (RLM) ve CLV (Closing Line Value) avantajını puanlar
    - Likidite, büro dağılım standart sapması ve piyasa verimliliği skoru üretir
    """

    @classmethod
    def buro_oranlarini_ayristir(cls, bookmakers: List[Dict], ev: str, dep: str) -> Dict:
        """
        Gelen büro listesini Sharp (keskin) ve Retail (perakende) olarak ikiye ayırır;
        ağırlıklı keskin konsensüs oranlarını, en yüksek piyasa oranlarını ve alt/üst
        ile handikap baremlerini çıkarır.
        """
        sharp_agirlikli_pay: Dict[str, float] = {"MS 1": 0.0, "MS 0": 0.0, "MS 2": 0.0}
        sharp_agirlik_toplam: Dict[str, float] = {"MS 1": 0.0, "MS 0": 0.0, "MS 2": 0.0}
        sharp_ham_list: Dict[str, List[float]] = {"MS 1": [], "MS 0": [], "MS 2": []}
        retail_ham_list: Dict[str, List[float]] = {"MS 1": [], "MS 0": [], "MS 2": []}
        tum_ms_matris: List[List[float]] = []

        alt_ust: Dict[str, float] = {}
        handikap: Dict[str, float] = {}
        sharp_buro_adlari: List[str] = []

        for bm in bookmakers:
            bm_key = str(bm.get("key", "")).lower()
            bm_title = str(bm.get("title", bm_key))
            sharp_agirlik = SHARP_BURO_AGIRLIKLARI.get(bm_key, 0.0)
            sharp_mi = sharp_agirlik > 0.0

            if sharp_mi:
                sharp_buro_adlari.append(bm_title)

            for mkt in bm.get("markets", []):
                m_key = mkt.get("key")
                if m_key == "h2h":
                    gecici_ms = {}
                    for o in mkt.get("outcomes", []):
                        isim = o.get("name", "")
                        fiyat = float(o.get("price", 0.0))
                        if fiyat <= 1.01:
                            continue

                        taraf = "MS 1" if isim == ev else ("MS 2" if isim == dep else "MS 0")
                        gecici_ms[taraf] = fiyat

                        if sharp_mi:
                            sharp_agirlikli_pay[taraf] += fiyat * sharp_agirlik
                            sharp_agirlik_toplam[taraf] += sharp_agirlik
                            sharp_ham_list[taraf].append(fiyat)
                        else:
                            retail_ham_list[taraf].append(fiyat)

                    if "MS 1" in gecici_ms and "MS 2" in gecici_ms:
                        if "MS 0" in gecici_ms:
                            tum_ms_matris.append([gecici_ms["MS 1"], gecici_ms["MS 0"], gecici_ms["MS 2"]])
                        else:
                            tum_ms_matris.append([gecici_ms["MS 1"], gecici_ms["MS 2"]])

                elif m_key == "totals":
                    for o in mkt.get("outcomes", []):
                        yon = "Üst" if str(o.get("name", "")).lower() == "over" else "Alt"
                        nokta = o.get("point", "")
                        fiyat = float(o.get("price", 0.0))
                        if fiyat <= 1.01:
                            continue
                        etiket = f"{nokta} {yon}".strip()
                        if etiket not in alt_ust or sharp_mi:
                            alt_ust[etiket] = fiyat

                elif m_key == "spreads":
                    for o in mkt.get("outcomes", []):
                        taraf = "Ev" if o.get("name") == ev else "Dep"
                        nokta = o.get("point", "")
                        fiyat = float(o.get("price", 0.0))
                        if fiyat <= 1.01:
                            continue
                        etiket = f"{taraf} ({nokta})"
                        if etiket not in handikap or sharp_mi:
                            handikap[etiket] = fiyat

        sharp_ms: Dict[str, float] = {}
        retail_ms: Dict[str, float] = {}
        en_yuksek_ms: Dict[str, float] = {}

        for taraf in ["MS 1", "MS 0", "MS 2"]:
            if sharp_agirlik_toplam[taraf] > 0:
                sharp_ms[taraf] = round(sharp_agirlikli_pay[taraf] / sharp_agirlik_toplam[taraf], 3)
            if retail_ham_list[taraf]:
                retail_ms[taraf] = round(float(np.mean(retail_ham_list[taraf])), 3)

            tum_fiyatlar = sharp_ham_list[taraf] + retail_ham_list[taraf]
            if tum_fiyatlar:
                en_yuksek_ms[taraf] = round(max(tum_fiyatlar), 3)

        if not sharp_ms and retail_ms:
            sharp_ms = dict(retail_ms)
        if not retail_ms and sharp_ms:
            retail_ms = dict(sharp_ms)

        vektor_ozet = PiyasaOlasilikMotoru.vektorel_oran_matrisi_ozeti(tum_ms_matris)

        return {
            "sharp_ms": sharp_ms,
            "retail_ms": retail_ms,
            "en_yuksek_ms": en_yuksek_ms,
            "alt_ust": alt_ust,
            "handikap": handikap,
            "buro_sayisi": len(bookmakers),
            "sharp_buro_sayisi": len(sharp_buro_adlari),
            "sharp_burolar": sharp_buro_adlari,
            "oran_std_sapma": vektor_ozet["std_sapma"]
        }

    @staticmethod
    def steam_ve_clv_hesapla(sharp_ms: Dict[str, float], retail_ms: Dict[str, float]) -> Dict:
        """
        Keskin bürolar ile perakende bürolar arasındaki örtük olasılık farkını (Steam)
        ölçer ve akıllı para yönünü tespit eder.
        """
        steam_yuzdeler: Dict[str, float] = {}
        en_guclu_taraf = None
        en_yuksek_steam = 0.0

        for taraf in ["MS 1", "MS 0", "MS 2"]:
            s_o = sharp_ms.get(taraf)
            r_o = retail_ms.get(taraf)
            if s_o and r_o and s_o > 1.01 and r_o > 1.01:
                p_sharp = 1.0 / s_o
                p_retail = 1.0 / r_o
                fark = round((p_sharp - p_retail) * 100.0, 2)
                steam_yuzdeler[taraf] = fark
                if fark > en_yuksek_steam:
                    en_yuksek_steam = fark
                    en_guclu_taraf = taraf
            else:
                steam_yuzdeler[taraf] = 0.0

        if en_yuksek_steam >= 2.8:
            siddet = "AGRESİF SHARP KIRILMASI"
        elif en_yuksek_steam >= 1.6:
            siddet = "GÜÇLÜ AKILLI PARA BASKISI"
        elif en_yuksek_steam >= 0.8:
            siddet = "ILIMLI SHARP EĞİLİMİ"
        else:
            siddet = "DENGELİ / YATAY PİYASA"

        tahmini_clv = round(max(0.0, en_yuksek_steam * 1.15), 2)

        return {
            "steam_yuzdeler": steam_yuzdeler,
            "en_guclu_taraf": en_guclu_taraf,
            "en_yuksek_steam": en_yuksek_steam,
            "siddet_etiketi": siddet,
            "tahmini_clv_yuzde": tahmini_clv
        }

    @staticmethod
    def likidite_ve_kalite_skoru(
        buro_sayisi: int,
        sharp_buro_sayisi: int,
        kasa_marji: float,
        oran_std_sapma: List[float]
    ) -> Dict:
        """
        Maçın fiyatlama kalitesini ve manipülasyon/tuzak riskini 0-100 arasında puanlar.
        """
        buro_puan = min(40.0, buro_sayisi * 2.2)
        sharp_puan = min(30.0, sharp_buro_sayisi * 10.0)
        marj_ceza = max(0.0, (kasa_marji - 2.5) * 3.5)
        ort_std = float(np.mean(oran_std_sapma)) if oran_std_sapma else 0.08
        dagilim_ceza = min(15.0, ort_std * 45.0)

        toplam_skor = round(max(10.0, min(100.0, 30.0 + buro_puan + sharp_puan - marj_ceza - dagilim_ceza)), 1)

        if toplam_skor >= 78.0:
            kalite = "A+ KURUMSAL LİKİDİTE"
        elif toplam_skor >= 60.0:
            kalite = "B+ STANDART PİYASA"
        else:
            kalite = "C DÜŞÜK LİKİDİTE / DİKKAT"

        return {
            "likidite_skoru": toplam_skor,
            "kalite_etiketi": kalite,
            "buro_uyumsuzluk_std": round(ort_std, 4)
        }

    @classmethod
    def tam_mikroyapi_analizi(cls, bookmakers: List[Dict], ev: str, dep: str) -> Dict:
        """Tüm mikro-yapı katmanlarını tek pakette birleştirir."""
        ayristirma = cls.buro_oranlarini_ayristir(bookmakers, ev, dep)
        sharp_ms = ayristirma["sharp_ms"]
        retail_ms = ayristirma["retail_ms"]

        marj = PiyasaOlasilikMotoru.kasa_marji_yuzde(list(sharp_ms.values())) if sharp_ms else 5.0
        steam = cls.steam_ve_clv_hesapla(sharp_ms, retail_ms)
        likidite = cls.likidite_ve_kalite_skoru(
            ayristirma["buro_sayisi"],
            ayristirma["sharp_buro_sayisi"],
            marj,
            ayristirma["oran_std_sapma"]
        )

        return {
            "sharp_ms": sharp_ms,
            "retail_ms": retail_ms,
            "en_yuksek_ms": ayristirma["en_yuksek_ms"],
            "alt_ust": ayristirma["alt_ust"],
            "handikap": ayristirma["handikap"],
            "buro_sayisi": ayristirma["buro_sayisi"],
            "sharp_buro_sayisi": ayristirma["sharp_buro_sayisi"],
            "sharp_burolar": ayristirma["sharp_burolar"],
            "kasa_marji": marj,
            "steam": steam,
            "likidite": likidite
        }
