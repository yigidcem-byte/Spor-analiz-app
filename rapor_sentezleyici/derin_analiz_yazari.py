import json
import requests
from typing import Dict, List


GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"


class DerinAnalizSentezleyici:
    """
    7 Analistin Seçtiği Karşılaşmalar İçin Çok Paragraflı Rapor Sentezleyici:
    - Gemini API anahtarı tanımlıysa her analistin kendi karakter ve jargonuyla
      en az 2–3 uzun paragraflık özgün uzman değerlendirmesi üretir.
    - API anahtarı girilmemişse veya kota sınırına takılırsa; Dixon-Coles, Gaussian,
      25.000 Monte Carlo, Sharp Steam ve Kesirli Kelly metriklerini birleştirerek
      3 paragraflık kurumsal kantitatif rapor sentezler.
    """

    @classmethod
    def raporlari_zenginlestir(
        cls,
        ham_raporlar: List[Dict],
        gemini_api_key: str = ""
    ) -> List[Dict]:
        """Tüm analistlerin Gündüz ve Gece kuponlarındaki maçlara derin analiz ekler."""
        zengin_liste: List[Dict] = []

        for kayit in ham_raporlar:
            analist = kayit["analist"]
            gunduz_paket = cls._kupon_maclarini_yaz(analist, kayit["gunduz"], gemini_api_key)
            gece_paket = cls._kupon_maclarini_yaz(analist, kayit["gece"], gemini_api_key)

            zengin_liste.append({
                "analist": analist,
                "gunduz": gunduz_paket,
                "gece": gece_paket
            })

        return zengin_liste

    @classmethod
    def _kupon_maclarini_yaz(
        cls,
        analist: Dict,
        kupon: Dict,
        gemini_api_key: str
    ) -> Dict:
        """Aktif kupondaki seçimleri işler, analiz metinlerini ekler ve veritabanı için hafifletir."""
        if kupon.get("durum") != "AKTIF":
            kupon.pop("secimler", None)
            return kupon

        secimler = kupon.get("secimler", [])
        if not secimler:
            kupon["durum"] = "PAS"
            kupon.pop("secimler", None)
            return kupon

        ai_metinler = cls._gemini_ile_uzun_rapor_uret(analist, secimler, gemini_api_key)
        islenmis_maclar: List[Dict] = []

        for idx, aday in enumerate(secimler):
            m = aday["mac_obj"]
            paragraf_metni = ai_metinler.get(idx) or cls._kantitatif_uc_paragraf_kur(analist, aday)

            islenmis_maclar.append({
                "mac": m["mac"],
                "lig": m["lig"],
                "brans": m["brans"],
                "saat_tr": m["saat_tr"],
                "tercih": aday["tercih"],
                "iddaa_oran": aday["iddaa_oran"],
                "model_olasilik": aday["model_olasilik_yuzde"],
                "ev_yuzde": aday["ev_yuzde"],
                "edge_yuzde": aday["edge_yuzde"],
                "kelly_yuzde": aday["kelly_yuzde"],
                "mac_stake": aday["mac_stake_20"],
                "teknik_not": aday["teknik_not"],
                "sharp_ms": m.get("sharp_ms", {}),
                "steam": m.get("steam_endeksi", {}),
                "likidite_etiket": m.get("likidite", {}).get("kalite_etiketi", ""),
                "yorum": paragraf_metni
            })

        kupon["maclar"] = islenmis_maclar
        kupon.pop("secimler", None)
        return kupon

    @staticmethod
    def _gemini_ile_uzun_rapor_uret(
        analist: Dict,
        secimler: List[Dict],
        api_key: str
    ) -> Dict[int, str]:
        """Gemini 2.5 Flash üzerinden analist karakterine özgü 3 paragraflık analiz çeker."""
        if not api_key or len(api_key.strip()) < 10:
            return {}

        veri_satirlari: List[str] = []
        for idx, aday in enumerate(secimler):
            m = aday["mac_obj"]
            mat = m.get("matematik", {})
            sim = m.get("simulasyon", {})
            dv = m.get("derin_veri", {})

            veri_satirlari.append(
                f"ID {idx}: {m['mac']} | Lig: {m['lig']} | Saat: {m['saat_tr']} TSİ | "
                f"Tercih: {aday['tercih']} @ {aday['iddaa_oran']} (Tekil Stake: {aday['mac_stake_20']}/20) | "
                f"Model Olasılık: %{aday['model_olasilik_yuzde']} | EV: +%{aday['ev_yuzde']} | "
                f"Kesirli Kelly: %{aday['kelly_yuzde']} | Sharp MS: {m.get('sharp_ms')} | "
                f"Steam: {m.get('steam_endeksi')} | Matematik: {mat} | Simülasyon: {sim} | "
                f"İstihbarat: {dv.get('ozet', '')}"
            )

        istem = (
            f"Sen '{analist['ad']}' ({analist['unvan']}) adlı kıdemli kantitatif bahis analistisin. "
            f"Yatırım felsefen: {analist['analiz_felsefesi']}\n"
            "Aşağıdaki maçların her biri için Türkçe olarak EN AZ 3 UZUN VE DOLU PARAGRAFLIK "
            "profesyonel analiz raporu yaz:\n"
            "- 1. Paragraf: Piyasa mikro-yapısı, Sharp büro oranları, Power/Shin Devig olasılığı ve EV% değeri.\n"
            "- 2. Paragraf: Dixon-Coles xG / Gaussian projeksiyonu, 25.000 Monte Carlo simülasyonu, takım split istatistikleri, yorgunluk ve taktik eşleşme.\n"
            "- 3. Paragraf: Kesirli Kelly risk yönetimi, 20 üzerinden güven puanının gerekçesi ve işlem disiplini.\n"
            "Kesinlikle madde işareti veya başlık kullanma, akıcı ve derin uzman paragrafları yaz. "
            "Çıktıyı SADECE geçerli JSON formatında döndür: {\"0\": \"paragraf1\\n\\nparagraf2\\n\\nparagraf3\"}\n\n"
            + "\n".join(veri_satirlari)
        )

        try:
            resp = requests.post(
                f"{GEMINI_API_URL}?key={api_key.strip()}",
                json={"contents": [{"parts": [{"text": istem}]}]},
                timeout=16
            )
            if resp.status_code != 200:
                return {}

            ham_metin = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            temiz_json = ham_metin.replace("```json", "").replace("```", "").strip()
            cozulen = json.loads(temiz_json)
            return {
                int(k): str(v).strip()
                for k, v in cozulen.items()
                if str(k).isdigit() and len(str(v).strip()) > 80
            }
        except Exception:
            return {}

    @classmethod
    def _kantitatif_uc_paragraf_kur(cls, analist: Dict, aday: Dict) -> str:
        """Tüm matematik, simülasyon ve istihbarat metriklerini 3 uzun paragrafta sentezler."""
        m = aday["mac_obj"]
        brans = m.get("brans", "futbol")
        mat = m.get("matematik", {})
        sim = m.get("simulasyon", {})
        dv = m.get("derin_veri", {})
        steam = m.get("steam_endeksi", {})
        likidite = m.get("likidite", {})

        p1 = cls._piyasa_paragrafi_olustur(analist, m, aday, mat, steam, likidite)

        if brans == "futbol":
            p2 = cls._futbol_model_paragrafi(m, mat, sim, dv)
        elif brans == "buz_hokeyi":
            p2 = cls._buz_hokeyi_model_paragrafi(m, mat, sim)
        else:
            p2 = cls._basketbol_model_paragrafi(m, mat, sim)

        p3 = cls._risk_ve_disiplin_paragrafi(analist, aday, likidite)
        return f"{p1}\n\n{p2}\n\n{p3}"

    @staticmethod
    def _piyasa_paragrafi_olustur(
        analist: Dict,
        m: Dict,
        aday: Dict,
        mat: Dict,
        steam: Dict,
        likidite: Dict
    ) -> str:
        sharp_ms = m.get("sharp_ms", {})
        retail_ms = m.get("retail_ms", {})
        siddet = steam.get("siddet_etiketi", "DENGELİ PİYASA")
        clv = steam.get("tahmini_clv_yuzde", 0.0)
        entropi = mat.get("piyasa_entropi", 90.0)
        shin_z = mat.get("shin_z", 0.0)

        return (
            f"{m['lig']} bülteninde {m['saat_tr']} TSİ'de başlayacak {m['mac']} mücadelesini "
            f"{analist['unvan'].lower()} disipliniyle incelediğimde, '{aday['tercih']}' tercihi "
            f"{aday['iddaa_oran']} TR İddaa oranıyla modelimin aradığı fiyatlama asimetrisini üretiyor. "
            f"{m['buro_sayisi']} küresel bürodan ({m['sharp_buro_sayisi']} keskin emir defteri) toplanan "
            f"Sharp {sharp_ms} ve perakende {retail_ms} oranları Power-Devig ile Shin Insider-Trading "
            f"(z={shin_z}) hibrit yöntemiyle marjsızlaştırıldığında, seçtiğimiz senaryonun gerçek "
            f"olasılığı %{aday['model_olasilik_yuzde']} seviyesinde hesaplanıyor. Teklif edilen oranın "
            f"örtük olasılığına kıyasla +%{aday['edge_yuzde']} saf olasılık kenarı ve +%{aday['ev_yuzde']} "
            f"net beklenen değer (EV) oluşurken, piyasa mikro-yapısındaki '{siddet}' sinyali (tahmini "
            f"CLV +%{clv}, Shannon entropi {entropi}) pozisyonumuzu fiyat yönü açısından destekliyor."
        )

    @staticmethod
    def _futbol_model_paragrafi(m: Dict, mat: Dict, sim: Dict, dv: Dict) -> str:
        ev_xg = mat.get("ev_xg", 1.35)
        dep_xg = mat.get("dep_xg", 1.15)
        top_xg = mat.get("toplam_xg", 2.50)
        rho = mat.get("dixon_coles_rho", -0.11)
        skorlar = ", ".join(mat.get("en_olasi_skorlar", [])[:4])
        ga = sim.get("ms1_guven_araligi", {})
        taktik = dv.get("taktik_profil", {})

        return (
            f"İstatistiksel ve taktiksel katmanda ev sahibi {m['ev']} iç sahada maç başına "
            f"{dv.get('ev_ic_gol_ort', 1.40)} gol üretip kalesinde {dv.get('ev_ic_yedigi_ort', 1.05)} gol "
            f"görürken, konuk {m['dep']} deplasmanda {dv.get('dep_dis_gol_ort', 1.15)} gol ortalaması ve "
            f"{dv.get('dep_dis_yedigi_ort', 1.35)} gol yeme profiliyle sahaya çıkıyor. "
            f"Dixon-Coles (rho={rho}) düzeltmeli çift değişkenli Poisson matrisi karşılaşma için "
            f"{ev_xg} – {dep_xg} (toplam {top_xg} xG) gol beklentisi üretirken, 25.000 tekrarlı "
            f"Monte Carlo simülasyonunda MS 1 olasılığı %{sim.get('ms1_yuzde')} (%95 Wilson güven "
            f"aralığı: %{ga.get('alt', 0)}–%{ga.get('ust', 0)}), 2.5 Üst olasılığı ise %{sim.get('ust25_yuzde')} "
            f"olarak yakınsıyor. En olası kesin skor senaryoları {skorlar} bandında kümelenirken; "
            f"dinlenme süreleri ({dv.get('ev_dinlenme_gun', 5)} gün vs {dv.get('dep_dinlenme_gun', 5)} gün), "
            f"kadro eksikleri ({dv.get('ev_sakat_sayisi', 1)} vs {dv.get('dep_sakat_sayisi', 1)} eksik) ve "
            f"'{taktik.get('etiket', 'Dengeli Taktik')}' oyun planı oyunun kontrolünü tercih ettiğimiz tarafa taşıyor."
        )

    @staticmethod
    def _basketbol_model_paragrafi(m: Dict, mat: Dict, sim: Dict) -> str:
        return (
            f"Parke tempo ve verimlilik modelinde {m['ev']} için {mat.get('ev_xg')} sayı, {m['dep']} "
            f"için {mat.get('dep_xg')} sayı olmak üzere toplam {mat.get('toplam_xg')} sayılık bir tempo "
            f"projeksiyonu oluşuyor; bu değer açılan {mat.get('toplam_barem')} piyasa baremi ve "
            f"{mat.get('beklenen_sayi_farki')} sayılık Gaussian güç farkıyla birlikte değerlendirildiğinde "
            f"fiyatlama boşluğunu netleştiriyor. 25.000 tekrarlı korelasyonlu çok değişkenli normal "
            f"(Gaussian) Monte Carlo simülasyonunda karşılaşmanın uzatmaya gitme ihtimali "
            f"%{sim.get('uzatma_ihtimali_yuzde', 6.5)}, yakın skorla bitme olasılığı ise "
            f"%{sim.get('yakin_mac_olasilik', 38.0)} olarak ölçülüyor. Standart sapma "
            f"({mat.get('standart_sapma', 11.5)} sayı) ve gece/akşam seansı rotasyon derinliği "
            f"hesaba katıldığında seçtiğimiz barem istatistiksel güvenlik marjı sunuyor."
        )

    @staticmethod
    def _buz_hokeyi_model_paragrafi(m: Dict, mat: Dict, sim: Dict) -> str:
        return (
            f"Buz hokeyi 60 dakika normal süre Poisson + uzatma ayrıştırma modelinde ev sahibi {m['ev']} "
            f"{mat.get('ev_xg')} gol beklentisi ve konuk {m['dep']} {mat.get('dep_xg')} gol beklentisi "
            f"üretiyor (toplam {mat.get('toplam_xg')} beklenen gol vs {mat.get('toplam_barem')} baremi). "
            f"25.000 tekrarlı stokastik buz pisti simülasyonunda karşılaşmanın 60 dakika sonunda "
            f"uzatmaya kalma ihtimali %{sim.get('uzatma_yuzde', 23.0)} olarak hesaplanırken, boş kale "
            f"(empty-net) gol varyansı ve Puckline (-1.5 / +1.5) dağılımları seçtiğimiz market lehine "
            f"anlamlı bir pozitif değer yaratıyor."
        )

    @staticmethod
    def _risk_ve_disiplin_paragrafi(analist: Dict, aday: Dict, likidite: Dict) -> str:
        return (
            f"Sermaye ve risk yönetimi tarafında piyasa kalite sınıfı '{likidite.get('kalite_etiketi', 'B+ STANDART')}' "
            f"({likidite.get('likidite_skoru', 65)}/100 likidite puanı) olarak teyit edilmiştir. "
            f"Kesirli Kelly kriterine göre bu tekil karşılaşma için optimal kasa ağırlığı "
            f"%{aday['kelly_yuzde']} seviyesinde hesaplanırken, {analist['ad']} portföy disiplinime "
            f"göre bireysel güven puanım {aday['mac_stake_20']}/20 olarak belirlenmiştir. "
            f"Oran {aday['iddaa_oran']} seviyesinin altına sarkmadığı sürece işlem geçerliliğini korur; "
            f"aksi durumda beklenen değer marjı daralacağından pozisyona girilmemelidir."
        )
