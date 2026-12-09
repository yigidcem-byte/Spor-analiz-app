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
        "ekol": "Sadece gol/sayı beklentisi (xG, xGA, Corsi 5v5, Pace, Elo), şut kalitesi ve matematiksel dağılım modellerine odaklanır. Duygusal yorum yapmaz."
    },
    {
        "id": "sharp_market",
        "ad": "Selim Karahan",
        "unvan": "Keskin Büro & Line Movement Uzmanı",
        "ekol": "Açılış-kapanış oran hareketlerini (CLV), marjsız gerçek olasılıkları (No-Vig Fair Odds), halka açık tuzak oranları (Public Fade) ve sendika parası akışını inceler."
    },
    {
        "id": "tactical_coach",
        "ad": "Emre Özdemir",
        "unvan": "Taktiksel Eşleşme & Kadro Analisti",
        "ekol": "Diziliş uyumsuzluklarını (matchup), sakat/cezalı eksiklerini, fikstür yorgunluğunu (back-to-back / seyahat), hakem/hava koşullarını ve rotasyon ihtimalini tarar."
    },
    {
        "id": "totals_specialist",
        "ad": "Melis Demir",
        "unvan": "Alt/Üst & Tempo Mühendisi (Totals Desk)",
        "ekol": "Taraf bahislerinden ziyade barem verimliliğine (Alt/Üst), maçın hızına, geçiş hücumu sıklığına ve son periyot/ikinci yarı tempo kırılmalarına odaklanır."
    },
    {
        "id": "handicap_arb",
        "ad": "Kerem Yılmaz",
        "unvan": "Asya Handikap & Spread Uzmanı",
        "ekol": "Galibiyetten ziyade fark marjlarını (Spread / Asya Handikap), tek farkla biten maç eğilimlerini, çöp zaman (garbage time) risklerini ve +handikap değerini ölçer."
    },
    {
        "id": "situational_edge",
        "ad": "Bora Aydın",
        "unvan": "Durumsal Motivasyon & Reaksiyon Analisti",
        "ekol": "Derbi psikolojisi, düşme/play-off hattı baskısı, teknik direktör değişimi etkisi, ağır mağlubiyet sonrası reaksiyon (bounce-back) ve iç/dış saha ayrışmasını değerlendirir."
    },
    {
        "id": "risk_cro",
        "ad": "Zeynep Aksoy",
        "unvan": "Baş Risk Yöneticisi (CRO — Veto Yetkili)",
        "ekol": "Diğer 6 analistin bulgularındaki kör noktaları, varyans tuzaklarını ve düşük örneklem yanılgılarını denetler. Edge %3 altındaysa acımasızca PAS geçer."
    }
]

# --- VERİTABANI KURULUMU ---
def init_db():
    conn = sqlite3.connect("syndicate_v3.db", check_same_thread=False)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS tahminler (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tarih TEXT,
            spor TEXT,
            mac TEXT,
            analist_id TEXT,
            analist_ad TEXT,
            secim TEXT,
            market TEXT,
            oran REAL,
            guven_puani INTEGER,
            edge_yuzde REAL,
            gerekce TEXT,
            durum TEXT DEFAULT 'Beklemede'
        )
    ''')
    conn.commit()
    return conn

conn = init_db()

# --- API ANAHTARLARI ---
ODDS_API_KEY = st.secrets.get("ODDS_API_KEY", "")
SPORTS_API_KEY = st.secrets.get("SPORTS_API_KEY", "")
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")

# --- YARDIMCI MATEMATİK FONKSİYONLARI ---
def hesapla_no_vig(oranlar_dict):
    if not oranlar_dict or len(oranlar_dict) < 2:
        return {}, 0.0
    inv_sum = sum(1.0 / v for v in oranlar_dict.values() if v > 1.0)
    if inv_sum == 0:
        return {}, 0.0
    marj = (inv_sum - 1.0) * 100
    fair_probs = {k: round((1.0 / v) / inv_sum * 100, 2) for k, v in oranlar_dict.items() if v > 1.0}
    return fair_probs, round(marj, 2)

@st.cache_data(ttl=1800)
def getir_aktif_sporlar(api_key):
    url = f"https://api.the-odds-api.com/v4/sports/?apiKey={api_key}"
    r = requests.get(url, timeout=15)
    if r.status_code != 200:
        return None, f"API Hatası ({r.status_code}): {r.text}"
    return r.json(), None

@st.cache_data(ttl=600)
def getir_mac_oranlari(api_key, sport_key):
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
    params = {
        "apiKey": api_key,
        "regions": "eu,us",
        "markets": "h2h,spreads,totals",
        "oddsFormat": "decimal"
    }
    r = requests.get(url, params=params, timeout=15)
    if r.status_code != 200:
        return None, f"Oran Çekme Hatası ({r.status_code}): {r.text}"
    return r.json(), None

def analiz_et_7_ekol(mac_adi, spor_adi, market_ozeti, kullanici_oranlari):
    client = genai.Client(api_key=GEMINI_API_KEY)
    
    analist_profilleri_metni = "\n".join(
        [f"- ID: {a['id']} | İsim: {a['ad']} ({a['unvan']}) -> Ekol: {a['ekol']}" for a in ANALISTLER]
    )

    prompt = f"""
Sen kurumsal bir spor bahis sendikasının 7 bağımsız analistini aynı anda simüle eden kantitatif karar motorusun.
Güncel web araması (Google Search) yaparak bu maçla ilgili en son sakatlık, kadro, form, xG, hava durumu ve istatistik verilerini doğrula.

MAÇ: {mac_adi} ({spor_adi})
KESKİN BÜRO (PINNACLE / EU / US) MARJSIZ & HAM PİYASA VERİLERİ:
{market_ozeti}

KULLANICININ OYNAYACAĞI BÜRO / İDDAA ORANLARI:
{kullanici_oranlari if kullanici_oranlari.strip() else "Belirtilmedi (Keskin piyasa oranlarını baz al)."}

7 ANALİST EKOLÜ:
{analist_profilleri_metni}

KURALLAR:
1. Her analist kendi ekolüne sadık kalarak TÜM marketleri (Taraf/MS, Asya Handikap/Spread, Alt/Üst) değerlendirsin.
2. Eğer kullanıcının büro oranında veya keskin büroya kıyasla gerçek bir pozitif beklenen değer (+EV / Edge) YOKSA, o analist kesinlikle "PAS" geçmelidir. Zorlama tahmin kesinlikle yasaktır.
3. Güven puanı 1 ile 20 arasındadır (1-11: PAS, 12-14: Düşük Değer, 15-17: Güçlü Değer, 18-20: Sendika Maksimum Pozisyon). PAS geçilen seçimlerde güven puanı 10 veya altı olmalıdır.
4. Yanıtı SADECE aşağıdaki geçerli JSON formatında döndür, başka hiçbir metin ekleme:

{{
  "analizler": [
    {{
      "analist_id": "quant_xg",
      "analist_ad": "Dr. Arda Kaya",
      "secim": "PAS veya net bahis seçimi (Örn: Deplasman -3.5 Handikap / 2.5 Üst / MS1)",
      "market": "Taraf / Handikap / Alt-Üst / PAS",
      "hedef_oran": 1.85,
      "guven_puani": 14,
      "edge_yuzde": 4.2,
      "gerekce": "Kısa, veriye dayalı, net gerekçe (maksimum 2 cümle)."
    }}
  ],
  "sendika_konsensus": {{
    "ana_karar": "Sendika ortak kararı veya PAS",
    "ortalama_guven": 13.5,
    "ozet_not": "7 analistin ortak risk ve değer özeti."
  }}
}}
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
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
    return json.loads(ham_metin.strip())

# --- ÜST BAŞLIK ---
st.title("🏛️ Syndicate Quant Engine — 7 Analistli Kurumsal Karar Platformu")

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Küresel Bülten & Marketler",
    "🧠 7 Analistli Sendika Odası",
    "📈 7 Analist Karneleri & Geçmiş",
    "✍️ Manuel Maç & Özel Oran Girişi"
])

# --- TAB 1: KÜRESEL BÜLTEN ---
with tab1:
    st.subheader("Küresel Keskin Büro Bülteni ve Marjsız Market Dağılımı")
    if not ODDS_API_KEY:
        st.error("ODDS_API_KEY eksik! Streamlit Secrets ayarlarını kontrol et.")
    else:
        sporlar, hata = getir_aktif_sporlar(ODDS_API_KEY)
        if hata:
            st.error(hata)
        elif sporlar:
            spor_map = {f"[{s['group']}] {s['title']}": s["key"] for s in sporlar if s.get("active")}
            secili_spor_etiket = st.selectbox("Aktif Lig / Branş Seçin:", list(spor_map.keys()))
            secili_spor_key = spor_map[secili_spor_etiket]
            
            maclar, mac_hata = getir_mac_oranlari(ODDS_API_KEY, secili_spor_key)
            if mac_hata:
                st.error(mac_hata)
            elif not maclar:
                st.info("Bu ligde şu an açık oran bulunmuyor.")
            else:
                st.success(f"Toplam {len(maclar)} aktif karşılaşma listelendi.")
                mac_listesi = {}
                for m in maclar:
                    ev = m["home_team"]
                    dep = m["away_team"]
                    baslangic = m["commence_time"][:16].replace("T", " ")
                    etiket = f"{ev} vs {dep} ({baslangic} UTC)"
                    
                    h2h_odds, spread_odds, total_odds = {}, {}, {}
                    for bm in m.get("bookmakers", []):
                        for mkt in bm.get("markets", []):
                            if mkt["key"] == "h2h" and not h2h_odds:
                                h2h_odds = {o["name"]: o["price"] for o in mkt["outcomes"]}
                            elif mkt["key"] == "spreads" and not spread_odds:
                                spread_odds = {f"{o['name']} ({o.get('point', '')})": o["price"] for o in mkt["outcomes"]}
                            elif mkt["key"] == "totals" and not total_odds:
                                total_odds = {f"{o['name']} {o.get('point', '')}": o["price"] for o in mkt["outcomes"]}
                    
                    fair_h2h, marj_h2h = hesapla_no_vig(h2h_odds)
                    mac_listesi[etiket] = {
                        "mac_adi": f"{ev} vs {dep}",
                        "spor": secili_spor_etiket,
                        "h2h": h2h_odds,
                        "fair_h2h": fair_h2h,
                        "marj": marj_h2h,
                        "spreads": spread_odds,
                        "totals": total_odds
                    }
                
                secili_mac_etiket = st.selectbox("Analiz Edilecek Maçı Seçin:", list(mac_listesi.keys()))
                secili_veri = mac_listesi[secili_mac_etiket]
                st.session_state["aktif_mac"] = secili_veri
                
                c1, c2, c3 = st.columns(3)
                with c1:
                    st.markdown("**Taraf Oranları (H2H)**")
                    st.write(secili_veri["h2h"])
                    st.caption(f"Marjsız Gerçek Olasılık (%): {secili_veri['fair_h2h']} | Büro Marjı: %{secili_veri['marj']}")
                with c2:
                    st.markdown("**Handikap / Spread**")
                    st.write(secili_veri["spreads"] if secili_veri["spreads"] else "Veri yok")
                with c3:
                    st.markdown("**Alt / Üst (Totals)**")
                    st.write(secili_veri["totals"] if secili_veri["totals"] else "Veri yok")

# --- TAB 2: 7 ANALİSTLİ SENDİKA ODASI ---
with tab2:
    st.subheader("7 Farklı Ekol — Tam Market & Güven Puanı Analizi")
    aktif_mac = st.session_state.get("aktif_mac")
    
    if not aktif_mac:
        st.warning("Önce 'Küresel Bülten & Marketler' sekmesinden bir maç seçin veya 'Manuel Maç' sekmesini kullanın.")
    else:
        st.markdown(f"### 🎯 {aktif_mac['mac_adi']} ({aktif_mac['spor']})")
        col1, col2, col3 = st.columns(3)
        col1.info(f"Taraf Oranları: {aktif_mac['h2h']}")
        col2.info(f"Handikap: {aktif_mac['spreads']}")
        col3.info(f"Alt/Üst: {aktif_mac['totals']}")
        
        kullanici_oran = st.text_input(
            "Oynayacağınız Büro / İddaa Oranlarını Yazın (Tüm marketleri kıyaslaması için)",
            placeholder="Örn: MS1: 1.85, MS0: 3.40, MS2: 3.90, 2.5 Üst: 1.75, KG Var: 1.65"
        )
        
        if st.button("🚀 7 Analisti Eşzamanlı Çalıştır (Derin Tarama)", type="primary"):
            if not GEMINI_API_KEY:
                st.error("GEMINI_API_KEY eksik!")
            else:
                with st.spinner("7 analist canlı web taraması, xG modelleri ve marjsız oran kıyaslaması yapıyor..."):
                    try:
                        market_ozeti = (
                            f"Taraf (H2H): {aktif_mac['h2h']} | Marjsız Olasılıklar: {aktif_mac['fair_h2h']} | "
                            f"Handikap/Spread: {aktif_mac['spreads']} | Alt/Üst: {aktif_mac['totals']}"
                        )
                        sonuc = analiz_et_7_ekol(
                            aktif_mac["mac_adi"],
                            aktif_mac["spor"],
                            market_ozeti,
                            kullanici_oran
                        )
                        
                        konsensus = sonuc.get("sendika_konsensus", {})
                        st.success(
                            f"**Sendika Konsensüs Kararı:** {konsensus.get('ana_karar')} | "
                            f"**Ortalama Güven:** {konsensus.get('ortalama_guven')}/20\n\n"
                            f"{konsensus.get('ozet_not')}"
                        )
                        
                        c_db = conn.cursor()
                        bugun = datetime.now().strftime("%Y-%m-%d %H:%M")
                        
                        for item in sonuc.get("analizler", []):
                            puan = int(item.get("guven_puani", 10))
                            secim = item.get("secim", "PAS")
                            
                            if "PAS" in secim.upper() or puan <= 11:
                                renk = "🔴"
                            elif puan >= 15:
                                renk = "🟢"
                            else:
                                renk = "🟡"
                                
                            with st.expander(f"{renk} {item['analist_ad']} — Karar: {secim} | Güven: {puan}/20 | Edge: %{item.get('edge_yuzde', 0)}", expanded=True):
                                st.write(f"**Market:** {item.get('market')} | **Hedef Oran:** {item.get('hedef_oran')}")
                                st.write(f"**Analiz:** {item.get('gerekce')}")
                            
                            c_db.execute('''
                                INSERT INTO tahminler (tarih, spor, mac, analist_id, analist_ad, secim, market, oran, guven_puani, edge_yuzde, gerekce)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                bugun,
                                aktif_mac["spor"],
                                aktif_mac["mac_adi"],
                                item.get("analist_id"),
                                item.get("analist_ad"),
                                secim,
                                item.get("market"),
                                float(item.get("hedef_oran") or 1.0),
                                puan,
                                float(item.get("edge_yuzde") or 0.0),
                                item.get("gerekce")
                            ))
                        conn.commit()
                    except Exception as e:
                        st.error(f"Analiz motoru yanıtı işlenirken hata oluştu: {e}")

# --- TAB 3: ANALİST KARNELERİ & ROI TAKİBİ ---
with tab3:
    st.subheader("7 Analistin Performans Karnesi, Başarı Oranı ve ROI Takibi")
    df = pd.read_sql_query("SELECT * FROM tahminler ORDER BY id DESC", conn)
    
    if df.empty:
        st.info("Henüz kaydedilmiş bir analiz bulunmuyor. İlk analizi çalıştırdığınızda karneler burada oluşacaktır.")
    else:
        aktif_bahisler = df[~df["secim"].str.upper().str.contains("PAS")]
        
        st.markdown("#### 🏆 Analist Bazlı Performans Tablosu")
        karne_listesi = []
        for a in ANALISTLER:
            sub = aktif_bahisler[aktif_bahisler["analist_id"] == a["id"]]
            toplam = len(sub)
            kazanan = len(sub[sub["durum"] == "Kazandı"])
            kaybeden = len(sub[sub["durum"] == "Kaybetti"])
            sonuclanan = kazanan + kaybeden
            win_rate = round((kazanan / sonuclanan * 100), 1) if sonuclanan > 0 else 0.0
            
            net_kar = sum(sub[sub["durum"] == "Kazandı"]["oran"] - 1.0) - kaybeden
            roi = round((net_kar / sonuclanan * 100), 1) if sonuclanan > 0 else 0.0
            
            karne_listesi.append({
                "Analist": a["ad"],
                "Ekol": a["unvan"],
                "Toplam Öneri": toplam,
                "Kazanan": kazanan,
                "Kaybeden": kaybeden,
                "Başarı (%)": win_rate,
                "Net Birim": round(net_kar, 2),
                "ROI (%)": roi
            })
        st.dataframe(pd.DataFrame(karne_listesi), use_container_width=True)
        
        st.markdown("#### 📝 Geçmiş Tahminleri Sonuçlandır")
        bekleyenler = df[df["durum"] == "Beklemede"]
        if not bekleyenler.empty:
            secili_id = st.selectbox(
                "Sonucunu Gireceğiniz Kayıt:",
                bekleyenler["id"].tolist(),
                format_func=lambda x: f"#{x} | {bekleyenler[bekleyenler['id']==x]['mac'].values[0]} - {bekleyenler[bekleyenler['id']==x]['analist_ad'].values[0]} ({bekleyenler[bekleyenler['id']==x]['secim'].values[0]} @ {bekleyenler[bekleyenler['id']==x]['oran'].values[0]})"
            )
            yeni_durum = st.radio("Sonuç:", ["Kazandı", "Kaybetti", "İade"], horizontal=True)
            if st.button("Sonucu Kaydet ve ROI Güncelle"):
                c_upd = conn.cursor()
                c_upd.execute("UPDATE tahminler SET durum = ? WHERE id = ?", (yeni_durum, secili_id))
                conn.commit()
                st.success("Kayıt güncellendi!")
                st.rerun()
        
        st.markdown("#### 📋 Tüm Kayıt Geçmişi")
        st.dataframe(df, use_container_width=True)

# --- TAB 4: MANUEL MAÇ GİRİŞİ ---
with tab4:
    st.subheader("Bültende Olmayan Maç veya Özel İddaa Oranı Girişi")
    m_spor = st.text_input("Branş / Lig", value="Futbol - Süper Lig")
    m_mac = st.text_input("Karşılaşma Adı", placeholder="Örn: Galatasaray vs Fenerbahçe")
    m_oranlar = st.text_area(
        "Mevcut Tüm Market Oranları",
        placeholder="Örn: MS1: 2.10, MS0: 3.40, MS2: 3.10 | -0.5 AH: 2.10 / +0.5 AH: 1.75 | 2.5 Üst: 1.68 / 2.5 Alt: 2.12"
    )
    if st.button("Manuel Maçı Sendika Odasına Aktar"):
        if m_mac and m_oranlar:
            st.session_state["aktif_mac"] = {
                "mac_adi": m_mac,
                "spor": m_spor,
                "h2h": m_oranlar,
                "fair_h2h": "Manuel Giriş",
                "marj": 0.0,
                "spreads": m_oranlar,
                "totals": m_oranlar
            }
            st.success(f"'{m_mac}' Sendika Odasına aktarıldı! Şimdi '7 Analistli Sendika Odası' sekmesine geçip analizi başlatabilirsiniz.")
