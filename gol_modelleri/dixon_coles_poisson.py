import math
import numpy as np
from typing import Dict, List, Tuple
from cekirdek.ayarlar_ve_sabitler import ZamanVeLigYoneticisi
from olasilik_motoru.devig_ve_piyasa import PiyasaOlasilikMotoru


class FutbolGolModeli:
    """
    Futbol Karşılaşmaları İçin İleri Düzey Skor ve Olasılık Motoru:
    - Piyasa oranları (Power + Shin Devig) ve Over/Under baremlerinden örtük xG türetme
    - İç/dış saha ayrışmalı gol beklentisi, dinlenme günü yorgunluğu, sakatlık ve H2H kalibrasyonu
    - 10x10 Vektörel Çift Değişkenli Poisson & Dixon-Coles düşük skor korelasyon matrisi
    - Skellam gol farkı dağılımı ve İlk Yarı (İY) Poisson ayrıştırması
    - Ana, handikap, ilk yarı ve kombine marketlerin tam olasılık haritası
    """

    @staticmethod
    def poisson_pmf_vektor(lam: float, max_gol: int = 9) -> np.ndarray:
        """0 ile max_gol arasındaki gol sayıları için Poisson olasılık vektörü üretir."""
        guvenli_lam = max(0.05, float(lam))
        k_arr = np.arange(0, max_gol + 1, dtype=float)
        faktoriyeller = np.array([math.factorial(int(k)) for k in k_arr], dtype=float)
        probs = (np.power(guvenli_lam, k_arr) * np.exp(-guvenli_lam)) / faktoriyeller
        return probs

    @classmethod
    def dixon_coles_matris_olustur(
        cls,
        lam_ev: float,
        lam_dep: float,
        rho: float = -0.110,
        max_gol: int = 9
    ) -> np.ndarray:
        """
        Mark Dixon & Stuart Coles (1997) düşük skorlu maç korelasyon düzeltmeli
        10x10 kesin skor olasılık matrisi oluşturur.
        """
        p_ev = cls.poisson_pmf_vektor(lam_ev, max_gol)
        p_dep = cls.poisson_pmf_vektor(lam_dep, max_gol)
        matris = np.outer(p_ev, p_dep)

        rho_sinirli = max(-0.18, min(0.05, float(rho)))
        matris[0, 0] *= max(0.1, 1.0 - (lam_ev * lam_dep * rho_sinirli))
        matris[1, 0] *= max(0.1, 1.0 + (lam_dep * rho_sinirli))
        matris[0, 1] *= max(0.1, 1.0 + (lam_ev * rho_sinirli))
        matris[1, 1] *= max(0.1, 1.0 - rho_sinirli)

        toplam = float(np.sum(matris))
        if toplam > 0:
            matris = matris / toplam
        return matris

    @staticmethod
    def skellam_fark_dagilimi(matris: np.ndarray) -> Dict[int, float]:
        """Skor matrisinden gol farkı (Ev Gol - Dep Gol) olasılık dağılımını çıkarır."""
        farklar: Dict[int, float] = {}
        boyut = matris.shape[0]
        for i in range(boyut):
            for j in range(boyut):
                d = i - j
                farklar[d] = farklar.get(d, 0.0) + float(matris[i, j])
        return {k: round(v, 5) for k, v in sorted(farklar.items())}

    @staticmethod
    def piyasadan_xg_turet(
        sharp_ms: Dict[str, float],
        alt_ust: Dict[str, float],
        profil: Dict,
        tier: int
    ) -> Tuple[float, float, Dict]:
        """
        Keskin büro 1X2 ve Toplam Gol baremlerini ayrıştırarak piyasanın
        fiyatladığı temel ev sahibi ve deplasman xG değerlerini çözer.
        """
        if all(k in sharp_ms for k in ["MS 1", "MS 0", "MS 2"]):
            konsensus = PiyasaOlasilikMotoru.hibrit_konsensus_olasilik(
                [sharp_ms["MS 1"], sharp_ms["MS 0"], sharp_ms["MS 2"]],
                tier=tier
            )
            p1, p0, p2 = konsensus["konsensus_olasiliklar"]
        else:
            p1, p0, p2 = 0.44, 0.28, 0.28
            konsensus = {"entropi_skoru": 92.0, "shin_z_endeksi": 0.0, "kasa_marji_yuzde": 4.5}

        toplam_gol = float(profil.get("varsayilan_tempo", 2.68))

        ust25_oran = None
        alt25_oran = None
        for k, v in alt_ust.items():
            if "2.5 Üst" in k:
                ust25_oran = float(v)
            elif "2.5 Alt" in k:
                alt25_oran = float(v)

        if ust25_oran and alt25_oran and ust25_oran > 1.02 and alt25_oran > 1.02:
            p_ust, _ = PiyasaOlasilikMotoru.power_devig([ust25_oran, alt25_oran])
            toplam_gol = 1.52 + (p_ust * 2.18)
        elif ust25_oran and ust25_oran > 1.02:
            p_ust = (1.0 / ust25_oran) * 0.945
            toplam_gol = 1.52 + (p_ust * 2.18)

        guc_dengesi = p1 - p2
        ev_baz_pay = float(profil.get("ev_avantaji_katsayi", 0.54))
        ev_pay = max(0.22, min(0.80, ev_baz_pay + (guc_dengesi * 0.44)))

        lam_ev = toplam_gol * ev_pay
        lam_dep = toplam_gol * (1.0 - ev_pay)
        return lam_ev, lam_dep, konsensus

    @staticmethod
    def derin_veri_kalibrasyonu(
        ham_lam_ev: float,
        ham_lam_dep: float,
        derin_veri: Dict
    ) -> Tuple[float, float, List[str]]:
        """
        Piyasa xG değerlerini takımların iç/dış saha split ortalamaları,
        H2H gol geçmişi, dinlenme günü yorgunluğu ve sakatlık verileriyle kalibre eder.
        """
        notlar: List[str] = []
        lam_ev = ham_lam_ev
        lam_dep = ham_lam_dep

        if "ev_ic_gol_ort" in derin_veri and "dep_dis_yedigi_ort" in derin_veri:
            stat_ev = (float(derin_veri["ev_ic_gol_ort"]) + float(derin_veri["dep_dis_yedigi_ort"])) * 0.5
            stat_dep = (float(derin_veri.get("dep_dis_gol_ort", 1.15)) + float(derin_veri.get("ev_ic_yedigi_ort", 1.10))) * 0.5
            lam_ev = (lam_ev * 0.72) + (stat_ev * 0.28)
            lam_dep = (lam_dep * 0.72) + (stat_dep * 0.28)
            notlar.append(f"İç/Dış saha split xG kalibrasyonu ({round(stat_ev,2)}-{round(stat_dep,2)}) uygulandı")

        h2h_ort = derin_veri.get("h2h_gol_ort")
        if h2h_ort and float(h2h_ort) > 0:
            mevcut_top = max(0.5, lam_ev + lam_dep)
            hedef_top = (mevcut_top * 0.88) + (float(h2h_ort) * 0.12)
            carpan = hedef_top / mevcut_top
            lam_ev *= carpan
            lam_dep *= carpan
            notlar.append(f"H2H ortalaması ({h2h_ort} gol) %12 ağırlıkla eklendi")

        ev_din = int(derin_veri.get("ev_dinlenme_gun", 6))
        dep_din = int(derin_veri.get("dep_dinlenme_gun", 6))
        if ev_din <= 3:
            lam_ev *= 0.925
            notlar.append(f"Ev sahibi kısa dinlenme ({ev_din} gün) yorgunluk kesintisi (-%7.5)")
        if dep_din <= 3:
            lam_dep *= 0.925
            notlar.append(f"Deplasman kısa dinlenme ({dep_din} gün) yorgunluk kesintisi (-%7.5)")

        ev_sak = int(derin_veri.get("ev_sakat_sayisi", 0))
        dep_sak = int(derin_veri.get("dep_sakat_sayisi", 0))
        if ev_sak > 0:
            lam_ev *= max(0.82, 1.0 - (ev_sak * 0.024))
            notlar.append(f"Ev sahibi {ev_sak} eksik oyuncu etkisi")
        if dep_sak > 0:
            lam_dep *= max(0.82, 1.0 - (dep_sak * 0.024))
            notlar.append(f"Deplasman {dep_sak} eksik oyuncu etkisi")

        return round(max(0.22, lam_ev), 3), round(max(0.18, lam_dep), 3), notlar

    @classmethod
    def ilk_yari_dagilimi(cls, lam_ev: float, lam_dep: float, rho: float) -> Dict[str, float]:
        """İlk yarı gol ağırlığı (%43.2) üzerinden İY 1X2 ve İY Alt/Üst olasılıklarını üretir."""
        iy_ev = lam_ev * 0.432
        iy_dep = lam_dep * 0.432
        iy_matris = cls.dixon_coles_matris_olustur(iy_ev, iy_dep, rho=rho * 0.8, max_gol=5)

        iy_1 = float(np.sum(np.tril(iy_matris, k=-1)))
        iy_0 = float(np.sum(np.diag(iy_matris)))
        iy_2 = float(np.sum(np.triu(iy_matris, k=1)))
        iy_00 = float(iy_matris[0, 0])
        iy_05_ust = 1.0 - iy_00

        toplam_1_gol = float(iy_matris[1, 0] + iy_matris[0, 1])
        iy_15_ust = max(0.01, 1.0 - (iy_00 + toplam_1_gol))

        return {
            "İY 1": round(iy_1, 4),
            "İY 0": round(iy_0, 4),
            "İY 2": round(iy_2, 4),
            "İY 0.5 Üst": round(iy_05_ust, 4),
            "İY 0.5 Alt": round(iy_00, 4),
            "İY 1.5 Üst": round(iy_15_ust, 4)
        }

    @staticmethod
    def tum_market_olasiliklari(matris: np.ndarray, iy_olas: Dict[str, float]) -> Dict[str, float]:
        """10x10 skor matrisinden tüm temel ve kombine bahis marketlerini hesaplar."""
        ms1 = float(np.sum(np.tril(matris, k=-1)))
        ms0 = float(np.sum(np.diag(matris)))
        ms2 = float(np.sum(np.triu(matris, k=1)))

        boyut = matris.shape[0]
        ust_15 = ust_25 = ust_35 = kg_var = 0.0
        h1_ev = h2_dep = ev_art15 = dep_art15 = 0.0
        ms1_ust25 = ms2_ust25 = kg_ust25 = ms1_kg = ms2_kg = 0.0

        for i in range(boyut):
            for j in range(boyut):
                p = float(matris[i, j])
                top = i + j
                fark = i - j

                if top >= 2:
                    ust_15 += p
                if top >= 3:
                    ust_25 += p
                if top >= 4:
                    ust_35 += p
                if i >= 1 and j >= 1:
                    kg_var += p
                if fark >= 2:
                    h1_ev += p
                if fark <= -2:
                    h2_dep += p
                if fark >= -1:
                    ev_art15 += p
                if fark <= 1:
                    dep_art15 += p
                if i > j and top >= 3:
                    ms1_ust25 += p
                if i < j and top >= 3:
                    ms2_ust25 += p
                if i >= 1 and j >= 1 and top >= 3:
                    kg_ust25 += p
                if i > j and i >= 1 and j >= 1:
                    ms1_kg += p
                if i < j and i >= 1 and j >= 1:
                    ms2_kg += p

        sonuc = {
            "MS 1": round(ms1, 4),
            "MS 0": round(ms0, 4),
            "MS 2": round(ms2, 4),
            "1-X ÇŞ": round(ms1 + ms0, 4),
            "X-2 ÇŞ": round(ms0 + ms2, 4),
            "1-2 ÇŞ": round(ms1 + ms2, 4),
            "1.5 Üst": round(ust_15, 4),
            "2.5 Üst": round(ust_25, 4),
            "2.5 Alt": round(max(0.01, 1.0 - ust_25), 4),
            "3.5 Üst": round(ust_35, 4),
            "3.5 Alt": round(max(0.01, 1.0 - ust_35), 4),
            "KG Var": round(kg_var, 4),
            "KG Yok": round(max(0.01, 1.0 - kg_var), 4),
            "H1 (-1.5)": round(h1_ev, 4),
            "H2 (-1.5)": round(h2_dep, 4),
            "Ev (+1.5 Handikap)": round(ev_art15, 4),
            "Dep (+1.5 Handikap)": round(dep_art15, 4),
            "MS 1 ve 2.5 Üst": round(ms1_ust25, 4),
            "MS 2 ve 2.5 Üst": round(ms2_ust25, 4),
            "KG Var ve 2.5 Üst": round(kg_ust25, 4),
            "MS 1 ve KG Var": round(ms1_kg, 4),
            "MS 2 ve KG Var": round(ms2_kg, 4)
        }
        sonuc.update(iy_olas)
        return sonuc

    @classmethod
    def analiz_et(
        cls,
        sport_key: str,
        sharp_ms: Dict[str, float],
        alt_ust: Dict[str, float],
        derin_veri: Dict
    ) -> Dict:
        """Tam futbol kantitatif analiz paketini üretir."""
        profil = ZamanVeLigYoneticisi.lig_profili_getir(sport_key)
        tier = int(profil.get("tier", 2))
        rho = float(profil.get("dixon_coles_rho", -0.11))

        ham_ev, ham_dep, konsensus = cls.piyasadan_xg_turet(sharp_ms, alt_ust, profil, tier)
        lam_ev, lam_dep, kalibrasyon_notlari = cls.derin_veri_kalibrasyonu(ham_ev, ham_dep, derin_veri)

        matris = cls.dixon_coles_matris_olustur(lam_ev, lam_dep, rho=rho, max_gol=9)
        iy_olas = cls.ilk_yari_dagilimi(lam_ev, lam_dep, rho=rho)
        olasiliklar = cls.tum_market_olasiliklari(matris, iy_olas)
        skellam = cls.skellam_fark_dagilimi(matris)

        skor_listesi = []
        for i in range(7):
            for j in range(7):
                skor_listesi.append(((i, j), float(matris[i, j])))
        skor_listesi.sort(key=lambda x: x[1], reverse=True)
        en_olasi_skorlar = [f"{s[0][0]}-{s[0][1]} (%{round(s[1]*100, 1)})" for s in skor_listesi[:5]]

        return {
            "brans": "futbol",
            "ev_xg": lam_ev,
            "dep_xg": lam_dep,
            "toplam_xg": round(lam_ev + lam_dep, 2),
            "dixon_coles_rho": rho,
            "olasiliklar": olasiliklar,
            "skellam_fark": skellam,
            "en_olasi_skorlar": en_olasi_skorlar,
            "piyasa_entropi": konsensus.get("entropi_skoru", 90.0),
            "shin_z": konsensus.get("shin_z_endeksi", 0.0),
            "kalibrasyon_notlari": kalibrasyon_notlari,
            "volatilite_endeksi": round(abs(olasiliklar["MS 1"] - olasiliklar["MS 2"]) * 100.0, 1)
        }
