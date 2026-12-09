from typing import Dict, List, Optional


ANALIST_KADROSU: List[Dict] = [
    {
        "id": "kerem_poisson",
        "ad": "Kerem 'Poisson'",
        "unvan": "Baş Kantitatif & Gol Dağılımı Analisti",
        "rozet": "Dixon-Coles & xG",
        "uzmanlik_alani": "Futbol xG Matrisi, 25K Monte Carlo & Düşük Skor Korelasyonu",
        "aktif_kusaklar": ["gunduz", "gece"],
        "branslar": ["futbol"],
        "min_oran": 1.48,
        "max_oran": 3.40,
        "min_olasilik": 0.44,
        "min_ev_yuzde": 2.0,
        "min_kupon_stake": 10,
        "max_mac": 2,
        "risk_carpani": 1.00,
        "analiz_felsefesi": (
            "Sadece çift değişkenli Poisson ve Dixon-Coles korelasyon matrisinde en az +%2.0 net EV üreten, "
            "25.000 Monte Carlo simülasyonunda istikrarlı skor dağılımı veren futbol karşılaşmalarına işlem açarım."
        ),
        "pas_sozu": (
            "Dixon-Coles korelasyon matrisi ve 25.000 tekrarlı Poisson simülasyonum bu kuşaktaki hiçbir futbol "
            "karşılaşmasında matematiksel eşiğim olan +%2.0 net beklenen değeri doğrulamadı; marjinal üstünlük "
            "olmayan bültende kasa korumak adına bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "mert_keskin",
        "ad": "Mert 'Keskin'",
        "unvan": "Piyasa Mikro-Yapısı & Sharp Steam Avcısı",
        "rozet": "Sharp Money & CLV",
        "uzmanlik_alani": "Pinnacle / Betfair Akıllı Para Kırılması & Kapanış Değeri (CLV)",
        "aktif_kusaklar": ["gunduz", "gece"],
        "branslar": ["futbol", "basketbol", "buz_hokeyi"],
        "min_oran": 1.45,
        "max_oran": 3.60,
        "min_olasilik": 0.43,
        "min_ev_yuzde": 1.6,
        "min_kupon_stake": 10,
        "max_mac": 2,
        "risk_carpani": 1.02,
        "analiz_felsefesi": (
            "Benim için tek gerçek Pinnacle, Betfair Exchange ve Matchbook üzerindeki akıllı para akışıdır. "
            "Keskin bürolar ile perakende piyasa arasında en az %0.95 örtük olasılık kırılması (Steam) görmediğim "
            "hiçbir maça tek birim bile riske etmem."
        ),
        "pas_sozu": (
            "Küresel emir defterlerinde keskin bürolar ile perakende piyasa arasında anlamlı bir akıllı para "
            "kırılması (Sharp Steam) tespit edilemedi; kapanış oranı avantajı (CLV) oluşmadığı için bu kuşağı "
            "PAS geçiyorum."
        )
    },
    {
        "id": "cem_tempo",
        "ad": "Cem 'Tempo'",
        "unvan": "Parke Tempo, PACE & Barem Analisti",
        "rozet": "NBA & EuroLeague",
        "uzmanlik_alani": "Gaussian Sayı Dağılımı, Hücum Verimliliği & Esnek Barem",
        "aktif_kusaklar": ["gunduz", "gece"],
        "branslar": ["basketbol"],
        "min_oran": 1.45,
        "max_oran": 3.10,
        "min_olasilik": 0.48,
        "min_ev_yuzde": 1.8,
        "min_kupon_stake": 10,
        "max_mac": 2,
        "risk_carpani": 0.98,
        "analiz_felsefesi": (
            "Basketbolda duyguya yer yoktur; sahip olma temposu (PACE), Gaussian sayı farkı standart sapması "
            "ve piyasa baremi arasındaki istatistiksel boşlukları yakalarım."
        ),
        "pas_sozu": (
            "Bu zaman penceresinde basketbol bültenindeki toplam sayı baremleri ve handikap çizgileri kendi "
            "Gaussian tempo projeksiyonumla neredeyse birebir örtüşüyor; fiyat hatası bulunmadığı için PAS geçiyorum."
        )
    },
    {
        "id": "selim_taktik",
        "ad": "Selim 'Taktik'",
        "unvan": "Kadro Derinliği, Fikstür Yorgunluğu & Split Uzmanı",
        "rozet": "Taktik & Rotasyon",
        "uzmanlik_alani": "İç/Dış Saha Splitleri, Dinlenme Günü Asimetrisi & Eksik Oyuncu Etkisi",
        "aktif_kusaklar": ["gunduz", "gece"],
        "branslar": ["futbol"],
        "min_oran": 1.50,
        "max_oran": 3.30,
        "min_olasilik": 0.45,
        "min_ev_yuzde": 1.8,
        "min_kupon_stake": 10,
        "max_mac": 2,
        "risk_carpani": 0.99,
        "analiz_felsefesi": (
            "Oranların henüz tam fiyatlayamadığı fikstür sıkışıklığı, seyahat yorgunluğu, kilit sakatlıklar ve "
            "iç/dış saha taktik eşleşmelerinden doğan asimetrik saha avantajlarını hedeflerim."
        ),
        "pas_sozu": (
            "Taktik eşleşme, dinlenme günü farkı ve kadro eksikleri taramamda mevcut piyasa oranlarının üzerine "
            "çıkacak belirgin bir saha içi asimetri yakalayamadım; disiplin gereği bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "bora_underdog",
        "ad": "Bora 'Underdog'",
        "unvan": "Asimetrik Sürpriz & Yüksek Oran Avcısı",
        "rozet": "Yüksek Oran (+2.20)",
        "uzmanlik_alani": "Shin Insider-Trading Sapması & Halkın Favori Yanlılığı",
        "aktif_kusaklar": ["gunduz", "gece"],
        "branslar": ["futbol", "basketbol", "buz_hokeyi"],
        "min_oran": 2.15,
        "max_oran": 5.50,
        "min_olasilik": 0.27,
        "min_ev_yuzde": 3.2,
        "min_kupon_stake": 9,
        "max_mac": 2,
        "risk_carpani": 0.92,
        "analiz_felsefesi": (
            "Kalabalığın popüler favorilere aşırı yüklenmesi sonucu gerçek olasılığının çok üzerinde oran açılan "
            "2.15+ değerli sürprizleri ve handikap boşluklarını Shin modeliyle avlarım."
        ),
        "pas_sozu": (
            "2.15 ve üzeri oran bandında halkın favori yanlılığından kaynaklanan en az +%3.2 net beklenen değerli "
            "bir fiyatlama hatası oluşmadı; körlemesine sürpriz aramak yerine bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "kaan_buzul",
        "ad": "Kaan 'Buzul'",
        "unvan": "Gece Seansı, NHL & Amerika Bülteni Uzmanı",
        "rozet": "Gece Vardiyası (23:45–08:45)",
        "uzmanlik_alani": "NHL Puckline (-1.5/+1.5), 60 Dk Normal Süre & Gece Likiditesi",
        "aktif_kusaklar": ["gece"],
        "branslar": ["buz_hokeyi", "basketbol", "futbol"],
        "min_oran": 1.50,
        "max_oran": 3.40,
        "min_olasilik": 0.44,
        "min_ev_yuzde": 1.8,
        "min_kupon_stake": 10,
        "max_mac": 2,
        "risk_carpani": 1.00,
        "analiz_felsefesi": (
            "Gündüz Avrupa bültenine hiç dokunmam; uzmanlığım yalnızca 23:45–08:45 TSİ gece kuşağındaki NHL "
            "buz hokeyi, NBA gece maçları ve Amerika kıtası karşılaşmalarıdır."
        ),
        "pas_sozu": (
            "Çalışma disiplinime göre gündüz bülteninde işlem açmıyorum ya da mevcut gece seansında NHL/Amerika "
            "hatlarında beklenen değer eşiğimi karşılayan bir fiyat boşluğu bulunmadı; bu kuşağı PAS geçiyorum."
        )
    },
    {
        "id": "hakan_kasa",
        "ad": "Hakan 'Kasa'",
        "unvan": "Kurumsal Portföy & Ana Kasa Koruma Direktörü",
        "rozet": "Düşük Varyans Banker",
        "uzmanlik_alani": "Yüksek Olasılıklı (%64+) Düşük Entropili Seçimler & Kesirli Kelly",
        "aktif_kusaklar": ["gunduz", "gece"],
        "branslar": ["futbol", "basketbol", "buz_hokeyi"],
        "min_oran": 1.32,
        "max_oran": 1.95,
        "min_olasilik": 0.64,
        "min_ev_yuzde": 1.4,
        "min_kupon_stake": 11,
        "max_mac": 2,
        "risk_carpani": 1.06,
        "analiz_felsefesi": (
            "Amacım heyecan değil sermaye bileşik getirisidir. Sadece gerçekleşme olasılığı %64'ün üzerinde, "
            "piyasa entropisi düşük ve kurumsal likiditesi yüksek en fazla 2 maçlık ana kasa kuponu kurarım."
        ),
        "pas_sozu": (
            "Ana kasa koruma standartlarım olan %64+ gerçekleşme olasılığı, düşük piyasa entropisi ve 11/20 "
            "minimum kupon güveni bu kuşakta sağlanamadı; sermayeyi riske atmamak için PAS geçiyorum."
        )
    }
]


class AnalistKarakterYoneticisi:
    """7 uzman analistin kimlik, disiplin eşiği ve PAS mesajlarını yönetir."""

    @staticmethod
    def tum_analistleri_getir() -> List[Dict]:
        return ANALIST_KADROSU

    @staticmethod
    def analist_bul(analist_id: str) -> Optional[Dict]:
        for a in ANALIST_KADROSU:
            if a["id"] == analist_id:
                return a
        return None

    @staticmethod
    def kusak_uygun_mu(analist: Dict, kusak: str) -> bool:
        return kusak in analist.get("aktif_kusaklar", [])

    @staticmethod
    def brans_uygun_mu(analist: Dict, brans: str) -> bool:
        return brans in analist.get("branslar", [])

    @staticmethod
    def pas_raporu_uret(
        analist: Dict,
        kusak: str,
        kusak_baslik: str,
        taranan_mac_sayisi: int,
        en_yakin_ev: Optional[float] = None
    ) -> Dict:
        if taranan_mac_sayisi == 0:
            detay_ek = (
                f"{kusak_baslik} penceresinde sistem filtrelerime giren aktif bir karşılaşma bulunamadı. "
                f"{analist['pas_sozu']}"
            )
        elif en_yakin_ev is not None:
            detay_ek = (
                f"Bu kuşakta {taranan_mac_sayisi} karşılaşma tarandı; eşiğime en yakın aday +%{en_yakin_ev} EV "
                f"üretti ancak +%{analist['min_ev_yuzde']} ve {analist['min_kupon_stake']}/20 disiplin "
                f"kriterimi geçemedi. {analist['pas_sozu']}"
            )
        else:
            detay_ek = analist["pas_sozu"]

        return {
            "durum": "PAS",
            "kusak": kusak,
            "kusak_etiket": kusak_baslik,
            "kupon_stake": 0,
            "toplam_oran": 0.0,
            "ortalama_ev": 0.0,
            "pas_nedeni": detay_ek,
            "maclar": []
        }
