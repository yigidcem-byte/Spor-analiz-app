import math
from typing import Dict, List
from cekirdek.ayarlar_ve_sabitler import RISK_YONETIM_KURALLARI, ZAMAN_KUSAKLARI
from analist_cekirdek.karakter_tanimlari import AnalistKarakterYoneticisi
from analist_filtreleri_a.sayisal_piyasa_tempo import SayisalPiyasaTempoFiltresi
from analist_filtreleri_b.taktik_underdog_gece_kasa import TaktikUnderdogGeceKasaFiltresi
from monte_carlo.stokastik_motor import StokastikSimulasyonMotoru


class KasaVeRiskYoneticisi:
    """
    Kurumsal Kasa Yönetimi, Kesirli Kelly ve 1–20 Disiplinli Stake Motoru:
    - Tekil karşılaşmalar için Kesirli Kelly (Fractional Kelly) ve 1–20 güven skoru
    - 1 ila 3 maçlık kuponlarda kovaryans ve çoklu ayak varyans düzeltmesi
    - 25.000 tekrarlı Monte Carlo kupon stres testi (Sharpe benzeri risk/getiri skoru)
    - Analistin minimum kupon stake eşiğini (min_kupon_stake) geçemeyen kuşağı PAS çevirme
    """

    @staticmethod
    def tekil_kelly_ve_stake_hesapla(
        model_olasilik: float,
        iddaa_oran: float,
        ev_yuzde: float,
        risk_carpani: float = 1.0,
        likidite_skoru: float = 65.0
    ) -> Dict:
        """
        Tam Kelly formülü f* = (b*p - q) / b üzerinden %35 kesirli Kelly önerisi
        ve 1–20 ölçeğinde disiplinli tekil güven puanı üretir.
        """
        if iddaa_oran <= 1.02 or model_olasilik <= 0.02:
            return {"kelly_yuzde": 0.0, "mac_stake_20": 0}

        b = iddaa_oran - 1.0
        q = 1.0 - model_olasilik
        tam_kelly = max(0.0, ((b * model_olasilik) - q) / b)
        kesirli_kelly = min(
            RISK_YONETIM_KURALLARI["max_kelly_kesri"] * 100.0,
            tam_kelly * RISK_YONETIM_KURALLARI["max_kelly_kesri"] * 100.0
        )

        # +EV doğrulaması geçmiş adaylar için 1–20 kurumsal disiplin ölçeği
        baz_disiplin = 6.2
        olasilik_katkisi = model_olasilik * 7.5
        ev_katkisi = max(0.0, min(6.5, ev_yuzde * 0.95))
        likidite_bonusu = ((likidite_skoru - 60.0) / 40.0) * 1.2

        ham_puan = (baz_disiplin + olasilik_katkisi + ev_katkisi + likidite_bonusu) * risk_carpani
        mac_stake = int(round(max(1.0, min(20.0, ham_puan))))

        return {
            "kelly_yuzde": round(kesirli_kelly, 2),
            "mac_stake_20": mac_stake
        }

    @staticmethod
    def _portfoy_varyans_cezasi(secimler: List[Dict]) -> float:
        """
        Kupon içindeki maç sayısı arttıkça ve aynı lig/aynı gün korelasyonu
        oluştukça 20 üzerinden toplam stake'ten düşülecek risk cezasını hesaplar.
        """
        n = len(secimler)
        if n <= 1:
            return 0.0

        temel_ceza = (n - 1) * float(RISK_YONETIM_KURALLARI["kombine_korelasyon_cezasi"])
        ligler = [s["mac_obj"].get("sport_key", "") for s in secimler]
        ayni_lig_farki = n - len(set(ligler))
        korelasyon_ek = ayni_lig_farki * 0.45

        return round(temel_ceza + korelasyon_ek, 2)

    @classmethod
    def kupon_paketi_olustur(
        cls,
        analist: Dict,
        kusak: str,
        secilen_adaylar: List[Dict],
        taranan_mac_sayisi: int,
        en_yakin_ev: float = None
    ) -> Dict:
        """
        Seçilen 1–3 aday maçı birleştirir, 20 üzerinden kupon stake hesaplar;
        eğer kupon stake analistin disiplin eşiğinin altındaysa PAS raporu döndürür.
        """
        kusak_baslik = ZAMAN_KUSAKLARI[kusak]["baslik"]

        if not secilen_adaylar:
            return AnalistKarakterYoneticisi.pas_raporu_uret(
                analist=analist,
                kusak=kusak,
                kusak_baslik=kusak_baslik,
                taranan_mac_sayisi=taranan_mac_sayisi,
                en_yakin_ev=en_yakin_ev
            )

        islenmis_secimler: List[Dict] = []
        toplam_oran = 1.0

        for aday in secilen_adaylar:
            m = aday["mac_obj"]
            likidite_skoru = float(m.get("likidite", {}).get("likidite_skoru", 65.0))
            kasa_hesap = cls.tekil_kelly_ve_stake_hesapla(
                model_olasilik=aday["model_olasilik"],
                iddaa_oran=aday["iddaa_oran"],
                ev_yuzde=aday["ev_yuzde"],
                risk_carpani=float(analist.get("risk_carpani", 1.0)),
                likidite_skoru=likidite_skoru
            )
            aday["kelly_yuzde"] = kasa_hesap["kelly_yuzde"]
            aday["mac_stake_20"] = kasa_hesap["mac_stake_20"]
            toplam_oran *= aday["iddaa_oran"]
            islenmis_secimler.append(aday)

        toplam_oran = round(toplam_oran, 2)
        ortalama_ev = round(sum(x["ev_yuzde"] for x in islenmis_secimler) / len(islenmis_secimler), 2)
        ort_tekil_stake = sum(x["mac_stake_20"] for x in islenmis_secimler) / len(islenmis_secimler)
        ceza = cls._portfoy_varyans_cezasi(islenmis_secimler)

        kupon_stake = int(round(max(1.0, min(20.0, ort_tekil_stake - ceza))))

        if kupon_stake < int(analist["min_kupon_stake"]):
            pas_paketi = AnalistKarakterYoneticisi.pas_raporu_uret(
                analist=analist,
                kusak=kusak,
                kusak_baslik=kusak_baslik,
                taranan_mac_sayisi=taranan_mac_sayisi,
                en_yakin_ev=ortalama_ev
            )
            pas_paketi["pas_nedeni"] = (
                f"Aday taramasında {len(islenmis_secimler)} karşılaşma (+%{ortalama_ev} ort. EV) bulunsa da "
                f"varyans düzeltmeli {kupon_stake}/20 kupon güveni, {analist['min_kupon_stake']}/20 disiplin "
                f"eşiğimin altında kaldı. {analist['pas_sozu']}"
            )
            return pas_paketi

        stres_testi = StokastikSimulasyonMotoru.kombine_kupon_stres_testi(
            secimler=islenmis_secimler,
            stake_20=kupon_stake
        )

        return {
            "durum": "AKTIF",
            "kusak": kusak
