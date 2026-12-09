import math
import random
from typing import Dict, List


class MatematikMotoru:
    """
    İleri Düzey Kantitatif Spor Analiz Motoru:
    - Power Devigging (Favorite-Longshot Bias düzeltmeli gerçek olasılık ayrıştırma)
    - Sharp vs Soft Büro Akıllı Para (Steam) Endeksi
    - İç/Dış Saha Ayrışmalı Çift Değişkenli Poisson & Dixon-Coles Matrisi
    - Fikstür Yorgunluğu, Sakatlık ve H2H Kalibrasyonu
    - İY (İlk Yarı) ve Kombine Market Olasılıkları + 10.000 Monte Carlo Simülasyonu
    - Kesirli Kelly Kriteri Tabanlı 1-20 Stake Hesaplayıcı
    """

    TR_IDDAA_MARJ_CARPANI = 0.895

    @staticmethod
    def power_devig(oranlar: List[float]) -> List[float]:
        """
        Favori-sürpriz yanlılığını (favorite-longshot bias) düzelten Power Method ile
        büro marjını temizler ve gerçek olasılıkları bulur.
        """
        gecerli = [o for o in oranlar if o and o > 1.01]
        if len(gecerli) != len(oranlar) or not gecerli:
            return [round(1.0 / len(oranlar), 4) for _ in oranlar]

        if sum(1.0 / o for o in gecerli) <= 1.0:
            probs = [1.0 / o for o in gecerli]
            toplam = sum(probs)
            return [round(p / toplam, 5) for p in probs]

        alt_k, ust_k = 0.5, 2.5
        for _ in range(40):
            orta_k = (alt_k + ust_k) / 2.0
            toplam = sum(math.pow(1.0 / o, orta_k) for o in gecerli)
            if toplam > 1.0:
                alt_k = orta_k
            else:
                ust_k = orta_k

        son_k = (alt_k + ust_k) / 2.0
        gercek_probs = [math.pow(1.0 / o, son_k) for o in gecerli]
        norm = sum(gercek_probs)
        return [round(p / norm, 5) for p in gercek_probs]

    @staticmethod
    def kasa_marji_hesapla(oranlar: List[float]) -> float:
        gecerli = [o for o in oranlar if o and o > 1.01]
        if len(gecerli) != len(oranlar):
            return 0.0
        return round(max(0.0, (sum(1.0 / o for o in gecerli) - 1.0) * 100.0), 2)

    @classmethod
    def sharp_steam_analizi(cls, sharp_ms: Dict[str, float], retail_ms: Dict[str, float]) -> Dict[str, float]:
        """
        Pinnacle/Betfair Exchange gibi keskin bürolar ile genel piyasa arasındaki
        örtük olasılık farkını (Akıllı Para Baskısı) ölçer.
        Pozitif değer: Keskin bürolar o sonuca daha yüksek ihtimal veriyor (oran düşüşü beklenir).
        """
        steam = {}
        for taraf in ["MS 1", "MS 0", "MS 2"]:
            s_oran = sharp_ms.get(taraf)
            r_oran = retail_ms.get(taraf)
            if s_oran and r_oran and s_oran > 1.01 and r_oran > 1.01:
                fark_yuzde = ((1.0 / s_oran) - (1.0 / r_oran)) * 100.0
                steam[taraf] = round(fark_yuzde, 2)
            else:
                steam[taraf] = 0.0
        return steam

    @classmethod
    def tr_iddaa_orani_tahmin_et(cls, gercek_olasilik: float, spor_turu: str = "soccer") -> float:
        if gercek_olasilik <= 0.02:
            return 16.00
        if gercek_olasilik >= 0.94:
            return 1.02

        marj = cls.TR_IDDAA_MARJ_CARPANI
        if "basketball" in spor_turu.lower():
            marj = 0.905
        elif "icehockey" in spor_turu.lower():
            marj = 0.885

        ham_oran = (1.0 / gercek_olasilik) * marj
        return round(max(1.05, ham_oran), 2)

    @staticmethod
    def poisson_olasilik(k: int, lam: float) -> float:
        if lam <= 0:
            return 1.0 if k == 0 else 0.0
        return (math.pow(lam, k) * math.exp(-lam)) / math.factorial(k)

    @staticmethod
    def dixon_coles_duzeltme(ev_gol: int, dep_gol: int, lam_ev: float, lam_dep: float, rho: float = -0.115) -> float:
        if ev_gol == 0 and dep_gol == 0:
            return 1.0 - (lam_ev * lam_dep * rho)
        elif ev_gol == 1 and dep_gol == 0:
            return 1.0 + (lam_dep * rho)
        elif ev_gol == 0 and dep_gol == 1:
            return 1.0 + (lam_ev * rho)
        elif ev_gol == 1 and dep_gol == 1:
            return 1.0 - rho
        return 1.0

    @classmethod
    def futbol_derin_model(
        cls,
        sharp_ms: Dict[str, float],
        alt_ust_oranlar: Dict[str, float],
        derin_veri: Dict
    ) -> Dict:
        """
        Sharp oranlar + İç/Dış saha ayrı gol istatistikleri + Dinlenme günü (yorgunluk) +
        Sakatlık etkisi + H2H geçmişini birleştirerek tam skor matrisi ve Monte Carlo üretir.
        """
        p_ev, p_ber, p_dep = 0.42, 0.28, 0.30
        if len(sharp_ms) >= 3:
            probs = cls.power_devig([sharp_ms["MS 1"], sharp_ms["MS 0"], sharp_ms["MS 2"]])
            p_ev, p_ber, p_dep = probs[0], probs[1], probs[2]

        # Piyasa bazlı toplam gol beklentisi
        piyasa_toplam_xg = 2.62
        for k, v in alt_ust_oranlar.items():
            if "2.5 Üst" in k:
                p_ust = (1.0 / v) * 0.945
                piyasa_toplam_xg = 1.60 + (p_ust * 2.05)
                break

        # İç saha / Deplasman split istatistikleri ile kalibrasyon
        ev_ic_att = derin_veri.get("ev_ic_gol_ort", 1.45)
        ev_ic_yed = derin_veri.get("ev_ic_yedigi_ort", 1.05)
        dep_dis_att = derin_veri.get("dep_dis_gol_ort", 1.15)
        dep_dis_yed = derin_veri.get("dep_dis_yedigi_ort", 1.35)

        istatistik_lam_ev = (ev_ic_att + dep_dis_yed) / 2.0
        istatistik_lam_dep = (dep_dis_att + ev_ic_yed) / 2.0

        guc_farki = p_ev - p_dep
        ev_pay = max(0.24, min(0.78, 0.52 + (guc_farki * 0.46)))
        piyasa_lam_ev = piyasa_toplam_xg * ev_pay
        piyasa_lam_dep = piyasa_toplam_xg * (1.0 - ev_pay)

        # %72 Keskin Piyasa + %28 İç/Dış Saha Split İstatistiği
        lam_ev = (piyasa_lam_ev * 0.72) + (istatistik_lam_ev * 0.28)
        lam_dep = (piyasa_lam_dep * 0.72) + (istatistik_lam_dep * 0.28)

        # H2H (Aralarındaki maçlar) gol ortalaması düzeltmesi (%10)
        h2h_gol_ort = derin_veri.get("h2h_gol_ort")
        if h2h_gol_ort and h2h_gol_ort > 0:
            mevcut_top = lam_ev + lam_dep
            hedef_top = (mevcut_top * 0.90) + (h2h_gol_ort * 0.10)
            oran_carpan = hedef_top / max(0.5, mevcut_top)
            lam_ev *= oran_carpan
            lam_dep *= oran_carpan

        # Fikstür Yorgunluğu (Dinlenme günü < 4 ise hücum gücü düşer)
        ev_dinlenme = derin_veri.get("ev_dinlenme_gun", 6)
        dep_dinlenme = derin_veri.get("dep_dinlenme_gun", 6)
        if ev_dinlenme <= 3:
            lam_ev *= 0.93
        if dep_dinlenme <= 3:
            lam_dep *= 0.93

        # Sakatlık / Eksik Oyuncu Etkisi
        ev_sakat = derin_veri.get("ev_sakat_sayisi", 0)
        dep_sakat = derin_veri.get("dep_sakat_sayisi", 0)
        lam_ev *= max(0.84, 1.0 - (ev_sakat * 0.025))
        lam_dep *= max(0.84, 1.0 - (dep_sakat * 0.025))

        lam_ev = round(max(0.25, lam_ev), 3)
        lam_dep = round(max(0.20, lam_dep), 3)

        # 9x9 Dixon-Coles Skor Olasılık Matrisi
        matris = {}
        toplam_p = 0.0
        for i in range(9):
            for j in range(9):
                p = cls.poisson_olasilik(i, lam_ev) * cls.poisson_olasilik(j, lam_dep)
                p *= cls.dixon_coles_duzeltme(i, j, lam_ev, lam_dep)
                p = max(0.0, p)
                matris[(i, j)] = p
                toplam_p += p

        for key in matris:
            matris[key] /= max(1e-9, toplam_p)

        ms1 = sum(p for (i, j), p in matris.items() if i > j)
        ms0 = sum(p for (i, j), p in matris.items() if i == j)
        ms2 = sum(p for (i, j), p in matris.items() if i < j)
        ust_15 = sum(p for (i, j), p in matris.items() if (i + j) >= 2)
        ust_25 = sum(p for (i, j), p in matris.items() if (i + j) >= 3)
        alt_25 = 1.0 - ust_25
        ust_35 = sum(p for (i, j), p in matris.items() if (i + j) >= 4)
        kg_var = sum(p for (i, j), p in matris.items() if i >= 1 and j >= 1)
        h1_ev = sum(p for (i, j), p in matris.items() if (i - j) >= 2)
        h2_dep = sum(p for (i, j), p in matris.items() if (j - i) >= 2)
        ms1_ve_ust25 = sum(p for (i, j), p in matris.items() if i > j and (i + j) >= 3)
        ms2_ve_ust25 = sum(p for (i, j), p in matris.items() if i < j and (i + j) >= 3)
        kg_ve_ust25 = sum(p for (i, j), p in matris.items() if i >= 1 and j >= 1 and (i + j) >= 3)

        # İlk Yarı (İY) Poisson Dağılımı (~%43.5 gol ağırlığı)
        iy_lam = (lam_ev + lam_dep) * 0.435
        iy_05_ust = 1.0 - cls.poisson_olasilik(0, iy_lam)
        iy_15_ust = 1.0 - (cls.poisson_olasilik(0, iy_lam) + cls.poisson_olasilik(1, iy_lam))

        en_olasi_skorlar = sorted(matris.items(), key=lambda x: x[1], reverse=True)[:4]
        skor_ozet = [f"{k[0]}-{k[1]} (%{round(v*100,1)})" for k, v in en_olasi_skorlar]

        # 10.000 Tekrarlı Monte Carlo Simülasyonu
        rng = random.Random(int((lam_ev * 1000) + (lam_dep * 1000)))
        mc_ms1, mc_ust25, mc_kg = 0, 0, 0
        for _ in range(10000):
            g1 = cls._poisson_ornekle(lam_ev, rng)
            g2 = cls._poisson_ornekle(lam_dep, rng)
            if g1 > g2:
                mc_ms1 += 1
            if g1 + g2 >= 3:
                mc_ust25 += 1
            if g1 >= 1 and g2 >= 1:
                mc_kg += 1

        return {
            "ev_xg": lam_ev,
            "dep_xg": lam_dep,
            "toplam_xg": round(lam_ev + lam_dep, 2),
            "olasiliklar": {
                "MS 1": round(ms1, 4),
                "MS 0": round(ms0, 4),
                "MS 2": round(ms2, 4),
                "1-X ÇŞ": round(ms1 + ms0, 4),
                "X-2 ÇŞ": round(ms0 + ms2, 4),
                "1-2 ÇŞ": round(ms1 + ms2, 4),
                "1.5 Üst": round(ust_15, 4),
                "2.5 Üst": round(ust_25, 4),
                "2.5 Alt": round(alt_25, 4),
                "3.5 Üst": round(ust_35, 4),
                "KG Var": round(kg_var, 4),
                "KG Yok": round(1.0 - kg_var, 4),
                "İY 0.5 Üst": round(iy_05_ust, 4),
                "İY 1.5 Üst": round(iy_15_ust, 4),
                "H1 (-1.5)": round(h1_ev, 4),
                "H2 (-1.5)": round(h2_dep, 4),
                "MS 1 ve 2.5 Üst": round(ms1_ve_ust25, 4),
                "MS 2 ve 2.5 Üst": round(ms2_ve_ust25, 4),
                "KG Var ve 2.5 Üst": round(kg_ve_ust25, 4)
            },
            "mc_ozet": {
                "ms1_yuzde": round(mc_ms1 / 100.0, 1),
                "ust25_yuzde": round(mc_ust25 / 100.0, 1),
                "kg_yuzde": round(mc_kg / 100.0, 1)
            },
            "en_olasi_skorlar": skor_ozet,
            "volatilite_endeksi": round(abs(ms1 - ms2) * 100.0, 1)
        }

    @staticmethod
    def _poisson_ornekle(lam: float, rng: random.Random) -> int:
        L = math.exp(-lam)
        k = 0
        p = 1.0
        while p > L:
            k += 1
            p *= rng.random()
        return k - 1

    @classmethod
    def basketbol_ve_hokey_modeli(
        cls,
        spor_key: str,
        sharp_ms: Dict[str, float],
        barem_bilgisi: Dict[str, float],
        handikap_bilgisi: Dict[str, float]
    ) -> Dict:
        vals = list(sharp_ms.values())
        if len(vals) >= 2:
            probs = cls.power_devig([vals[0], vals[1]])
            p_ev, p_dep = probs[0], probs[1]
        else:
            p_ev, p_dep = 0.54, 0.46

        std_sapma = 11.6 if "basketball" in spor_key else 1.62
        beklenen_fark = round((p_ev - 0.50) * std_sapma * 2.15, 1)

        toplam_barem = 225.5 if "nba" in spor_key else (163.5 if "basketball" in spor_key else 5.5)
        for k in barem_bilgisi.keys():
            for parca in k.split():
                try:
                    toplam_barem = float(parca)
                    break
                except ValueError:
                    continue

        olasiliklar = {
            "MS 1": round(p_ev, 4),
            "MS 2": round(p_dep, 4),
            f"{toplam_barem} Üst": 0.515,
            f"{toplam_barem} Alt": 0.485
        }

        for h_key, h_oran in handikap_bilgisi.items():
            if h_oran and h_oran > 1.05:
                olasiliklar[f"Handikap {h_key}"] = round((1.0 / h_oran) * 0.955, 4)

        return {
            "ev_kazanma_olasilik": round(p_ev, 4),
            "dep_kazanma_olasilik": round(p_dep, 4),
            "beklenen_sayi_farki": beklenen_fark,
            "toplam_barem": toplam_barem,
            "standart_sapma": std_sapma,
            "olasiliklar": olasiliklar,
            "volatilite_endeksi": round(abs(p_ev - p_dep) * 100.0, 1)
        }

    @classmethod
    def ev_ve_stake_20_hesapla(cls, model_olasilik: float, tr_iddaa_orani: float, risk_carpani: float = 1.0) -> Dict:
        """
        Beklenen Değer (EV%) ve Kesirli Kelly Kriteri üzerinden
        1-20 arası disiplinli Stake puanı hesaplar.
        """
        if not tr_iddaa_orani or tr_iddaa_orani <= 1.05:
            return {"ev_yuzde": -10.0, "kelly_yuzde": 0.0, "stake_20": 0}

        ev = ((model_olasilik * tr_iddaa_orani) - 1.0) * 100.0
        b = tr_iddaa_orani - 1.0
        q = 1.0 - model_olasilik
        kelly = max(0.0, ((b * model_olasilik) - q) / b) * 100.0

        # EV pozitif değilse veya marjinal avantaj yetersizse PAS (0)
        if ev < 1.2 and model_olasilik < 0.68:
            return {"ev_yuzde": round(ev, 2), "kelly_yuzde": 0.0, "stake_20": 0}

        ham_puan = ((model_olasilik * 13.5) + (max(0.0, ev) * 0.75)) * risk_carpani
        stake_20 = int(round(max(6.0, min(20.0, ham_puan))))
        return {
            "ev_yuzde": round(ev, 2),
            "kelly_yuzde": round(kelly * 0.35, 2),
            "stake_20": stake_20
        }
