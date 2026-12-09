from typing import Dict, List, Optional, Tuple
from analist_cekirdek.karakter_tanimlari import AnalistKarakterYoneticisi
from olasilik_motoru.devig_ve_piyasa import PiyasaOlasilikMotoru


class TaktikUnderdogGeceKasaFiltresi:
    """
    B-Grubu Uzman Analist Eleme Algoritmaları:
    4. Selim 'Taktik': Dinlenme günü yorgunluğu, kadro eksikleri ve iç/dış split analizi
    5. Bora 'Underdog': Yüksek oranlı (+2.15) asimetrik değer ve Shin insider avcısı
    6. Kaan 'Buzul': 23:45–08:45 TSİ gece seansı, NHL Puckline ve geç bülten uzmanı
    7. Hakan 'Kasa': %64+ olasılıklı, düşük entropili kurumsal banker portföy yöneticisi
    """

    @staticmethod
    def _piyasa_iddaa_orani_hesapla(
        mac: Dict,
        tercih: str,
        model_olasilik: float,
        edge_yuzde_sinyali: float
    ) -> float:
        """
        Modelin tespit ettiği saha/piyasa kenarını ayrıştırarak gerçekçi TR İddaa
        piyasa fiyatını hesaplar.
        """
        retail_ms = mac.get("retail_ms", {})
        sharp_ms = mac.get("sharp_ms", {})

        if tercih in retail_ms and float(retail_ms[tercih]) > 1.05:
            return round(max(1.12, float(retail_ms[tercih]) * 0.945), 2)

        if tercih in sharp_ms and float(sharp_ms[tercih]) > 1.05:
            return round(max(1.12, float(sharp_ms[tercih]) * 0.935), 2)

        goreceli_kenar = max(0.0, min(0.25, edge_yuzde_sinyali / 100.0))
        piyasa_olasilik = max(0.04, min(0.94, model_olasilik / (1.0 + goreceli_kenar)))
        adil_oran = 1.0 / piyasa_olasilik
        return round(max(1.12, adil_oran * 0.935), 2)

    @classmethod
    def _standart_degerlendir(
        cls,
        analist: Dict,
        mac: Dict,
        tercih: str,
        model_olasilik: float,
        market_tipi: str,
        teknik_not: str,
        edge_sinyali: float = 0.0,
        ek_skor: float = 0.0
    ) -> Optional[Dict]:
        """Analist oran, olasılık ve pozitif EV sınırlarına göre adayı doğrular."""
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
        if deger["ev_yuzde"] < analist["min_ev_yuzde"]:
            return None

        likidite_skoru = float(mac.get("likidite", {}).get("likidite_skoru", 60.0))
        entropi = float(mac.get("matematik", {}).get("piyasa_entropi", 90.0))
        kalite = (
            (deger["ev_yuzde"] * 2.3)
            + (model_olasilik * 17.5)
            + (likidite_skoru * 0.05)
            - (entropi * 0.04)
            + ek_skor
        )

        return {
            "mac_obj": mac,
            "tercih": tercih,
            "market_tipi": market_tipi,
            "model_olasilik": round(model_olasilik, 4),
            "model_olasilik_yuzde": round(model_olasilik * 100.0, 2),
            "iddaa_oran": iddaa_oran,
            "ev_yuzde": deger["ev_yuzde"],
            "edge_yuzde": deger["edge_yuzde"],
            "teknik_not": teknik_not,
            "kalite_skoru": round(kalite, 3)
        }

    @classmethod
    def selim_taktik_filtrele(cls, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """
        Selim 'Taktik': Dinlenme günü farkı, kadro sakatlıkları ve taktik oyun
        kimliğinin yarattığı saha içi üstünlüğü hedefleyen futbol seçimleri yapar.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("selim_taktik")
        if not analist:
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None

        for m in maclar:
            if not AnalistKarakterYoneticisi.brans_uygun_mu(analist, m["brans"]):
                continue

            dv = m.get("derin_veri", {})
            olas = m.get("matematik", {}).get("olasiliklar", {})
            ev_din = int(dv.get("ev_dinlenme_gun", 5))
            dep_din = int(dv.get("dep_dinlenme_gun", 5))
            ev_sak = int(dv.get("ev_sakat_sayisi", 1))
            dep_sak = int(dv.get("dep_sakat_sayisi", 1))
            taktik_kod = dv.get("taktik_profil", {}).get("kod", "DENGELI_TAKTIK")

            aday_tercihler: List[Tuple[str, float, float, str]] = []
            ev_avantaj = max(0, (ev_din - dep_din)) + max(0, (dep_sak - ev_sak))
            dep_avantaj = max(0, (dep_din - ev_din)) + max(0, (ev_sak - dep_sak))

            if ev_avantaj >= 2:
                aday_tercihler.append(("MS 1", ev_avantaj * 3.8, 2.2, "Ev sahibi dinlenme/kadro avantajı"))
                aday_tercihler.append(("1-X ÇŞ", ev_avantaj * 3.2, 1.5, "Ev sahibi yenilmezlik taktik koruması"))
            if dep_avantaj >= 2:
                aday_tercihler.append(("MS 2", dep_avantaj * 3.8, 2.2, "Deplasman dinlenme/kadro avantajı"))
                aday_tercihler.append(("X-2 ÇŞ", dep_avantaj * 3.2, 1.5, "Deplasman yenilmezlik taktik koruması"))
            if taktik_kod == "YUKSEK_TEMPO_GECIS":
                aday_tercihler.append(("KG Var", 11.5, 1.9, "Yüksek tempo geçiş oyunu eşleşmesi"))
                aday_tercihler.append(("2.5 Üst", 11.0, 1.8, "Açık geçiş temposu gol beklentisi"))
            elif taktik_kod == "KAPALI_SAVUNMA_BLOK":
                aday_tercihler.append(("2.5 Alt", 11.5, 1.9, "Düşük blok kapalı savunma satrancı"))

            if not aday_tercihler:
                continue

            en_iyi_mac = None
            for tercih, edge_sinyal, bonus, sebep in aday_tercihler:
                p_model = float(olas.get(tercih, 0.0))
                teknik = (
                    f"{sebep} | Dinlenme: {ev_din}g vs {dep_din}g | "
                    f"Eksik: {ev_sak} vs {dep_sak} | Form: {dv.get('ev_form_puani')}-{dv.get('dep_form_puani')}"
                )
                paket = cls._standart_degerlendir(
                    analist, m, tercih, p_model, "ana", teknik,
                    edge_sinyali=edge_sinyal, ek_skor=bonus
                )
                if paket:
                    if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                        en_yuksek_ev = paket["ev_yuzde"]
                    if not en_iyi_mac or paket["kalite_skoru"] > en_iyi_mac["kalite_skoru"]:
                        en_iyi_mac = paket

            if en_iyi_mac:
                adaylar.append(en_iyi_mac)

        adaylar.sort(key=lambda x: x["kalite_skoru"], reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def bora_underdog_filtrele(cls, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """
        Bora 'Underdog': Halkın favori yanlılığı nedeniyle aşırı fiyatlanmış
        2.15+ oranlı sürpriz ve handikap fırsatlarını (+%3.2 EV eşiğiyle) seçer.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("bora_underdog")
        if not analist:
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None
        hedef_marketler = [
            "MS 2", "MS 0", "MS 1", "H1 (-1.5)", "H2 (-1.5)",
            "MS 1 ve KG Var", "MS 2 ve KG Var", "60 Dk MS 0", "Puckline Dep (-1.5)"
        ]

        for m in maclar:
            mat = m.get("matematik", {})
            olas = mat.get("olasiliklar", {})
            shin_z = float(mat.get("shin_z", 0.0))
            steam_fark = float(m.get("steam_endeksi", {}).get("en_yuksek_steam", 0.0))

            if shin_z < 0.012 and steam_fark < 0.9:
                continue

            en_iyi_mac = None
            for mkt in hedef_marketler:
                p_model = float(olas.get(mkt, 0.0))
                if p_model <= 0.0:
                    continue

                mkt_tip = "kombine" if "ve" in mkt else "ana"
                edge_sinyal = (shin_z * 320.0) + (steam_fark * 4.0)
                teknik = (
                    f"Asimetrik Değer Taraması | Shin Insider Z: {shin_z} | "
                    f"Entropi: {mat.get('piyasa_entropi', 95)}"
                )
                paket = cls._standart_degerlendir(
                    analist, m, mkt, p_model, mkt_tip, teknik,
                    edge_sinyali=edge_sinyal, ek_skor=(shin_z * 25.0)
                )
                if paket:
                    if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                        en_yuksek_ev = paket["ev_yuzde"]
                    if not en_iyi_mac or paket["ev_yuzde"] > en_iyi_mac["ev_yuzde"]:
                        en_iyi_mac = paket

            if en_iyi_mac:
                adaylar.append(en_iyi_mac)

        adaylar.sort(key=lambda x: x["ev_yuzde"], reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def kaan_buzul_filtrele(cls, maclar: List[Dict], kusak: str) -> Tuple[List[Dict], Optional[float]]:
        """
        Kaan 'Buzul': Yalnızca 23:45–08:45 TSİ gece seansında NHL buz hokeyi ve
        Amerika/Asya gece bültenlerinden seçim yapar; gündüz kuşağını PAS geçer.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("kaan_buzul")
        if not analist or not AnalistKarakterYoneticisi.kusak_uygun_mu(analist, kusak):
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None

        for m in maclar:
            if not AnalistKarakterYoneticisi.brans_uygun_mu(analist, m["brans"]):
                continue

            mat = m.get("matematik", {})
            olas = mat.get("olasiliklar", {})
            toplam_proj = float(mat.get("toplam_xg", 5.8))
            barem = float(mat.get("toplam_barem", 5.5))
            steam_fark = float(m.get("steam_endeksi", {}).get("en_yuksek_steam", 0.0))
            brans_bonusu = 2.8 if m["brans"] == "buz_hokeyi" else 0.4

            en_iyi_mac = None
            for mkt, p_val in olas.items():
                p_model = float(p_val)
                if p_model < analist["min_olasilik"]:
                    continue

                edge_sinyal = (abs(toplam_proj - barem) * 14.0) + (steam_fark * 4.5)
                teknik = (
                    f"Gece Vardiya ({m['saat_tr']} TSİ) | Branş: {m['brans'].upper()} | "
                    f"Likidite: {m.get('likidite', {}).get('likidite_skoru', 65)}"
                )
                paket = cls._standart_degerlendir(
                    analist, m, mkt, p_model, "ana", teknik,
                    edge_sinyali=edge_sinyal, ek_skor=brans_bonusu
                )
                if paket:
                    if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                        en_yuksek_ev = paket["ev_yuzde"]
                    if not en_iyi_mac or paket["kalite_skoru"] > en_iyi_mac["kalite_skoru"]:
                        en_iyi_mac = paket

            if en_iyi_mac:
                adaylar.append(en_iyi_mac)

        adaylar.sort(key=lambda x: x["kalite_skoru"], reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def hakan_kasa_filtrele(cls, maclar: List[Dict]) -> Tuple[List[Dict], Optional[float]]:
        """
        Hakan 'Kasa': %64+ gerçekleşme olasılıklı, düşük entropili (<=91) ve
        yüksek likiditeli maksimum 2 maçlık ana kasa kuponu oluşturur.
        """
        analist = AnalistKarakterYoneticisi.analist_bul("hakan_kasa")
        if not analist:
            return [], None

        adaylar: List[Dict] = []
        en_yuksek_ev: Optional[float] = None
        guvenli_marketler = [
            "MS 1", "MS 2", "1-X ÇŞ", "X-2 ÇŞ", "1.5 Üst",
            "Ev (+1.5 Handikap)", "Dep (+1.5 Handikap)", "3.5 Alt"
        ]

        for m in maclar:
            if not AnalistKarakterYoneticisi.brans_uygun_mu(analist, m["brans"]):
                continue

            likidite_skor = float(m.get("likidite", {}).get("likidite_skoru", 0.0))
            entropi = float(m.get("matematik", {}).get("piyasa_entropi", 100.0))
            if likidite_skor < 64.0 or entropi > 91.5:
                continue

            olas = m.get("matematik", {}).get("olasiliklar", {})
            steam_fark = float(m.get("steam_endeksi", {}).get("en_yuksek_steam", 0.0))
            en_iyi_mac = None
            for mkt in guvenli_marketler:
                p_model = float(olas.get(mkt, 0.0))
                if p_model < analist["min_olasilik"]:
                    continue

                edge_sinyal = ((p_model - 0.60) * 42.0) + (steam_fark * 3.5)
                teknik = (
                    f"Kurumsal Koruma | Olasılık: %{round(p_model*100, 1)} | "
                    f"Entropi: {entropi} | Likidite: {likidite_skor}"
                )
                paket = cls._standart_degerlendir(
                    analist, m, mkt, p_model, "ana", teknik,
                    edge_sinyali=edge_sinyal, ek_skor=(p_model * 8.0)
                )
                if paket:
                    if en_yuksek_ev is None or paket["ev_yuzde"] > en_yuksek_ev:
                        en_yuksek_ev = paket["ev_yuzde"]
                    if not en_iyi_mac or paket["model_olasilik"] > en_iyi_mac["model_olasilik"]:
                        en_iyi_mac = paket

            if en_iyi_mac:
                adaylar.append(en_iyi_mac)

        adaylar.sort(key=lambda x: (x["model_olasilik"], x["ev_yuzde"]), reverse=True)
        return adaylar[:analist["max_mac"]], en_yuksek_ev

    @classmethod
    def grup_b_analist_calistir(
        cls,
        analist_id: str,
        maclar: List[Dict],
        kusak: str
    ) -> Tuple[List[Dict], Optional[float]]:
        """B-Grubu analist ID'sine göre ilgili filtreyi yönlendirir."""
        if analist_id == "selim_taktik":
            return cls.selim_taktik_filtrele(maclar)
        if analist_id == "bora_underdog":
            return cls.bora_underdog_filtrele(maclar)
        if analist_id == "kaan_buzul":
            return cls.kaan_buzul_filtrele(maclar, kusak)
        if analist_id == "hakan_kasa":
            return cls.hakan_kasa_filtrele(maclar)
        return [], None
