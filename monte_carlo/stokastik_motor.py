import math
import numpy as np
from typing import Dict, List
from cekirdek.ayarlar_ve_sabitler import RISK_YONETIM_KURALLARI


class StokastikSimulasyonMotoru:
    """
    25.000 Tekrarlı Vektörel Monte Carlo Simülasyon ve Portföy Risk Motoru:
    - Futbol için korelasyon ayarlı çift değişkenli Poisson simülasyonu
    - Basketbol için tempo korelasyonlu iki değişkenli Normal (Gaussian) simülasyon
    - Buz Hokeyi için 60 dk normal süre + uzatma/penaltı ayrışmalı simülasyon
    - Wilson Güven Aralığı (%95) ve Kombine Kupon Portföy Stres Testi (VaR)
    """

    VARSAYILAN_ITERASYON = 25000

    @staticmethod
    def wilson_guven_araligi(basari_sayisi: int, toplam_deneme: int, z: float = 1.96) -> Dict[str, float]:
        """Simülasyon sonucunun %95 istatistiksel güven alt ve üst sınırını hesaplar."""
        if toplam_deneme <= 0:
            return {"alt": 0.0, "ust": 0.0, "hata_payi": 0.0}

        p = basari_sayisi / toplam_deneme
        n = float(toplam_deneme)
        z2 = z * z
        payda = 1.0 + (z2 / n)
        merkez = (p + (z2 / (2.0 * n))) / payda
        yaricap = (z * math.sqrt(((p * (1.0 - p)) / n) + (z2 / (4.0 * n * n)))) / payda

        alt = max(0.0, (merkez - yaricap) * 100.0)
        ust = min(100.0, (merkez + yaricap) * 100.0)
        return {
            "alt": round(alt, 2),
            "ust": round(ust, 2),
            "hata_payi": round(yaricap * 100.0, 2)
        }

    @classmethod
    def futbol_simule_et(
        cls,
        lam_ev: float,
        lam_dep: float,
        rho: float = -0.11,
        iterasyon: int = VARSAYILAN_ITERASYON
    ) -> Dict:
        """
        25.000 maçlık vektörel Monte Carlo simülasyonu çalıştırır ve düşük skor
        korelasyonunu (Dixon-Coles ağırlıklandırması) simülasyon örneklemine yansıtır.
        """
        tohum = int(abs((lam_ev * 10000) + (lam_dep * 1000))) % (2**31 - 1)
        rng = np.random.default_rng(tohum)

        ev_goller = rng.poisson(max(0.05, lam_ev), size=iterasyon)
        dep_goller = rng.poisson(max(0.05, lam_dep), size=iterasyon)

        # Düşük skor beraberlik korelasyonu ince ayarı
        if rho < -0.02:
            sifir_sifir = (ev_goller == 0) & (dep_goller == 0)
            bire_bir = (ev_goller == 1) & (dep_goller == 1)
            ekstra_beraberlik = rng.random(size=iterasyon) < min(0.04, abs(rho) * 0.22)
            maske = ekstra_beraberlik & (~sifir_sifir) & (~bire_bir) & ((ev_goller + dep_goller) <= 2)
            ev_goller = np.where(maske, 1, ev_goller)
            dep_goller = np.where(maske, 1, dep_goller)

        toplam_gol = ev_goller + dep_goller
        ms1_say = int(np.sum(ev_goller > dep_goller))
        ms0_say = int(np.sum(ev_goller == dep_goller))
        ms2_say = int(np.sum(ev_goller < dep_goller))
        ust25_say = int(np.sum(toplam_gol >= 3))
        ust15_say = int(np.sum(toplam_gol >= 2))
        kg_say = int(np.sum((ev_goller >= 1) & (dep_goller >= 1)))

        ms1_ga = cls.wilson_guven_araligi(ms1_say, iterasyon)
        ust25_ga = cls.wilson_guven_araligi(ust25_say, iterasyon)

        ort_ev = float(np.mean(ev_goller))
        ort_dep = float(np.mean(dep_goller))
        std_toplam = float(np.std(toplam_gol))

        return {
            "iterasyon": iterasyon,
            "simule_ev_gol": round(ort_ev, 3),
            "simule_dep_gol": round(ort_dep, 3),
            "toplam_gol_std": round(std_toplam, 3),
            "ms1_yuzde": round((ms1_say / iterasyon) * 100.0, 2),
            "ms0_yuzde": round((ms0_say / iterasyon) * 100.0, 2),
            "ms2_yuzde": round((ms2_say / iterasyon) * 100.0, 2),
            "ust15_yuzde": round((ust15_say / iterasyon) * 100.0, 2),
            "ust25_yuzde": round((ust25_say / iterasyon) * 100.0, 2),
            "kg_var_yuzde": round((kg_say / iterasyon) * 100.0, 2),
            "ms1_guven_araligi": ms1_ga,
            "ust25_guven_araligi": ust25_ga
        }

    @classmethod
    def basketbol_simule_et(
        cls,
        ev_beklenen: float,
        dep_beklenen: float,
        std_fark: float,
        std_toplam: float,
        barem: float,
        iterasyon: int = VARSAYILAN_ITERASYON
    ) -> Dict:
        """
        Ev sahibi ve deplasman takımlarının sayılarını pozitif tempo korelasyonu (r=0.28)
        ile birlikte simüle eder; uzatma ihtimali ve fark dağılımını ölçer.
        """
        tohum = int(abs((ev_beklenen * 100) + (dep_beklenen * 10))) % (2**31 - 1)
        rng = np.random.default_rng(tohum)

        tekil_std = std_toplam / math.sqrt(2.0 * 1.28)
        kovaryans = 0.28 * (tekil_std ** 2)
        kov_matris = np.array([
            [tekil_std ** 2, kovaryans],
            [kovaryans, tekil_std ** 2]
        ])

        skorlar = rng.multivariate_normal(
            mean=[ev_beklenen, dep_beklenen],
            cov=kov_matris,
            size=iterasyon
        )
        ev_s = np.round(skorlar[:, 0])
        dep_s = np.round(skorlar[:, 1])

        # Beraberlik durumunda uzatma simülasyonu (+19 sayı toplam, %53 ev sahibi)
        berabere = ev_s == dep_s
        uzatma_sayisi = int(np.sum(berabere))
        if uzatma_sayisi > 0:
            ot_ev = rng.normal(9.8, 3.2, size=iterasyon)
            ot_dep = rng.normal(9.2, 3.2, size=iterasyon)
            ev_s = np.where(berabere, ev_s + np.maximum(1.0, np.round(ot_ev)), ev_s)
            dep_s = np.where(berabere, dep_s + np.maximum(0.0, np.round(ot_dep)), dep_s)
            hala_esit = ev_s == dep_s
            ev_s = np.where(hala_esit, ev_s + 1, ev_s)

        toplamlar = ev_s + dep_s
        farklar = ev_s - dep_s

        ms1_say = int(np.sum(ev_s > dep_s))
        ust_say = int(np.sum(toplamlar > barem))
        fark_5_ust = int(np.sum(np.abs(farklar) >= 6))

        return {
            "iterasyon": iterasyon,
            "simule_ev_sayi": round(float(np.mean(ev_s)), 1),
            "simule_dep_sayi": round(float(np.mean(dep_s)), 1),
            "simule_toplam": round(float(np.mean(toplamlar)), 1),
            "ms1_yuzde": round((ms1_say / iterasyon) * 100.0, 2),
            "ms2_yuzde": round(((iterasyon - ms1_say) / iterasyon) * 100.0, 2),
            "barem_ust_yuzde": round((ust_say / iterasyon) * 100.0, 2),
            "uzatma_ihtimali_yuzde": round((uzatma_sayisi / iterasyon) * 100.0, 2),
            "yakin_mac_olasilik": round(100.0 - ((fark_5_ust / iterasyon) * 100.0), 1),
            "ms1_guven_araligi": cls.wilson_guven_araligi(ms1_say, iterasyon)
        }

    @classmethod
    def buz_hokeyi_simule_et(
        cls,
        lam_ev: float,
        lam_dep: float,
        barem: float = 5.5,
        iterasyon: int = VARSAYILAN_ITERASYON
    ) -> Dict:
        """60 dakika normal süre Poisson + uzatma/shootout gol dağılımı simülasyonu."""
        tohum = int(abs((lam_ev * 5000) + (lam_dep * 500))) % (2**31 - 1)
        rng = np.random.default_rng(tohum)

        ev_60 = rng.poisson(max(0.2, lam_ev), size=iterasyon)
        dep_60 = rng.poisson(max(0.2, lam_dep), size=iterasyon)

        berabere = ev_60 == dep_60
        ev_guc_payi = lam_ev / max(0.5, lam_ev + lam_dep)
        ot_ev_kazanir = rng.random(size=iterasyon) < (0.50 + ((ev_guc_payi - 0.50) * 0.35))

        ev_final = np.where(berabere & ot_ev_kazanir, ev_60 + 1, ev_60)
        dep_final = np.where(berabere & (~ot_ev_kazanir), dep_60 + 1, dep_60)
        toplam_final = ev_final + dep_final

        ms1_ot = int(np.sum(ev_final > dep_final))
        ust_say = int(np.sum(toplam_final > barem))
        puckline_ev = int(np.sum((ev_60 - dep_60) >= 2))

        return {
            "iterasyon": iterasyon,
            "simule_ev_gol": round(float(np.mean(ev_final)), 2),
            "simule_dep_gol": round(float(np.mean(dep_final)), 2),
            "ms1_yuzde": round((ms1_ot / iterasyon) * 100.0, 2),
            "uzatma_yuzde": round((int(np.sum(berabere)) / iterasyon) * 100.0, 2),
            "barem_ust_yuzde": round((ust_say / iterasyon) * 100.0, 2),
            "puckline_ev_yuzde": round((puckline_ev / iterasyon) * 100.0, 2)
        }

    @classmethod
    def kombine_kupon_stres_testi(
        cls,
        secimler: List[Dict],
        stake_20: int,
        iterasyon: int = VARSAYILAN_ITERASYON
    ) -> Dict:
        """
        1 ila 3 maçlık bir kuponu 25.000 kez birlikte simüle ederek:
        - Ortak tutma olasılığını
        - Beklenen net birim getirisini (/20 kasa üzerinden)
        - Batma / sıfırlama riskini ve Varyans (Sharpe) oranını hesaplar.
        """
        if not secimler:
            return {
                "ortak_tutma_yuzde": 0.0,
                "beklenen_net_birim": 0.0,
                "sharpe_benzeri_skor": 0.0,
                "risk_seviyesi": "İŞLEM YOK"
            }

        rng = np.random.default_rng(42026)
        kupon_tuttu = np.ones(iterasyon, dtype=bool)
        toplam_oran = 1.0

        for s in secimler:
            p = max(0.05, min(0.95, float(s.get("model_olasilik_yuzde", 55.0)) / 100.0))
            oran = float(s.get("iddaa_oran", 1.50))
            toplam_oran *= oran
            olay = rng.random(size=iterasyon) < p
            kupon_tuttu = kupon_tuttu & olay

        getiriler = np.where(kupon_tuttu, stake_20 * (toplam_oran - 1.0), -float(stake_20))
        ort_getiri = float(np.mean(getiriler))
        std_getiri = max(0.01, float(np.std(getiriler)))
        tutma_yuzde = float(np.mean(kupon_tuttu)) * 100.0
        sharpe = ort_getiri / std_getiri

        if tutma_yuzde >= 55.0:
            risk_etiket = "DÜŞÜK VARYANS (KURUMSAL)"
        elif tutma_yuzde >= 38.0:
            risk_etiket = "DENGELİ RİSK"
        else:
            risk_etiket = "YÜKSEK GETİRİ / ASİMETRİK"

        return {
            "ortak_tutma_yuzde": round(tutma_yuzde, 2),
            "beklenen_net_birim": round(ort_getiri, 2),
            "getiri_volatilitesi": round(std_getiri, 2),
            "sharpe_benzeri_skor": round(sharpe, 3),
            "risk_seviyesi": risk_etiket
        }
