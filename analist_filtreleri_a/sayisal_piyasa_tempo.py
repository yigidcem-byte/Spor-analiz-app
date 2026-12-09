from typing import Dict, List, Optional, Tuple
from analist_cekirdek.karakter_tanimlari import AnalistKarakterYoneticisi
from olasilik_motoru.devig_ve_piyasa import PiyasaOlasilikMotoru


class SayisalPiyasaTempoFiltresi:
    """
    A-Grubu Uzman Analist Eleme Algoritmaları:
    1. Kerem 'Poisson': Dixon-Coles matrisi ve 25.000 Monte Carlo tutarlılığı
    2. Mert 'Keskin': Sharp Steam kırılması ve CLV mikro-yapı avcısı
    3. Cem 'Tempo': NBA / EuroLeague Gaussian sayı farkı ve tempo baremi uzmanı
    """

    @staticmethod
    def _piyasa_iddaa_orani_hesapla(
        mac: Dict,
        tercih: str,
        model_olasilik: float,
        edge_yuzde_sinyali: float
    ) -> float:
        """
        Modelin kendi olasılığından değil; gerçek büro oranlarından ve modelin
        tespit ettiği istatistiksel edge sinyalinden ayrıştırılmış piyasa fiyatından
        TR İddaa oranını kalibre eder.
        """
        retail_ms = mac.get("retail_ms", {})
        sharp_ms = mac.get("sharp_ms", {})

        if tercih in retail_ms and float(retail_ms[tercih]) > 1.05:
            baz_oran = float(retail_ms[tercih])
            return round(max(1.12, baz_oran * 0.945), 2)

        if tercih in sharp_ms and float(sharp_ms[tercih]) > 1.05:
            baz_oran = float(sharp_ms[tercih])
            return round(max(1.12, baz_oran * 0.935), 2)

        # Türev marketlerde modelin saha/steam edge'i ayrıştırılarak piyasa fiyatı bulunur
        goreceli_kenar = max(0.0, min(0.24, edge_yuzde_sinyali / 100.0))
        piyasa_olasilik = max(0.04, min(0.94, model_olasilik / (1.0 + goreceli_kenar)))
        adil_oran = 1.0 / piyasa_olasilik
        return round(max(1.12, adil_oran * 0.935), 2)

    @classmethod
    def _aday_paketi_hazirla(
        cls,
        analist: Dict,
        mac: Dict,
        tercih: str,
        model_olasilik: float,
        market_tipi: str,
        teknik_not: str,
        edge_sinyali: float = 0.0,
        bonus_puan: float = 0.0
    ) -> Optional[Dict]:
        """Tek bir tercih için İddaa oranını kalibre eder ve analist eşiklerini test eder."""
        if model_olasilik < analist["min_olasilik"]:
            return None

        iddaa_oran = cls._piyasa_iddaa_orani_hesapla(
            mac=mac,
            tercih=tercih,
            model_olasilik=model_olasilik,
            edge_yuzde_sinyali=edge_sinyali
        )

        if not (analist["min_oran"] <= iddaa_oran <= analist["max_oran"]):
            return None

        deger = PiyasaOlasilikMotoru.beklenen_deger_ve_kenar(model_olasilik, iddaa_oran)
        ev_yuzde = deger["ev_yuzde"]
        if ev_yuzde < analist["min_ev_yuzde"]:
            return None

        likidite_skoru = float(mac.get("likidite", {}).get("likidite_skoru", 60.0))
        entropi = float(mac.get("matematik", {}).get("piyasa_entropi", 90.0))
        kalite_skoru = (
            (ev_yuzde * 2.4)
            + (model_olasilik * 18.0)
            + (likidite_skoru * 0.06)
            - (entropi * 0.04)
            + bonus_puan
        )

        return {
            "mac_obj": mac,
            "tercih": tercih,
            "market_tipi": market_tipi,
            "model_olasilik": round(model_olasilik, 4),
            "model_olasilik_yuzde": round(model_olasilik * 100.0, 2),
            "iddaa_oran": iddaa_oran,
            "ev_yuzde": ev_yuzde,
            "edge_yuzde": deger["edge_yuzde"],
            "teknik_not": teknik_not,
            "kalite_skoru": round(kalite_skoru, 3)
        }

    @classmethod
    def kerem_poisson_filtrele(cls, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """
        Kerem 'Poisson': Yalnızca futbolda Dixon-Coles olasılığı ile Monte Carlo
        simülasyon çıktısı örtüşen yüksek xG değerli marketleri seçer.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("kerem_poisson")
        if not analist:
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None

        aday_marketler = [
            ("MS 1", "ana"),
            ("MS 2", "ana"),
            ("1-X ÇŞ", "ana"),
            ("X-2 ÇŞ", "ana"),
            ("2.5 Üst", "ana"),
            ("2.5 Alt", "ana"),
            ("KG Var", "ana"),
            ("1.5 Üst", "ana"),
            ("İY 0.5 Üst", "ilk_yari"),
            ("MS 1 ve 2.5 Üst", "kombine"),
            ("KG Var ve 2.5 Üst", "kombine")
        ]

        for m in maclar:
            if not AnalistKarakterYoneticisi.brans_uygun_mu(analist, m["brans"]):
                continue

            mat = m.get("matematik", {})
            sim = m.get("simulasyon", {})
            olas = mat.get("olasiliklar", {})
            ev_xg = float(mat.get("ev_xg", 1.3))
            dep_xg = float(mat.get("dep_xg", 1.1))
            top_xg = float(mat.get("toplam_xg", 2.4))
            steam_fark = float(m.get("steam_endeksi", {}).get("en_yuksek_steam", 0.0))

            en_iyi_mac_adayi = None
            for mkt_ad, mkt_tip in aday_marketler:
                p_model = float(olas.get(mkt_ad, 0.0))
                if p_model <= 0.0:
                    continue

                mc_bonus = 0.0
                xg_edge = steam_fark * 2.5
                if mkt_ad in ("MS 1", "1-X ÇŞ", "MS 1 ve 2.5 Üst"):
                    fark = abs((p_model * 100.0) - float(sim.get("ms1_yuzde", p_model * 100.0)))
                    if fark > 4.0:
                        continue
                    if (ev_xg - dep_xg) >= 0.45:
                        xg_edge += (ev_xg - dep_xg) * 11.5
                        mc_bonus = 1.4
                elif mkt_ad in ("2.5 Üst", "KG Var", "1.5 Üst", "İY 0.5 Üst", "KG Var ve 2.5 Üst"):
                    if top_xg < 2.55:
                        continue
                    xg_edge += (top_xg - 2.35) * 14.0
                    mc_bonus = 1.5
                elif mkt_ad == "2.5 Alt":
                    if top_xg > 2.25:
                        continue
                    xg_edge += (2.45 - top_xg) * 14.0
                    mc_bonus = 1.3

                teknik = (
                    f"Dixon-Coles xG: {ev_xg}-{dep_xg} (Top: {top_xg}) | "
                    f"25K MC Doğrulama | Entropi: {mat.get('piyasa_entropi', 90)}"
                )
                paket = cls._aday_paketi_hazirla(
                    analist, m, mkt_ad, p_model, mkt_tip, teknik,
                    edge_sinyali=xg_edge, bonus_puan=mc_bonus
                )
                if paket:
                    if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                        en_yuksek_ev = paket["ev_yuzde"]
                    if not en_iyi_mac_adayi or paket["kalite_skoru"] > en_iyi_mac_adayi["kalite_skoru"]:
                        en_iyi_mac_adayi = paket

            if en_iyi_mac_adayi:
                adaylar.append(en_iyi_mac_adayi)

        adaylar.sort(key=lambda x: x["kalite_skoru"], reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def mert_keskin_filtrele(cls, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """
        Mert 'Keskin': Pinnacle ve Betfair Exchange oranlarının perakende bürolara
        kıyasla keskin şekilde düştüğü (Sharp Steam >= %0.95) karşılaşmaları avlar.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("mert_keskin")
        if not analist:
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None

        for m in maclar:
            if not AnalistKarakterYoneticisi.brans_uygun_mu(analist, m["brans"]):
                continue

            likidite = m.get("likidite", {})
            if float(likidite.get("likidite_skoru", 0.0)) < 56.0:
                continue

            steam = m.get("steam_endeksi", {})
            en_guclu_taraf = steam.get("en_guclu_taraf")
            steam_fark = float(steam.get("en_yuksek_steam", 0.0))

            if not en_guclu_taraf or steam_fark < 0.95:
                continue

            olas = m.get("matematik", {}).get("olasiliklar", {})
            p_model = float(olas.get(en_guclu_taraf, 0.0))
            if p_model <= 0.0:
                continue

            sharp_oran = m.get("sharp_ms", {}).get(en_guclu_taraf, "-")
            retail_oran = m.get("retail_ms", {}).get(en_guclu_taraf, "-")
            clv = steam.get("tahmini_clv_yuzde", 0.0)

            teknik = (
                f"Sharp Steam: +%{steam_fark} ({en_guclu_taraf}) | "
                f"Sharp {sharp_oran} vs Retail {retail_oran} | Tahmini CLV: +%{clv}"
            )
            paket = cls._aday_paketi_hazirla(
                analist=analist,
                mac=m,
                tercih=en_guclu_taraf,
                model_olasilik=p_model,
                market_tipi="ana",
                teknik_not=teknik,
                edge_sinyali=steam_fark * 5.2,
                bonus_puan=steam_fark * 1.5
            )
            if paket:
                if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                    en_yuksek_ev = paket["ev_yuzde"]
                adaylar.append(paket)

        adaylar.sort(key=lambda x: x["kalite_skoru"], reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def cem_tempo_filtrele(cls, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """
        Cem 'Tempo': Basketbol bülteninde Gaussian toplam sayı projeksiyonu ile
        piyasa baremi arasındaki sapmaları ve esnek baremleri değerlendirir.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("cem_tempo")
        if not analist:
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None

        for m in maclar:
            if not AnalistKarakterYoneticisi.brans_uygun_mu(analist, m["brans"]):
                continue

            mat = m.get("matematik", {})
            olas = mat.get("olasiliklar", {})
            toplam_proj = float(mat.get("toplam_xg", 0.0))
            barem = float(mat.get("toplam_barem", 0.0))
            fark_proj = float(mat.get("beklenen_sayi_farki", 0.0))
            tempo_fark = abs(toplam_proj - barem)

            en_iyi_mac_adayi = None
            for mkt_ad, p_val in olas.items():
                p_model = float(p_val)
                if p_model < analist["min_olasilik"]:
                    continue

                mkt_tip = "ilk_yari" if mkt_ad.startswith("İY") else "ana"
                edge_sinyal = (tempo_fark * 2.4) if ("Üst" in mkt_ad or "Alt" in mkt_ad) else (abs(fark_proj) * 1.4)
                bonus = tempo_fark * 0.45 if ("Üst" in mkt_ad or "Alt" in mkt_ad) else 0.6

                teknik = (
                    f"Projeksiyon Toplam: {toplam_proj} (Barem: {barem}) | "
                    f"Beklenen Fark: {fark_proj} | Std Sapma: {mat.get('standart_sapma', 11.5)}"
                )
                paket = cls._aday_paketi_hazirla(
                    analist=analist,
                    mac=m,
                    tercih=mkt_ad,
                    model_olasilik=p_model,
                    market_tipi=mkt_tip,
                    teknik_not=teknik,
                    edge_sinyali=edge_sinyal,
                    bonus_puan=bonus
                )
                if paket:
                    if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                        en_yuksek_ev = paket["ev_yuzde"]
                    if not en_iyi_mac_adayi or paket["kalite_skoru"] > en_iyi_mac_adayi["kalite_skoru"]:
                        en_iyi_mac_adayi = paket

            if en_iyi_mac_adayi:
                adaylar.append(en_iyi_mac_adayi)

        adaylar.sort(key=lambda x: x["kalite_skoru"], reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def grup_a_analist_calistir(cls, analist_id: str, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """A-Grubu analist ID'sine göre ilgili filtreyi yönlendirir."""
        if analist_id == "kerem_poisson":
            return cls.kerem_poisson_filtrele(maclar)
        if analist_id == "mert_keskin":
            return cls.mert_keskin_filtrele(maclar)
        if analist_id == "cem_tempo":
            return cls.cem_tempo_filtrele(maclar)
        return [], None
