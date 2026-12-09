import math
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

    @staticmethod
    def _gecerli_oran(deger) -> float:
        """Gelen oran değerini güvenli şekilde float tipine çevirir ve doğrular."""
        try:
            fiyat = float(deger)
            if math.isnan(fiyat) or math.isinf(fiyat) or fiyat <= 1.01:
                return 0.0
            return fiyat
        except (TypeError, ValueError):
            return 0.0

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
                    gecici_ms: Dict[str, float] = {}
                    for o in mkt.get("outcomes", []):
                        isim = str(o.get("name", ""))
                        fiyat = cls._gecerli_oran(o.get("price", 0.0))
                        if fiyat <= 0.0:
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
                            tum_ms_matris.append([
                                float(gecici_ms["MS 1"]),
                                float(gecici_ms["MS 0"]),
                                float(gecici_ms["MS 2"])
                            ])
                        else:
                            tum_ms_matris.append([
                                float(gecici_ms["MS 1"]),
                                float(gecici_ms["MS 2"])
                            ])

                elif m_key == "totals":
                    for o in mkt.get("outcomes", []):
                        yon = "Üst" if str(o.get("name", "")).lower() == "over" else "Alt"
                        nokta = o.get("point", "")
                        fiyat = cls._gecerli_oran(o.get("price", 0.0))
                        if fiyat <= 0.0:
                            continue
                        etiket = f"{nokta} {yon}".strip()
                        if etiket not in alt_ust or sharp_mi:
                            alt_ust[etiket] = fiyat

                elif m_key == "spreads":
                    for o in mkt.get("outcomes", []):
                        taraf = "Ev" if o.get("name") == ev else "Dep"
                        nokta = o.get("point", "")
                        fiyat = cls._gecerli_oran(o.get("price", 0.0))
                        if fiyat <= 0.0:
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

        # Farklı kolon sayısına (2-way vs 3-way) sahip satırları homojenleştir
        if tum_ms_matris:
            hedef_kolon = max(len(satir) for satir in tum_ms_matris)
            tum_ms_matris = [satir for satir in tum_ms_matris if len(satir) == hedef_kolon]

        try:
            vektor_ozet = PiyasaOlasilikMotoru.vektorel_oran_matrisi_ozeti(tum_ms_matris)
        except Exception:
            vektor_ozet = {"std_sapma": [0.05]}

        return {
            "sharp_ms": sharp_ms,
            "retail_ms": retail_ms,
            "en_yuksek_ms": en_yuksek_ms,
            "alt_ust": alt_ust,
            "handikap": handikap,
            "buro_sayisi": len(bookmakers),
            "sharp_buro_sayisi": len(sharp_buro_adlari),
            "sharp_burolar": sharp_buro_adlari,
            "oran_std_sapma": vektor_ozet.get("std_sapma", [0.05])
        }

    @staticmethod
    def
