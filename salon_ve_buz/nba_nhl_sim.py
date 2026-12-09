import math
import numpy as np
from scipy.stats import norm, poisson
from typing import Dict, Tuple
from cekirdek.ayarlar_ve_sabitler import ZamanVeLigYoneticisi
from olasilik_motoru.devig_ve_piyasa import PiyasaOlasilikMotoru


class SalonVeBuzModeli:
    """
    Basketbol (NBA, EuroLeague, EuroCup) ve Buz Hokeyi (NHL, SHL) Kantitatif Modeli:
    - Basketbol için Gaussian sayı farkı ve toplam sayı baremi dağılımı (scipy.stats.norm)
    - Ters normal kümülatif fonksiyon (PPF) ile piyasa oranından beklenen handikap türetme
    - Buz Hokeyi için 60 dakika normal süre Poisson + uzatma/penaltı ayrıştırması
    - Puckline (-1.5 / +1.5), güvenli esnek baremler ve ilk yarı tahminleri
    """

    @staticmethod
    def barem_degeri_ayikla(alt_ust: Dict[str, float], varsayilan: float) -> Tuple[float, float, float]:
        """Toplam sayı/gol baremini ve Alt/Üst oranlarını sözlükten çıkarır."""
        barem = float(varsayilan)
        ust_oran = 1.90
        alt_oran = 1.90

        for k, v in alt_ust.items():
            parcalar = str(k).split()
            for p in parcalar:
                try:
                    sayi = float(p)
                    if sayi > 1.0:
                        barem = sayi
                        if "Üst" in k:
                            ust_oran = float(v)
                        elif "Alt" in k:
                            alt_oran = float(v)
                        break
                except ValueError:
                    continue
        return barem, ust_oran, alt_oran

    @staticmethod
    def handikap_degeri_ayikla(handikap: Dict[str, float]) -> Tuple[float, float, float]:
        """Ev sahibi handikap baremini ve iki yönlü oranları çözümler."""
        ev_handikap = 0.0
        ev_oran = 1.90
        dep_oran = 1.90

        for k, v in handikap.items():
            if k.startswith("Ev"):
                temiz = k.replace("Ev", "").replace("(", "").replace(")", "").strip()
                try:
                    ev_handikap = float(temiz)
                    ev_oran = float(v)
                except ValueError:
                    pass
            elif k.startswith("Dep"):
                dep_oran = float(v)
        return ev_handikap, ev_oran, dep_oran

    @classmethod
    def basketbol_analiz_et(
        cls,
        sport_key: str,
        sharp_ms: Dict[str, float],
        alt_ust: Dict[str, float],
        handikap: Dict[str, float]
    ) -> Dict:
        """NBA ve Avrupa basketbolu için Gaussian tempo, handikap ve toplam sayı modeli."""
        profil = ZamanVeLigYoneticisi.lig_profili_getir(sport_key)
        tier = int(profil.get("tier", 1))
        nba_mi = "nba" in sport_key.lower()

        std_fark = 11.85 if nba_mi else 10.35
        std_toplam = 16.40 if nba_mi else 13.80

        if "MS 1" in sharp_ms and "MS 2" in sharp_ms:
            konsensus = PiyasaOlasilikMotoru.hibrit_konsensus_olasilik(
                [sharp_ms["MS 1"], sharp_ms["MS 2"]],
                tier=tier
            )
            p_ev, p_dep = konsensus["konsensus_olasiliklar"]
        else:
            p_ev, p_dep = 0.56, 0.44
            konsensus = {"entropi_skoru": 95.0, "shin_z_endeksi": 0.0}

        # Ters normal dağılım (PPF) ile beklenen sayı farkını hesapla
        guvenli_p_ev = max(0.04, min(0.96, p_ev))
        z_skor = float(norm.ppf(guvenli_p_ev))
        beklenen_fark = round(z_skor * std_fark, 2)

        piyasa_handikap, h_ev_oran, h_dep_oran = cls.handikap_degeri_ayikla(handikap)
        if piyasa_handikap != 0.0:
            beklenen_fark = round((beklenen_fark * 0.45) + ((-piyasa_handikap) * 0.55), 2)

        varsayilan_tempo = float(profil.get("varsayilan_tempo", 225.5 if nba_mi else 163.5))
        toplam_barem, ust_oran, alt_oran = cls.barem_degeri_ayikla(alt_ust, varsayilan_tempo)

        p_ust_piyasa, _ = PiyasaOlasilikMotoru.power_devig([ust_oran, alt_oran])
        z_toplam = float(norm.ppf(max(0.15, min(0.85, p_ust_piyasa))))
        beklenen_toplam = round(toplam_barem + (z_toplam * std_toplam * 0.35), 1)

        ev_beklenen_sayi = round((beklenen_toplam + beklenen_fark) * 0.5, 1)
        dep_beklenen_sayi = round((beklenen_toplam - beklenen_fark) * 0.5, 1)

        # Farklı barem ve handikap senaryolarının Gaussian olasılıkları
        p_ust_ana = float(1.0 - norm.cdf(toplam_barem, loc=beklenen_toplam, scale=std_toplam))
        p_alt_ana = 1.0 - p_ust_ana

        esnek_adim = 4.5 if nba_mi else 3.5
        guvenli_ust_barem = round(toplam_barem - esnek_adim, 1)
        guvenli_alt_barem = round(toplam_barem + esnek_adim, 1)
        p_guvenli_ust = float(1.0 - norm.cdf(guvenli_ust_barem, loc=beklenen_toplam, scale=std_toplam))
        p_guvenli_alt = float(norm.cdf(guvenli_alt_barem, loc=beklenen_toplam, scale=std_toplam))

        h_esik = 4.5 if nba_mi else 3.5
        p_ev_h_eksi = float(1.0 - norm.cdf(h_esik, loc=beklenen_fark, scale=std_fark))
        p_ev_h_arti = float(1.0 - norm.cdf(-h_esik, loc=beklenen_fark, scale=std_fark))
        p_dep_h_eksi = float(norm.cdf(-h_esik, loc=beklenen_fark, scale=std_fark))
        p_dep_h_arti = float(norm.cdf(h_esik, loc=beklenen_fark, scale=std_fark))

        # İlk Yarı (İY) projeksiyonu (%49.2 sayı payı, ~0.72 standart sapma)
        iy_fark = beklenen_fark * 0.495
        iy_std = std_fark * 0.72
        p_iy1 = float(1.0 - norm.cdf(0.0, loc=iy_fark, scale=iy_std))

        olasiliklar = {
            "MS 1": round(p_ev, 4),
            "MS 2": round(p_dep, 4),
            f"{toplam_barem} Üst": round(p_ust_ana, 4),
            f"{toplam_barem} Alt": round(p_alt_ana, 4),
            f"{guvenli_ust_barem} Üst": round(p_guvenli_ust, 4),
            f"{guvenli_alt_barem} Alt": round(p_guvenli_alt, 4),
            f"Ev (-{h_esik})": round(p_ev_h_eksi, 4),
            f"Ev (+{h_esik})": round(p_ev_h_arti, 4),
            f"Dep (-{h_esik})": round(p_dep_h_eksi, 4),
            f"Dep (+{h_esik})": round(p_dep_h_arti, 4),
            "İY 1": round(p_iy1, 4),
            "İY 2": round(1.0 - p_iy1, 4)
        }

        if piyasa_handikap != 0.0:
            p_piyasa_h_ev = float(1.0 - norm.cdf(-piyasa_handikap, loc=beklenen_fark, scale=std_fark))
            olasiliklar[f"Handikap Ev ({piyasa_handikap})"] = round(p_piyasa_h_ev, 4)
            olasiliklar[f"Handikap Dep ({-piyasa_handikap})"] = round(1.0 - p_piyasa_h_ev, 4)

        return {
            "brans": "basketbol",
            "ev_xg": ev_beklenen_sayi,
            "dep_xg": dep_beklenen_sayi,
            "toplam_xg": beklenen_toplam,
            "toplam_barem": toplam_barem,
            "beklenen_sayi_farki": beklenen_fark,
            "standart_sapma": std_fark,
            "olasiliklar": olasiliklar,
            "piyasa_entropi": konsensus.get("entropi_skoru", 95.0),
            "volatilite_endeksi": round(abs(p_ev - p_dep) * 100.0, 1)
        }

    @classmethod
    def buz_hokeyi_analiz_et(
        cls,
        sport_key: str,
        sharp_ms: Dict[str, float],
        alt_ust: Dict[str, float]
    ) -> Dict:
        """NHL ve Avrupa buz hokeyi için 60 dk Poisson + OT ayrıştırma modeli."""
        profil = ZamanVeLigYoneticisi.lig_profili_getir(sport_key)
        tier = int(profil.get("tier", 1))

        if "MS 1" in sharp_ms and "MS 2" in sharp_ms:
            konsensus = PiyasaOlasilikMotoru.hibrit_konsensus_olasilik(
                [sharp_ms["MS 1"], sharp_ms["MS 2"]],
                tier=tier
            )
            p_ev_ot, p_dep_ot = konsensus["konsensus_olasiliklar"]
        else:
            p_ev_ot, p_dep_ot = 0.54, 0.46
            konsensus = {"entropi_skoru": 96.0}

        varsayilan_gol = float(profil.get("varsayilan_tempo", 6.05))
        barem, ust_oran, alt_oran = cls.barem_degeri_ayikla(alt_ust, varsayilan_gol)
        p_ust_barem, _ = PiyasaOlasilikMotoru.power_devig([ust_oran, alt_oran])

        toplam_lam = round(barem + ((p_ust_barem - 0.50) * 1.45), 2)
        ev_pay = max(0.32, min(0.68, 0.50 + ((p_ev_ot - p_dep_ot) * 0.42)))
        lam_ev = round(toplam_lam * ev_pay, 3)
        lam_dep = round(toplam_lam * (1.0 - ev_pay), 3)

        # 9x9 Bağımsız Poisson gol matrisi (60 dakika normal süre)
        k_vec = np.arange(0, 9)
        matris = np.outer(poisson.pmf(k_vec, lam_ev), poisson.pmf(k_vec, lam_dep))
        matris /= float(np.sum(matris))

        reg_1 = float(np.sum(np.tril(matris, k=-1)))
        reg_0 = float(np.sum(np.diag(matris)))
        reg_2 = float(np.sum(np.triu(matris, k=1)))

        ust_55 = alt_55 = ust_65 = alt_65 = 0.0
        pl_ev_eksi15 = pl_dep_arti15 = pl_dep_eksi15 = pl_ev_arti15 = 0.0
        iki_takim_2gol = 0.0

        for i in range(9):
            for j in range(9):
                p = float(matris[i, j])
                top = i + j
                fark = i - j
                if top >= 6:
                    ust_55 += p
                else:
                    alt_55 += p
                if top >= 7:
                    ust_65 += p
                else:
                    alt_65 += p
                if fark >= 2:
                    pl_ev_eksi15 += p
                if fark <= 1:
                    pl_dep_arti15 += p
                if fark <= -2:
                    pl_dep_eksi15 += p
                if fark >= -1:
                    pl_ev_arti15 += p
                if i >= 2 and j >= 2:
                    iki_takim_2gol += p

        olasiliklar = {
            "MS 1": round(p_ev_ot, 4),
            "MS 2": round(p_dep_ot, 4),
            "60 Dk MS 1": round(reg_1, 4),
            "60 Dk MS 0": round(reg_0, 4),
            "60 Dk MS 2": round(reg_2, 4),
            "5.5 Üst": round(ust_55, 4),
            "5.5 Alt": round(alt_55, 4),
            "6.5 Alt": round(alt_65, 4),
            "Puckline Ev (-1.5)": round(pl_ev_eksi15, 4),
            "Puckline Dep (+1.5)": round(pl_dep_arti15, 4),
            "Puckline Dep (-1.5)": round(pl_dep_eksi15, 4),
            "Puckline Ev (+1.5)": round(pl_ev_arti15, 4),
            "Her İki Takım 2+ Gol": round(iki_takim_2gol, 4)
        }

        return {
            "brans": "buz_hokeyi",
            "ev_xg": lam_ev,
            "dep_xg": lam_dep,
            "toplam_xg": toplam_lam,
            "toplam_barem": barem,
            "beklenen_sayi_farki": round(lam_ev - lam_dep, 2),
            "standart_sapma": 1.65,
            "olasiliklar": olasiliklar,
            "piyasa_entropi": konsensus.get("entropi_skoru", 96.0),
            "volatilite_endeksi": round(abs(p_ev_ot - p_dep_ot) * 100.0, 1)
        }

    @classmethod
    def analiz_et(
        cls,
        sport_key: str,
        sharp_ms: Dict[str, float],
        alt_ust: Dict[str, float],
        handikap: Dict[str, float]
    ) -> Dict:
        """Branşa göre basketbol veya buz hokeyi modelini yönlendirir."""
        if "icehockey" in sport_key.lower():
            return cls.buz_hokeyi_analiz_et(sport_key, sharp_ms, alt_ust)
        return cls.basketbol_analiz_et(sport_key, sharp_ms, alt_ust, handikap)
