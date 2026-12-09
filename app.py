import streamlit as st
import requests
import pandas as pd
import sqlite3
import math
import json
from datetime import datetime
from google import genai
from google.genai import types

# --- SAYFA AYARLARI ---
st.set_page_config(page_title="Syndicate Quant Engine v3", page_icon="🏛️", layout="wide")

# --- 7 KURUMSAL ANALİST EKOLÜ ---
ANALISTLER = [
    {
        "id": "quant_xg",
        "ad": "Dr. Arda Kaya",
        "unvan": "Baş Kantitatif Modelci (Poisson / xG / Tempo)",
        "ekol": "Sadece gol/sayı beklentisi (xG, xGA, Corsi 5v5, Pace, Elo), şut kalitesi ve matematiksel dağılım modellerine odaklanır. Duygusal veya hikaye bazlı yorumları tamamen reddeder."
    },
    {
        "id": "sharp_clv",
        "ad": "Selin Demir",
        "unvan": "Sharp Money & Pinnacle CLV Trader",
        "ekol": "Küresel keskin bürolardaki (Pinnacle/Betfair) açılış-kapanış oran kaymalarını, marjsız (de-vigged) saf olasılıkları, ters çizgi hareketlerini (RLM) ve +EV fiyatlama hatalarını avlar."
    },
    {
        "id": "squad_intel",
        "ad": "Mert Aydın",
        "unvan": "Kadro, Sakatlık & Yorgunluk İstihbaratçısı",
        "ekol": "Son dakika sakat-cezalı listeleri, başlangıç kalecisi/guard değişiklikleri, seyahat mesafesi, back-to-back fikstür yorgunluğu ve kadro rotasyonu etkisini puanlar."
    },
    {
        "id": "tactical_match",
        "ad": "Kerem Yılmaz",
        "unvan": "Taktiksel Eşleşme & Zemin/Stil Analisti",
        "ekol": "İki takımın/oyuncunun oyun tarzı çarpışmasını (yüksek pres vs geçiş oyunu, özel ekip/powerplay verimliliği, zemin hızı, hakem kart/faul eğilimi) inceler."
    },
    {
        "id": "contrarian",
        "ad": "Defne Arslan",
        "unvan": "Contrarian & Halk Yanılgısı Stratejisti",
        "ekol": "Kamuoyunun ve popüler medyanın aşırı yüklendiği favorileri tespit eder; piyasanın aşırı tepki verdiği şişirilmiş oranların karşısında pozisyon alır."
    },
    {
        "id": "variance_reg",
        "ad": "Barış Öztürk",
        "unvan": "Varyans & Ortalamaya Dönüş Uzmanı",
        "ekol": "Son maçlarda şans eseri (direkten dönen toplar, kaleci mucizeleri, sürdürülemez şut yüzdesi) kazanan veya kaybeden takımların istatistiksel düzeltmesini yakalar."
    },
    {
        "id": "head_risk",
        "ad": "Hakan Soylu",
        "unvan": "Sendika Baş Risk Yöneticisi (Konsensüs)",
        "ekol": "Diğer 6 disiplinin verilerini, tüm oran marketlerini (1X2, Handikap, Alt/Üst) ve risk/ödül oranını çapraz denetler; yalnızca en temiz +EV fırsatına onay verir."
    }
]

# --- VERİTABANI KURULUMU ---
def init_db():
    conn = sqlite3.connect("syndicate_v3.db", check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS tahminler (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tarih TEXT,
                    spor TEXT,
                    mac TEXT,
                    analist_id TEXT,
                    analist_ad TEXT,
                    karar TEXT,
                    market TEXT,
                    secim TEXT,
                    oran REAL,
                    adil_oran REAL,
                    ev_yuzde REAL,
                    guven_20 INTEGER,
                    birim REAL,
                    durum TEXT DEFAULT 'Bekliyor',
                    kar_zarar REAL DEFAULT 0.0
                )''')
    conn.commit()
    return conn

conn = init_db()

# --- API ANAHTARLARI ---
ODDS_API_KEY = st.secrets.get("ODDS_API_KEY", "").strip()
SPORTS_API_KEY = st.secrets.get("SPORTS_API_KEY", "").strip()
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "").strip()

# --- MATEMATİKSEL FONKSİYONLAR ---
def marjsiz_olasilik_hesapla(oranlar_dict):
    gecerli = {k: v for k, v in oranlar_dict.items() if v and v > 1.0}
    if not gecerli:
        return {}, 0.0
    ham = {k: 1.0 / v for k, v in gecerli.items()}
    toplam_marj = sum(ham.values())
    overround = round((toplam_marj - 1.0) * 100, 2)
    marjsiz = {k: round((p / toplam_marj) * 100, 2) for k, p in ham.items()}
    return marjsiz, overround

def poisson_olasilik(beklenen, k):
    return ((beklenen ** k) * math.exp(-beklenen)) / math.factorial(k)

def mac_poisson_matrisi(ev_xg, dep_xg):
    ev_win, draw, dep_win, over_25, under_25, btts = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    for i in range(8):
        for j in range(8):
            p = poisson_olasilik(ev_xg, i) * poisson_olasilik(dep_xg, j)
            if i > j:
                ev_win += p
            elif i == j:
                draw += p
            else:
                dep_win += p
            if (i + j) > 2.5:
                over_25 += p
            else:
                under_25 += p
            if i > 0 and j > 0:
                btts += p
    return {
        "MS1 %": round(ev_win * 100, 1),
        "MS0 %": round(draw * 100, 1),
        "MS2 %": round(dep_win * 100, 1),
        "2.5 Üst %": round(over_25 * 100, 1),
        "2.5 Alt %": round(under_25 * 100, 1),
        "KG Var %": round(btts * 100, 1)
    }

# --- CANLI AKTİF LİGLERİ VE BÜLTENİ ÇEKME ---
@st.cache_data(ttl=3600)
def aktif_ligleri_getir():
    if not ODDS_API_KEY:
        return {}, "ODDS_API_KEY bulunamadı! Secrets ayarlarını kontrol edin."
    url = "https://api.the-odds-api.com/v4/sports/"
    try:
        r = requests.get(url, params={"apiKey": ODDS_API_KEY}, timeout=10)
        if r.status_code != 200:
            return {}, f"API Hatası ({r.status_code}): {r.text}"
        veriler = r.json()
        # Sadece Futbol, Basketbol, Buz Hokeyi ve Tenis aktif liglerini filtrele
        ilgili_gruplar = ("Soccer", "Basketball", "Ice Hockey", "Tennis")
        lig_sozlugu = {}
        for item in veriler:
            if item.get("group") in ilgili_gruplar and not item.get("has_outrights", False):
                etiket = f"[{item['group']}] {item['title']}"
                lig_sozlugu[etiket] = item["key"]
        return lig_sozlugu, None
    except Exception as e:
        return {}, f"Bağlantı Hatası: {str(e)}"

def bulten_ve_oranlari_cek(odds_key):
    if not ODDS_API_KEY:
        return [], "ODDS_API_KEY tanımlı değil."
    url = f"https://api.the-odds-api.com/v4/sports/{odds_key}/odds/"
    # Ücretsiz planda en sorunsuz ve az kota harcayan yapı: h2h,totals
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "eu",
        "markets": "h2h,totals",
        "oddsFormat": "decimal"
    }
    try:
        r = requests.get(url, params=params, timeout=12)
        kalan_kota = r.headers.get("x-requests-remaining", "Bilinmiyor")
        if r.status_code == 200:
            return r.json(), f"Kalan Aylık API Kredisi: {kalan_kota}"
        else:
            return [], f"Odds API Hatası ({r.status_code}): {r.text}"
    except Exception as e:
        return [], f"İstek Hatası: {str(e)}"

def tum_marketleri_ayristir(bookmakers):
    pinnacle = next((b for b in bookmakers if b["key"] == "pinnacle"), bookmakers[0] if bookmakers else None)
    sonuc = {"h2h": {}, "spreads": {}, "totals": {}, "buro": "Yok"}
    if not pinnacle:
        return sonuc
    sonuc["buro"] = pinnacle.get("title", "Sharp Büro")
    for m in pinnacle.get("markets", []):
        m_key = m.get("key")
        if m_key == "h2h":
            sonuc["h2h"] = {o["name"]: o["price"] for o in m.get("outcomes", [])}
        elif m_key == "spreads":
            sonuc["spreads"] = {f"{o['name']} ({o.get('point', '')})": o["price"] for o in m.get("outcomes", [])}
        elif m_key == "totals":
            sonuc["totals"] = {f"{o['name']} {o.get('point', '')}": o["price"] for o in m.get("outcomes", [])}
    return sonuc

def api_sports_derin_veri_cek(spor_etiket, ev_adi, dep_adi):
    if not SPORTS_API_KEY or "Soccer" not in spor_etiket:
        return None
    headers = {"x-apisports-key": SPORTS_API_KEY}
    ozet = []
    for takim in [ev_adi, dep_adi]:
        try:
            r_team = requests.get("https://v3.football.api-sports.io/teams", headers=headers, params={"search": takim.split()[0]}, timeout=8)
            if r_team.status_code == 200 and r_team.json().get("response"):
                t_id = r_team.json()["response"][0]["team"]["id"]
                r_stat = requests.get("https://v3.football.api-sports.io/fixtures", headers=headers, params={"team": t_id, "last": 10}, timeout=8)
                if r_stat.status_code == 200 and r_stat.json().get("response"):
                    maclar = r_stat.json()["response"]
                    atilan, yenilen, sayac = 0, 0, 0
                    for mx in maclar:
                        if mx["fixture"]["status"]["short"] == "FT":
                            is_home = mx["teams"]["home"]["id"] == t_id
                            g_for = mx["goals"]["home"] if is_home else mx["goals"]["away"]
                            g_ag = mx["goals"]["away"] if is_home else mx["goals"]["home"]
                            if g_for is not None and g_ag is not None:
                                atilan += g_for
                                yenilen += g_ag
                                sayac += 1
                    if sayac > 0:
                        ozet.append({
                            "takim": takim,
                            "mac_sayisi": sayac,
                            "atilan_ort": round(atilan / sayac, 2),
                            "yenilen_ort": round(yenilen / sayac, 2)
                        })
        except Exception:
            continue
    return ozet if len(ozet) == 2 else None

# --- ANALİST KARNE HESAPLAYICI ---
def analist_karne_getir(analist_id):
    df = pd.read_sql_query("SELECT * FROM tahminler WHERE analist_id = ?", conn, params=(analist_id,))
    oynanan = df[df["karar"] == "OYNA"]
    pas_sayisi = len(df[df["karar"] == "PAS GEÇ"])
    tamamlanan = oynanan[oynanan["durum"].isin(["Kazandı", "Kaybetti"])]
    kazanan = len(tamamlanan[tamamlanan["durum"] == "Kazandı"])
    kaybeden = len(tamamlanan[tamamlanan["durum"] == "Kaybetti"])
    isabet = round((kazanan / len(tamamlanan) * 100), 1) if len(tamamlanan) > 0 else 0.0
    net_birim = round(tamamlanan["kar_zarar"].sum(), 2) if len(tamamlanan) > 0 else 0.0
    
    son_form = ""
    for d in tamamlanan.tail(10)["durum"].tolist():
        son_form += "🟢" if d == "Kazandı" else "🔴"
    if not son_form:
        son_form = "Henüz sonuçlanan işlem yok"
        
    return {
        "toplam_oynanan": len(oynanan),
        "pas_sayisi": pas_sayisi,
        "kazanan": kazanan,
        "kaybeden": kaybeden,
        "isabet": isabet,
        "net_birim": net_birim,
        "son_form": son_form,
        "gecmis_df": df.sort_values(by="id", ascending=False)
    }

# --- 7 ANALİSTLİ SENDİKA MOTORU ---
def sendika_7_analist_calistir(spor, ev, dep, marketler, hedef_oranlar_metni, api_ozet, poisson_sonuc):
    if not GEMINI_API_KEY:
        return None, "GEMINI_API_KEY eksik."

    client = genai.Client(api_key=GEMINI_API_KEY)

    h2h_marjsiz, h2h_vig = marjsiz_olasilik_hesapla(marketler.get("h2h", {}))
    tot_marjsiz, tot_vig = marjsiz_olasilik_hesapla(marketler.get("totals", {}))
    spr_marjsiz, spr_vig = marjsiz_olasilik_hesapla(marketler.get("spreads", {}))

    analist_listesi_metni = "\n".join([
        f"- ID: {a['id']} | İsim: {a['ad']} | Unvan: {a['unvan']} | Uzmanlık: {a['ekol']}"
        for a in ANALISTLER
    ])

    prompt = f"""
    Sen kurumsal bir spor bahis sendikasının 7 kıdemli kantitatif analistini yöneten baş kuantitatif motorsun.
    Burada eğlence veya tahmin oyunu oynanmıyor; sermaye koruma ve pozitif beklenen değer (+EV) disiplini uygulanıyor.

    MAÇ BİLGİLERİ:
    - Branş / Lig: {spor}
    - Karşılaşma: {ev} (Ev) vs {dep} (Deplasman)
    - Referans Keskin Büro ({marketler.get('buro')}):
      * Taraf (H2H): {marketler.get('h2h')} -> Marjsız Olasılık: {h2h_marjsiz} (Vig: %{h2h_vig})
      * Handikap/Spread: {marketler.get('spreads')} -> Marjsız Olasılık: {spr_marjsiz} (Vig: %{spr_vig})
      * Toplam Gol/Sayı (Totals): {marketler.get('totals')} -> Marjsız Olasılık: {tot_marjsiz} (Vig: %{tot_vig})
    - Kullanıcının Oynayabileceği Hedef/İddaa Oranları: {hedef_oranlar_metni}
    - Son 10 Maç İstatistik API Özeti: {api_ozet if api_ozet else 'Canlı web aramasından çekilecek'}
    - Matematiksel Poisson Modeli: {poisson_sonuc if poisson_sonuc else 'Branş bazlı xG/Tempo/Elo modelini web verisiyle kur'}

    GÖREVİN:
    1. Canlı web araması kullanarak bu maçın güncel xG/tempo/Elo istatistiklerini, kesinleşmiş sakat-cezalı oyuncularını, başlangıç kalecisi/kadro durumunu ve son piyasa oran hareketlerini tara.
    2. Aşağıdaki 7 analistin HER BİRİ için ayrı ayrı tüm oran marketlerini (Taraf, Handikap, Alt/Üst, KG/Özel) analiz ettir:
    {analist_listesi_metni}
    3. KATI DİSİPLİN KURALLARI:
       - Bir analist kendi uzmanlık penceresinden baktığında net bir matematiksel avantaj (+EV > %2.5) görmüyorsa veya kadro/varyans riski yüksekse kesinlikle "PAS GEÇ" kararı vermelidir. Zorla tahmin üretmek yasaktır.
       - "OYNA" kararı veren analist tercihine 1 ile 20 arasında gerçekçi bir güven puanı (guven_20) vermelidir (12 altı zayıf, 13-15 orta, 16-18 güçlü, 19-20 nadir maksimum edge). "PAS GEÇ" diyen analist güven puanını 0 vermelidir.
       - Her analist için hem kendi uzmanlık analizini hem de tüm oran marketlerinin (Taraf, Handikap, Alt/Üst) değerlendirmesini keskin, veriye dayalı, profesyonel bir dille yaz.

    ÇIKTI FORMATI:
    Yanıtını SADECE geçerli bir JSON nesnesi olarak döndür. Markdown kod bloğu dışında hiçbir ekstra metin ekleme. Şema:
    {{
      "mac_genel_ozet": "Maçın piyasa ve istatistik açısından 2 cümlelik kurumsal özeti",
      "tum_oran_marketleri_analizi": {{
        "taraf_h2h": "Taraf (1X2 / ML) marketinin marjsız olasılık ve +EV değerlendirmesi",
        "handikap_spread": "Asya handikap / spread çizgisinin değer analizi",
        "toplam_alt_ust": "Alt/Üst bareminin tempo, xG ve kaleci/savunma açısından değer analizi"
      }},
      "analistler": [
        {{
          "analist_id": "quant_xg",
          "analist_ad": "Dr. Arda Kaya",
          "karar": "OYNA veya PAS GEÇ",
          "market": "Taraf / Handikap / Alt-Üst / Yok",
          "secim": "Net tercih (Pas geçildiyse 'PAS GEÇ')",
          "hedef_oran": 1.85,
          "adil_oran": 1.68,
          "ev_yuzde": 10.1,
          "guven_20": 16,
          "birim_onerisi": 1.5,
          "piyasa_ve_matematik": "Analistin kendi ekolüne göre sayısal ve oran analizi",
          "kalabaligin_kacirdigi": "Piyasanın fiyatlamadığı spesifik istatistik veya kadro detayı",
          "tezi_bozacak_risk": "Bu tercihi yatırabilecek tek somut senaryo"
        }}
      ]
    }}
    """

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[{"google_search": {}}],
                temperature=0.2
            )
        )
        ham_metin = response.text.strip()
        if ham_metin.startswith("```json"):
            ham_metin = ham_metin[7:]
        if ham_metin.startswith("```"):
            ham_metin = ham_metin[3:]
        if ham_metin.endswith("```"):
            ham_metin = ham_metin[:-3]
        veri = json.loads(ham_metin.strip())
        return veri, None
    except Exception as e:
        return None, f"Analiz motoru yanıtı işlenirken hata oluştu: {str(e)}"

# --- ANA ARAYÜZ ---
st.title("🏛️ Syndicate Quant Engine — 7 Analistli Kurumsal Karar Platformu")

sekme1, sekme2, sekme3, sekme4 = st.tabs([
    "1️⃣ Küresel Bülten & Marketler",
    "2️⃣ 7 Analistli Sendika Odası",
    "3️⃣ 7 Analist Karneleri & Geçmiş",
    "4️⃣ Manuel Maç & Özel Oran Girişi"
])

# --- SEKME 1: BÜLTEN ---
with sekme1:
    st.subheader("Küresel Keskin Büro Bülteni ve Marjsız Market Dağılımı")
    ligler_dict, lig_hata = aktif_ligleri_getir()
    
    if lig_hata:
        st.error(lig_hata)
    elif not ligler_dict:
        st.warning("Aktif lig listesi şu an boş döndü.")
    else:
        secilen_lig_etiket = st.selectbox("Şu An Bülteni Açık Olan Branş / Lig Seçin", list(ligler_dict.keys()))
        
        if st.button("🔄 Seçili Ligin Maçlarını ve Oranlarını Çek", type="primary"):
            with st.spinner("Küresel bürolardan canlı oranlar çekiliyor..."):
                maclar, bilgi_mesaji = bulten_ve_oranlari_cek(ligler_dict[secilen_lig_etiket])
                if not maclar:
                    st.warning(f"Bu ligde şu an maç bulunamadı veya API mesajı: {bilgi_mesaji}")
                else:
                    st.success(f"{len(maclar)} maç bulundu! ({bilgi_mesaji})")
                    st.session_state["aktif_maclar"] = maclar
                    st.session_state["aktif_spor"] = secilen_lig_etiket

    if "aktif_maclar" in st.session_state:
        for idx, m in enumerate(st.session_state["aktif_maclar"][:20]):
            ev = m.get("home_team", "")
            dep = m.get("away_team", "")
            marketler = tum_marketleri_ayristir(m.get("bookmakers", []))
            h2h_marjsiz, h2h_vig = marjsiz_olasilik_hesapla(marketler["h2h"])

            with st.expander(f"🏟️ {ev} vs {dep}  |  Büro: {marketler['buro']} (Vig: %{h2h_vig})"):
                c1, c2 = st.columns(2)
                c1.write(f"**Taraf (H2H):** {marketler['h2h']}")
                c1.caption(f"Marjsız: {h2h_marjsiz}")
                c2.write(f"**Alt / Üst:** {marketler['totals']}")
                
                if st.button("7 Analiste Gönder (Sendika Odası) ➡️", key=f"sendika_btn_{idx}"):
                    st.session_state["secili_mac"] = {
                        "spor": st.session_state["aktif_spor"],
                        "ev": ev,
                        "dep": dep,
                        "marketler": marketler
                    }
                    st.success("Maç Sendika Odasına aktarıldı! '2️⃣ 7 Analistli Sendika Odası' sekmesine geçin.")

# --- SEKME 2: 7 ANALİSTLİ SENDİKA ODASI ---
with sekme2:
    st.subheader("7 Farklı Ekol — Tam Market & Güven Puanı Analizi")
    if "secili_mac" not in st.session_state:
        st.info("Önce 1. sekmeden bir maç seçin veya 4. sekmeden manuel maç girin.")
    else:
        sm = st.session_state["secili_mac"]
        st.markdown(f"### 🎯 {sm['ev']} vs {sm['dep']} ({sm['spor']})")
        
        m_ozet = sm["marketler"]
        col_m1, col_m2, col_m3 = st.columns(3)
        col_m1.info(f"**Taraf Oranları:** {m_ozet.get('h2h')}")
        col_m2.info(f"**Handikap:** {m_ozet.get('spreads')}")
        col_m3.info(f"**Alt/Üst:** {m_ozet.get('totals')}")

        hedef_oranlar_input = st.text_input(
            "Oynayacağınız Büro / İddaa Oranlarını Yazın (Tüm marketleri kıyaslaması için)",
            value="MS1: 1.85, MS0: 3.40, MS2: 3.90, 2.5 Üst: 1.75, KG Var: 1.65"
        )

        if st.button("🚀 7 Analisti Eşzamanlı Çalıştır (Derin Tarama)", type="primary"):
            with st.spinner("7 analist kendi ekollerine göre canlı istatistikleri, sakatlıkları ve tüm oran marketlerini denetliyor..."):
                api_ozet = api_sports_derin_veri_cek(sm["spor"], sm["ev"], sm["dep"])
                
                poisson_sonuc = None
                if api_ozet:
                    ev_bek = (api_ozet[0]["atilan_ort"] + api_ozet[1]["yenilen_ort"]) / 2
                    dep_bek = (api_ozet[1]["atilan_ort"] + api_ozet[0]["yenilen_ort"]) / 2
                    poisson_sonuc = mac_poisson_matrisi(ev_bek, dep_bek)
                    st.session_state["son_poisson"] = poisson_sonuc
                else:
                    st.session_state["son_poisson"] = None

                sonuc_json, hata = sendika_7_analist_calistir(
                    sm["spor"], sm["ev"], sm["dep"], sm["marketler"],
                    hedef_oranlar_input, api_ozet, poisson_sonuc
                )
                if hata:
                    st.error(hata)
                else:
                    st.session_state["sendika_sonuc"] = sonuc_json

        if st.session_state.get("son_poisson"):
            st.markdown("#### 🧮 Matematiksel Poisson Olasılık Matrisi")
            st.dataframe(pd.DataFrame([st.session_state["son_poisson"]]), use_container_width=True, hide_index=True)

        if "sendika_sonuc" in st.session_state:
            sj = st.session_state["sendika_sonuc"]
            st.markdown("---")
            st.markdown(f"**📌 Sendika Yönetici Özeti:** {sj.get('mac_genel_ozet', '')}")
            
            t_analiz = sj.get("tum_oran_marketleri_analizi", {})
            mc1, mc2, mc3 = st.columns(3)
            mc1.success(f"**Taraf (1X2/ML) Analizi:**\n\n{t_analiz.get('taraf_h2h', '')}")
            mc2.warning(f"**Handikap / Spread Analizi:**\n\n{t_analiz.get('handikap_spread', '')}")
            mc3.info(f"**Alt / Üst Analizi:**\n\n{t_analiz.get('toplam_alt_ust', '')}")

            st.markdown("---")
            st.markdown("### 🧠 7 Analistin Bireysel Kararları ve Güven Puanları (/20)")

            analist_ciktilari = sj.get("analistler", [])
            oyna_sayisi = sum(1 for a in analist_ciktilari if a.get("karar") == "OYNA")
            pas_sayisi = len(analist_ciktilari) - oyna_sayisi
            st.caption(f"Konsensüs Dağılımı: **{oyna_sayisi} Analist OYNA** | **{pas_sayisi} Analist PAS GEÇ**")

            for idx, a_veri in enumerate(analist_ciktilari):
                karne = analist_karne_getir(a_veri.get("analist_id", ""))
                karar = a_veri.get("karar", "PAS GEÇ")
                guven = a_veri.get("guven_20", 0)
                
                baslik_ikon = "✅" if karar == "OYNA" else "⛔"
                guven_etiketi = f"Güven: {guven}/20" if karar == "OYNA" else "PAS GEÇTİ"
                
                with st.container(border=True):
                    top_c1, top_c2 = st.columns([3, 1])
                    with top_c1:
                        st.markdown(f"#### {baslik_ikon} {a_veri.get('analist_ad')} — `{karar}` ({guven_etiketi})")
                        st.caption(f"Geçmiş Karne: **%{karne['isabet']} İsabet** ({karne['kazanan']}G - {karne['kaybeden']}M) | Net Kâr: **{karne['net_birim']:+.2f}u** | Pas Geçtiği Maç: {karne['pas_sayisi']}")
                    with top_c2:
                        if karar == "OYNA":
                            st.metric("Tercih & Oran", f"{a_veri.get('secim')}", f"@{a_veri.get('hedef_oran')} (EV: %{a_veri.get('ev_yuzde')})")
                        else:
                            st.metric("Durum", "PAS GEÇ", "Edge Yetersiz")

                    if karar == "OYNA":
                        st.write(f"**Market:** {a_veri.get('market')} | **Adil Oran:** `{a_veri.get('adil_oran')}` | **Önerilen Birim:** `{a_veri.get('birim_onerisi')}u`")
                    
                    st.write(f"**📊 Piyasa & Matematik Analizi:** {a_veri.get('piyasa_ve_matematik')}")
                    st.write(f"**🔍 Kalabalığın Kaçırdığı Detay:** {a_veri.get('kalabaligin_kacirdigi')}")
                    st.write(f"**⚠️ Tezi Bozacak Tek Risk:** {a_veri.get('tezi_bozacak_risk')}")

                    if st.button(f"Bu Analistin Kararını Veritabanına Kaydet ({karar})", key=f"save_a_{idx}"):
                        c = conn.cursor()
                        c.execute('''INSERT INTO tahminler 
                                     (tarih, spor, mac, analist_id, analist_ad, karar, market, secim, oran, adil_oran, ev_yuzde, guven_20, birim) 
                                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                                  (datetime.now().strftime("%Y-%m-%d %H:%M"), sm["spor"], f"{sm['ev']} - {sm['dep']}",
                                   a_veri.get("analist_id"), a_veri.get("analist_ad"), karar, a_veri.get("market", "-"),
                                   a_veri.get("secim", "PAS GEÇ"), float(a_veri.get("hedef_oran", 0.0)),
                                   float(a_veri.get("adil_oran", 0.0)), float(a_veri.get("ev_yuzde", 0.0)),
                                   int(guven), float(a_veri.get("birim_onerisi", 0.0))))
                        conn.commit()
                        st.success(f"{a_veri.get('analist_ad')} kaydı başarıyla işlendi!")

            if st.button("💾 7 Analistin Tamamını Toplu Olarak Geçmişe Kaydet"):
                c = conn.cursor()
                for a_veri in analist_ciktilari:
                    c.execute('''INSERT INTO tahminler 
                                 (tarih, spor, mac, analist_id, analist_ad, karar, market, secim, oran, adil_oran, ev_yuzde, guven_20, birim) 
                                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                              (datetime.now().strftime("%Y-%m-%d %H:%M"), sm["spor"], f"{sm['ev']} - {sm['dep']}",
                               a_veri.get("analist_id"), a_veri.get("analist_ad"), a_veri.get("karar", "PAS GEÇ"),
                               a_veri.get("market", "-"), a_veri.get("secim", "PAS GEÇ"),
                               float(a_veri.get("hedef_oran", 0.0)), float(a_veri.get("adil_oran", 0.0)),
                               float(a_veri.get("ev_yuzde", 0.0)), int(a_veri.get("guven_20", 0)),
                               float(a_veri.get("birim_onerisi", 0.0))))
                conn.commit()
                st.success("7 analistin tüm kararları veritabanına kaydedildi!")

# --- SEKME 3: 7 ANALİST KARNELERİ & GEÇMİŞ ---
with sekme3:
    st.subheader("🏆 7 Analistin Bireysel Geçmişleri, Başarı Yüzdeleri ve Kasa Performansları")
    
    for a in ANALISTLER:
        k = analist_karne_getir(a["id"])
        with st.expander(f"👤 {a['ad']} ({a['unvan']})  —  İsabet: %{k['isabet']} | Net: {k['net_birim']:+.2f}u | Oynanan: {k['toplam_oynanan']} / Pas: {k['pas_sayisi']}"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Başarı Yüzdesi", f"%{k['isabet']}")
            c2.metric("Net Kâr / Zarar", f"{k['net_birim']:+.2f} u")
            c3.metric("Kazanma / Kayıp", f"{k['kazanan']}G - {k['kaybeden']}M")
            c4.metric("Pas Geçilen Maç", f"{k['pas_sayisi']} Maç")
            st.write(f"**Son 10 İşlem Formu:** {k['son_form']}")
            st.caption(f"Uzmanlık Disiplini: {a['ekol']}")
            
            if not k["gecmis_df"].empty:
                st.dataframe(
                    k["gecmis_df"][["id", "tarih", "spor", "mac", "karar", "market", "secim", "oran", "guven_20", "birim", "durum", "kar_zarar"]],
                    use_container_width=True,
                    hide_index=True
                )

    st.markdown("---")
    st.markdown("#### ⚙️ Sonuç Güncelle (Kazandı / Kaybetti / İade)")
    tum_df = pd.read_sql_query("SELECT * FROM tahminler WHERE karar = 'OYNA' ORDER BY id DESC", conn)
    if not tum_df.empty:
        u1, u2, u3 = st.columns(3)
        with u1:
            secili_id = st.selectbox("İşlem ID Seçin", tum_df["id"].tolist(), format_func=lambda x: f"ID #{x} - {tum_df[tum_df['id']==x]['analist_ad'].values[0]} ({tum_df[tum_df['id']==x]['mac'].values[0]})")
        with u2:
            yeni_durum = st.selectbox("Maç Sonucu", ["Kazandı", "Kaybetti", "İade"])
        with u3:
            if st.button("Karneyi Güncelle ✅"):
                satir = tum_df[tum_df["id"] == secili_id].iloc[0]
                if yeni_durum == "Kazandı":
                    kz = round((satir["oran"] - 1.0) * satir["birim"], 2)
                elif yeni_durum == "Kaybetti":
                    kz = -satir["birim"]
                else:
                    kz = 0.0
                c = conn.cursor()
                c.execute("UPDATE tahminler SET durum = ?, kar_zarar = ? WHERE id = ?", (yeni_durum, kz, secili_id))
                conn.commit()
                st.success("Karne güncellendi!")
                st.rerun()
    else:
        st.info("Sonuç güncellenecek aktif 'OYNA' kaydı henüz yok.")

# --- SEKME 4: MANUEL MAÇ & ÖZEL ORAN GİRİŞİ ---
with sekme4:
    st.subheader("✍️ Manuel Maç & Çoklu Market Girişi (Tüm Branşlar & Alt Ligler)")
    m_spor = st.selectbox("Branş Seçin", ["Soccer (Futbol)", "Ice Hockey (NHL)", "Basketball (NBA/Euroleague)", "Tennis (ATP/WTA)"], key="m_spor_v3")
    col_t1, col_t2 = st.columns(2)
    with col_t1:
        m_ev = st.text_input("Ev Sahibi / 1. Oyuncu")
    with col_t2:
        m_dep = st.text_input("Deplasman / 2. Oyuncu")

    st.markdown("##### Küresel Büro / Pinnacle Referans Oranları")
    o1, o2, o3 = st.columns(3)
    with o1:
        p_ev = st.number_input("Ev / 1. Oyuncu Oranı", min_value=1.01, value=1.95, step=0.05)
        p_ber = st.number_input("Beraberlik (Tenis/NBA ise 0 bırakın)", min_value=0.0, value=3.40, step=0.05)
        p_dep = st.number_input("Deplasman / 2. Oyuncu Oranı", min_value=1.01, value=3.80, step=0.05)
    with o2:
        p_hcap_ev = st.number_input("Handikap Ev Oranı", min_value=1.01, value=1.90, step=0.05)
        p_hcap_dep = st.number_input("Handikap Dep Oranı", min_value=1.01, value=1.90, step=0.05)
    with o3:
        p_ust = st.number_input("Toplam Üst Oranı", min_value=1.01, value=1.85, step=0.05)
        p_alt = st.number_input("Toplam Alt Oranı", min_value=1.01, value=1.95, step=0.05)

    if st.button("7 Analiste Gönder (Sendika Odasına Aktar) 🚀"):
        if m_ev and m_dep:
            h2h_dict = {m_ev: p_ev, m_dep: p_dep}
            if p_ber > 1.0:
                h2h_dict["Beraberlik"] = p_ber
            st.session_state["secili_mac"] = {
                "spor": m_spor,
                "ev": m_ev,
                "dep": m_dep,
                "marketler": {
                    "buro": "Manuel Giriş / Pinnacle Ref",
                    "h2h": h2h_dict,
                    "spreads": {f"{m_ev} Handikap": p_hcap_ev, f"{m_dep} Handikap": p_hcap_dep},
                    "totals": {"Üst": p_ust, "Alt": p_alt}
                }
            }
            st.success("Maç ve tüm market oranları Sendika Odasına aktarıldı! '2️⃣ 7 Analistli Sendika Odası' sekmesine geçin.")
        else:
            st.error("Lütfen iki tarafın da adını girin.")
