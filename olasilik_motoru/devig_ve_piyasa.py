import math
import numpy as np
from typing import Dict, List, Tuple
from cekirdek.ayarlar_ve_sabitler import ZamanVeLigYoneticisi


class PiyasaOlasilikMotoru:
    """
    Kurumsal seviye piyasa olasılık ayrıştırma (Devigging) ve mikro-yapı motoru:
    - Multiplicative Devig (Standart oransal ayrıştırma)
    - Additive Devig (Eşit marj dağıtımı)
    - Power Devig (Favorite-Longshot Bias düzeltmeli üstel çözüm)
    - Shin Devig (Hyun Song Shin içeriden bilgi/keskin para z-endeksi modeli)
    - Shannon Entropi Belirsizlik Endeksi ve TR İddaa Oran Kalibrasyonu
    """

    @staticmethod
    def kasa_marji_yuzde(oranlar: List[float]) -> float:
        gecerli = [float(o) for o in oranlar if o and float(o) > 1.01]
        if len(gecerli) != len(oranlar) or not gecerli:
            return 0.0
        overround = sum(1.0 / o for o in gecerli) - 1.0
        return round(max(0.0, overround * 100.0), 3)

    @staticmethod
    def carpimsal_devig(oranlar: List[float]) -> List[float]:
        gecerli = [float(o) for o in oranlar if o and float(o) > 1.01]
        if len(gecerli) != len(oranlar) or not gecerli:
            return [round(1.0 / max(1, len(oranlar)), 5) for _ in oranlar]
        inv = [1.0 / o for o in gecerli]
        toplam = sum(inv)
        return [round(p / toplam, 5) for p in inv]

    @staticmethod
    def toplamsal_devig(oranlar: List[float]) -> List[float]:
        gecerli = [float(o) for o in oranlar if o and float(o) > 1.01]
        n = len(gecerli)
        if n != len(oranlar) or n == 0:
            return [round(1.0 / max(1, len(oranlar)), 5) for _ in oranlar]
        inv = [1.0 / o for o in gecerli]
        fazla_marj = (sum(inv) - 1.0) / n
        ham = [max(0.005, p - fazla_marj) for p in inv]
        norm = sum(ham)
        return [round(p / norm, 5) for p in ham]

    @staticmethod
    def power_devig(oranlar: List[float]) -> List[float]:
        """
        Favori-sürpriz yanlılığını düzelten Power Method:
        sum((1 / o_i)^k) = 1 denklemini ikiye bölme (bisection) ile çözer.
        """
        gecerli = [float(o) for o in oranlar if o and float(o) > 1.01]
        if len(gecerli) != len(oranlar) or not gecerli:
            return [round(1.0 / max(1, len(oranlar)), 5) for _ in oranlar]

        if sum(1.0 / o for o in gecerli) <= 1.0001:
            inv = [1.0 / o for o in gecerli]
            s = sum(inv)
            return [round(p / s, 5) for p in inv]

        alt_k, ust_k = 0.25, 3.00
        for _ in range(50):
            orta_k = (alt_k + ust_k) * 0.5
            toplam = sum(math.pow(1.0 / o, orta_k) for o in gecerli)
            if toplam > 1.0:
                alt_k = orta_k
            else:
                ust_k = orta_k

        son_k = (alt_k + ust_k) * 0.5
        ham = [math.pow(1.0 / o, son_k) for o in gecerli]
        norm = sum(ham)
        return [round(p / norm, 5) for p in ham]

    @classmethod
    def shin_devig(cls, oranlar: List[float]) -> Tuple[List[float], float]:
        """
        Hyun Song Shin (1991, 1993) modeli:
        Büro marjının içindeki keskin/içeriden bilgi (insider) oranını 'z' parametresi
        olarak tahmin eder ve gerçek olasılıkları bu yanlılıktan arındırır.
        """
        gecerli = [float(o) for o in oranlar if o and float(o) > 1.01]
        n = len(gecerli)
        if n != len(oranlar) or n < 2:
            return cls.power_devig(oranlar), 0.0

        inv = [1.0 / o for o in gecerli]
        s_inv = sum(inv)
        if s_inv <= 1.0005:
            return [round(p / s_inv, 5) for p in inv], 0.0

        def _shin_olasiliklar(z_val: float) -> List[float]:
            sonuc = []
            for pi in inv:
                ic = (z_val ** 2) + 4.0 * (1.0 - z_val) * ((pi ** 2) / s_inv)
                pay = math.sqrt(max(0.0, ic)) - z_val
                payda = 2.0 * (1.0 - z_val)
                sonuc.append(max(1e-6, pay / max(1e-6, payda)))
            return sonuc

        alt_z, ust_z = 0.0, 0.45
        for _ in range(45):
            orta_z = (alt_z + ust_z) * 0.5
            toplam_p = sum(_shin_olasiliklar(orta_z))
            if toplam_p > 1.0:
                alt_z = orta_z
            else:
                ust_z = orta_z

        son_z = (alt_z + ust_z) * 0.5
        ham_probs = _shin_olasiliklar(son_z)
        norm = sum(ham_probs)
        temiz_probs = [round(p / norm, 5) for p in ham_probs]
        return temiz_probs, round(son_z, 4)

    @staticmethod
    def shannon_belirsizlik_endeksi(olasiliklar: List[float]) -> float:
        """
        0 (tamamen tek taraflı kesin maç) ile 100 (maksimum belirsizlik / yazı-tura)
        arasında normalize edilmiş Shannon Entropi skoru döndürür.
        """
        gecerli = [p for p in olasiliklar if p > 0.0]
        n = len(gecerli)
        if n <= 1:
            return 0.0
        entropi = -sum(p * math.log(p) for p in gecerli)
        max_entropi = math.log(n)
        return round((entropi / max_entropi) * 100.0, 2)

    @classmethod
    def hibrit_konsensus_olasilik(cls, oranlar: List[float], tier: int = 1) -> Dict:
        """
        Power Devig ve Shin Devig çıktılarını lig likidite katmanına göre birleştirir.
        Tier-1 liglerde Power Devig, Tier-2/3 liglerde Shin Insider modeli daha yüksek ağırlık alır.
        """
        marj = cls.kasa_marji_yuzde(oranlar)
        p_power = cls.power_devig(oranlar)
        p_shin, shin_z = cls.shin_devig(oranlar)
        p_mult = cls.carpimsal_devig(oranlar)

        if tier == 1:
            w_power, w_shin = 0.65, 0.35
        elif tier == 2:
            w_power, w_shin = 0.50, 0.50
        else:
            w_power, w_shin = 0.35, 0.65

        hibrit = []
        for pp, ps in zip(p_power, p_shin):
            hibrit.append((pp * w_power) + (ps * w_shin))

        norm = sum(hibrit) if sum(hibrit) > 0 else 1.0
        konsensus = [round(p / norm, 5) for p in hibrit]
        entropi = cls.shannon_belirsizlik_endeksi(konsensus)

        return {
            "konsensus_olasiliklar": konsensus,
            "power_olasiliklar": p_power,
            "shin_olasiliklar": p_shin,
            "carpimsal_olasiliklar": p_mult,
            "shin_z_endeksi": shin_z,
            "kasa_marji_yuzde": marj,
            "entropi_skoru": entropi,
            "piyasa_verimliligi": round(max(0.0, 100.0 - (marj * 2.4)), 1)
        }

    @staticmethod
    def tr_iddaa_oran_kalibre_et(
        gercek_olasilik: float,
        sport_key: str,
        market_tipi: str = "ana"
    ) -> float:
        """
        Gerçek olasılığı lig katmanına ve market türüne göre Türkiye İddaa
        risk yönetimi marjıyla gerçekçi orana dönüştürür.
        """
        if gercek_olasilik <= 0.02:
            return 18.00
        if gercek_olasilik >= 0.94:
            return 1.02

        profil = ZamanVeLigYoneticisi.lig_profili_getir(sport_key)
        temel_carpan = profil["tr_marj_carpani"]

        if market_tipi == "kombine":
            temel_carpan -= 0.022
        elif market_tipi == "ilk_yari":
            temel_carpan -= 0.015

        ham_oran = (1.0 / gercek_olasilik) * temel_carpan
        return round(max(1.04, ham_oran), 2)

    @staticmethod
    def beklenen_deger_ve_kenar(model_olasilik: float, teklif_oran: float) -> Dict:
        """Model olasılığı ile teklif edilen oran arasındaki EV% ve Edge% farkını hesaplar."""
        if not teklif_oran or teklif_oran <= 1.01:
            return {
                "ev_yuzde": -100.0,
                "edge_yuzde": -100.0,
                "ortuk_olasilik": 100.0,
                "deger_var_mi": False
            }

        ortuk_p = 1.0 / teklif_oran
        edge = (model_olasilik - ortuk_p) * 100.0
        ev = ((model_olasilik * teklif_oran) - 1.0) * 100.0

        return {
            "ev_yuzde": round(ev, 2),
            "edge_yuzde": round(edge, 2),
            "ortuk_olasilik": round(ortuk_p * 100.0, 2),
            "deger_var_mi": ev > 1.25 and edge > 0.75
        }

    @staticmethod
    def vektorel_oran_matrisi_ozeti(buro_oran_listesi: List[List[float]]) -> Dict:
        """Birden fazla büronun oran matrisinden standart sapma ve piyasa konsensüsü üretir."""
        if not buro_oran_listesi:
            return {"ortalama": [], "std_sapma": [], "en_yuksek": []}

        arr = np.array(buro_oran_listesi, dtype=float)
        ort = np.round(np.mean(arr, axis=0), 3).tolist()
        std = np.round(np.std(arr, axis=0), 4).tolist()
        maks = np.round(np.max(arr, axis=0), 3).tolist()
        return {
            "ortalama": ort,
            "std_sapma": std,
            "en_yuksek": maks
        }
