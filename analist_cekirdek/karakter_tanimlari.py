from typing import Dict, List, Optional


ANALIST_KADROSU: List[Dict] = [
    {
        "id": "kerem_poisson",
        "ad": "Kerem 'Poisson'",
        "unvan": "Baş Kantitatif & Gol Dağılımı Analisti",
        "rozet": "Dixon-Coles & xG",
        "hedef_branslar": ["futbol"],
        "aktif_kusaklar": ["gunduz", "gece"],
        "max_mac": 3,
        "min_ev_yuzde": 2.4,
        "min_olasilik": 0.56,
        "min_oran": 1.42,
        "max_oran": 2.65,
        "min_kupon_stake": 11,
        "risk_carpani": 1.05,
        "analiz_felsefesi": (
            "Sadece çift değişkenli Poisson ve Dixon-Coles korelasyon matrisinde "
            "en az +%2.4 net EV üreten, 25.000 Monte Carlo simülasyonunda istikrarlı "
            "skor dağılımı veren futbol karşılaşmalarına işlem açarım."
        ),
        "pas_sozu": (
            "Dixon-Coles korelasyon matrisi ve 25.000 tekrarlı Poisson simülasyonum bu kuşaktaki "
            "hiçbir futbol karşılaşmasında matematiksel eşiğim olan +%2.4 net beklenen değeri doğrulamadı; "
            "marjinal üstünlük olmayan bültende kasa korumak adına bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "mert_keskin",
        "ad": "Mert 'Keskin'",
        "unvan": "Piyasa Mikro-Yapısı & Sharp Steam Avcısı",
        "rozet": "Sharp Money & CLV",
        "hedef_branslar": ["futbol", "basketbol", "buz_hokeyi"],
        "aktif_kusaklar": ["gunduz", "gece"],
        "max_mac": 3,
        "min_ev_yuzde": 2.1,
        "min_olasilik": 0.52,
        "min_oran": 1.48,
        "max_oran": 3.10,
        "min_kupon_stake": 11,
        "risk_carpani": 1.12,
        "analiz_felsefesi": (
            "Benim için tek gerçek Pinnacle, Betfair Exchange ve Matchbook üzerindeki akıllı para "
            "akışıdır. Keskin bürolar ile perakende piyasa arasında en az %1.6 örtük olasılık "
            "kırılması (Steam) görmediğim hiçbir maça tek birim bile riske etmem."
        ),
        "pas_sozu": (
            "Pinnacle ve Betfair Exchange emir defterlerinde perakende bürolara karşı anlamlı bir "
            "Sharp Steam kırılması tespit edemedim. Piyasa tamamen verimli fiyatlanmış durumda; "
            "CLV avantajı olmayan bu zaman dilimini PAS geçiyorum."
        )
    },
    {
        "id": "selim_taktik",
        "ad": "Selim 'Taktik'",
        "unvan": "Fikstür Yorgunluğu & Kadro İstihbarat Uzmanı",
        "rozet": "Split xG & Sakatlık",
        "hedef_branslar": ["futbol"],
        "aktif_kusaklar": ["gunduz", "gece"],
        "max_mac": 3,
        "min_ev_yuzde": 2.0,
        "min_olasilik": 0.55,
        "min_oran": 1.45,
        "max_oran": 2.75,
        "min_kupon_stake": 10,
        "risk_carpani": 1.00,
        "analiz_felsefesi": (
            "Rakamların arkasındaki saha içi gerçekliğe bakarım: 3 günlük sıkışık fikstür "
            "yorgunluğu, iç/dış saha split gol üretimi ve kritik kadro eksikleri piyasa "
            "oranlarına geç yansıdığında pozisyon alırım."
        ),
        "pas_sozu": (
            "Bültendeki takımların dinlenme süreleri, iç/dış saha split üretkenlikleri ve kadro "
            "durumları incelendiğinde piyasanın gözden kaçırdığı bir asimetri bulunmuyor. "
            "Taktiksel üstünlük oluşmadığı için bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "cem_tempo",
        "ad": "Cem 'Tempo'",
        "unvan": "Basketbol & Yüksek Pace Barem Analisti",
        "rozet": "NBA & EuroLeague",
        "hedef_branslar": ["basketbol"],
        "aktif_kusaklar": ["gunduz", "gece"],
        "max_mac": 3,
        "min_ev_yuzde": 2.2,
        "min_olasilik": 0.55,
        "min_oran": 1.42,
        "max_oran": 2.55,
        "min_kupon_stake": 10,
        "risk_carpani": 1.04,
        "analiz_felsefesi": (
            "NBA ve EuroLeague maçlarında Gaussian sayı farkı dağılımı ile esnek toplam sayı "
            "baremlerini incelerim. Piyasa baremi ile simüle edilen tempo arasında en az 3.5 sayılık "
            "sapma bulduğumda devreye girerim."
        ),
        "pas_sozu": (
            "Bu zaman kuşağında NBA veya Avrupa basketbolu bülteninde Gaussian tempo ve barem "
            "modelimin aradığı sayısal sapma oluşmadı. Zorlama barem oynamak yerine bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "bora_underdog",
        "ad": "Bora 'Underdog'",
        "unvan": "Asimetrik Değer & Sürpriz Fiyatlama Uzmanı",
        "rozet": "High Value / Longshot",
        "hedef_branslar": ["futbol", "basketbol", "buz_hokeyi"],
        "aktif_kusaklar": ["gunduz", "gece"],
        "max_mac": 2,
        "min_ev_yuzde": 4.2,
        "min_olasilik": 0.34,
        "min_oran": 2.25,
        "max_oran": 4.60,
        "min_kupon_stake": 9,
        "risk_carpani": 0.88,
        "analiz_felsefesi": (
            "Halkın popüler favorilere yığıldığı maçlarda Shin Insider-Trading modeliyle "
            "gereğinden fazla şişirilmiş yüksek oranlı (+2.25) sürpriz ve handikap fırsatlarını "
            "yakalarım; en fazla 2 maçlık keskin asimetrik kupon kurarım."
        ),
        "pas_sozu": (
            "Favori yanlılığının (Favorite-Longshot Bias) aşırı fiyatlama yarattığı ve +%4.2 üzerinde "
            "asimetrik değer sunan bir underdog eşleşmesi bu kuşakta oluşmadı. Disiplin gereği PAS geçiyorum."
        )
    },
    {
        "id": "kaan_buzul",
        "ad": "Kaan 'Buzul'",
        "unvan": "Gece Seansı, NHL & Buz Hokeyi Uzmanı",
        "rozet": "NHL & Gece Vardiya",
        "hedef_branslar": ["buz_hokeyi", "futbol", "basketbol"],
        "aktif_kusaklar": ["gece"],
        "max_mac": 3,
        "min_ev_yuzde": 2.3,
        "min_olasilik": 0.54,
        "min_oran": 1.45,
        "max_oran": 2.85,
        "min_kupon_stake": 10,
        "risk_carpani": 1.02,
        "analiz_felsefesi": (
            "Uzmanlık alanım 23:45–08:45 TSİ gece kuşağıdır. NHL 60 dakika Poisson + uzatma "
            "dağılımı, Puckline dengeleri ve Amerika/Asya gece bültenlerindeki likidite boşluklarını "
            "avlarım; gündüz seansında ise masaya oturmam."
        ),
        "pas_sozu": (
            "Gündüz kuşağı (09:00–23:00 TSİ) uzmanlık alanım dışındadır veya gece bülteninde NHL/Amerika "
            "hatlarında model eşiğimi geçen veri oluşmadı. Soğukkanlılıkla PAS geçiyorum."
        )
    },
    {
        "id": "hakan_kasa",
        "ad": "Hakan 'Kasa'",
        "unvan": "Kurumsal Portföy & Düşük Varyans Yöneticisi",
        "rozet": "Banker & Düşük Risk",
        "hedef_branslar": ["futbol", "basketbol"],
        "aktif_kusaklar": ["gunduz", "gece"],
        "max_mac": 2,
        "min_ev_yuzde": 1.8,
        "min_olasilik": 0.68,
        "min_oran": 1.32,
        "max_oran": 1.85,
        "min_kupon_stake": 13,
        "risk_carpani": 1.25,
        "analiz_felsefesi": (
            "Sermaye koruma odaklı çalışırım. Gerçekleşme olasılığı %68'in üzerinde olan, "
            "Shannon entropisi düşük ve 25.000 Monte Carlo simülasyonunda ortak tutma ihtimali "
            "yüksek maksimum 2 maçlık ana kasa kuponları yönetirim."
        ),
        "pas_sozu": (
            "Sermaye koruma standartlarıma uygun, %68 üzeri gerçekleşme olasılığına ve düşük "
            "varyansa sahip en az 13/20 güven puanlı kurumsal fırsat oluşmadı. Ana kasayı korumak için PAS geçiyorum."
        )
    }
]


class AnalistKarakterYoneticisi:
    """7 analistin meta verilerini, branş/kuşak kurallarını ve pas raporlarını yönetir."""

    @staticmethod
    def tum_analistleri_getir() -> List[Dict]:
        return list(ANALIST_KADROSU)

    @staticmethod
    def analist_bul(analist_id: str) -> Optional[Dict]:
        for a in ANALIST_KADROSU:
            if a["id"] == analist_id:
                return dict(a)
        return None

    @staticmethod
    def brans_uygun_mu(analist: Dict, brans: str) -> bool:
        return brans in analist.get("hedef_branslar", [])

    @staticmethod
    def kusak_uygun_mu(analist: Dict, kusak: str) -> bool:
        return kusak in analist.get("aktif_kusaklar", [])

    @staticmethod
    def pas_raporu_uret(
        analist: Dict,
        kusak: str,
        kusak_baslik: str,
        taranan_mac_sayisi: int,
        en_yakin_ev: Optional[float] = None
    ) -> Dict:
        """Kriterleri karşılamayan kuşaklar için analistin kendi sesiyle gerekçeli PAS paketi kurar."""
        if kusak not in analist.get("aktif_kusaklar", []):
            gerekce = (
                f"{analist['ad']} olarak stratejim yalnızca gece seansına (23:45 – 08:45 TSİ) odaklandığı için "
                f"bu gündüz penceresinde kasa riske etmiyorum. {analist['pas_sozu']}"
            )
        elif taranan_mac_sayisi == 0:
            gerekce = (
                f"{kusak_baslik} penceresinde sistem filtrelerime giren aktif bir karşılaşma bulunamadı. "
                f"{analist['pas_sozu']}"
            )
        else:
            ek_not = ""
            if en_yakin_ev is not None:
                ek_not = (
                    f" Taranan {taranan_mac_sayisi} karşılaşma içinde ulaşılan en yüksek pozitif değer "
                    f"+%{round(en_yakin_ev, 2)} seviyesinde kalarak +%{analist['min_ev_yuzde']} eşiğimin altında kaldı."
                )
            gerekce = f"{analist['pas_sozu']}{ek_not}"

        return {
            "durum": "PAS",
            "kusak": kusak,
            "kusak_etiket": kusak_baslik,
            "kupon_stake": 0,
            "toplam_oran": 0.0,
            "ortalama_ev": 0.0,
            "pas_nedeni": gerekce,
            "stres_testi": {
                "ortak_tutma_yuzde": 0.0,
                "beklenen_net_birim": 0.0,
                "sharpe_benzeri_skor": 0.0,
                "risk_seviyesi": "İŞLEM YOK (PAS)"
            },
            "maclar": []
        }
