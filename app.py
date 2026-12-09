import streamlit as st
import requests
import sqlite3
import json
from datetime import datetime
from google import genai
from google.genai import types

# ==============================================================================
# 1. MOBİL / IPAD UYGULAMA GÖRÜNÜMÜ (CENTERED MOBILE CONTAINER CSS)
# ==============================================================================
st.set_page_config(
    page_title="BetQuant AI • 7 Analist",
    page_icon="🎯",
    layout="centered",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@600;700&display=swap');

    /* Streamlit varsayılan kalabalığını gizle */
    #MainMenu, footer, header {visibility: hidden;}
    .block-container {
        max-width: 540px !important;
        padding-top: 1.2rem !important;
        padding-bottom: 3rem !important;
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }

    .stApp {
        background-color: #090B10;
        color: #F3F4F6;
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    /* Mobil Üst Bar */
    .app-topbar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 12px 16px;
        background: #121620;
        border: 1px solid #1F2633;
        border-radius: 16px;
        margin-bottom: 16px;
    }
    .app-logo {
        font-weight: 800;
        font-size: 1.1rem;
        letter-spacing: -0.02em;
        color: #FFFFFF;
    }
    .app-badge {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        background: rgba(16, 185, 129, 0.14);
        color: #34D399;
        padding: 4px 10px;
        border-radius: 99px;
        border: 1px solid rgba(16, 185, 129, 0.3);
    }

    /* Ortak Konsensüs Özet Kartı */
    .consensus-box {
        background: linear-gradient(145deg, #131926 0%, #0E131D 100%);
        border: 1px solid #263147;
        border-radius: 18px;
        padding: 18px;
        margin: 14px 0 18px 0;
        box-shadow: 0 8px 24px rgba(0,0,0,0.35);
    }
    .consensus-tag {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #60A5FA;
        margin-bottom: 6px;
    }
    .consensus-pick {
        font-size: 1.25rem;
        font-weight: 800;
        color: #FFFFFF;
        margin-bottom: 8px;
    }
    .consensus-meta {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
        margin-bottom: 10px;
    }
    .meta-chip {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        padding: 4px 10px;
        border-radius: 8px;
        background: #1B2333;
        color: #E5E7EB;
        border: 1px solid #2D3748;
    }
    .meta-chip-green {
        background: rgba(16, 185, 129, 0.15);
        color: #34D399;
        border-color: rgba(16, 185, 129, 0.35);
    }

    /* Mobil Analist Kartı */
    .analyst-card {
        background: #121620;
        border: 1px solid #1E2533;
        border-radius: 16px;
        padding: 15px 16px;
        margin-bottom: 12px;
    }
    .analyst-top {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 10px;
    }
    .analyst-name {
        font-weight: 700;
        font-size: 0.95rem;
        color: #F9FAFB;
    }
    .analyst-spec {
        font-size: 0.74rem;
        color: #9CA3AF;
        margin-top: 2px;
    }
    .pick-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        background: #0B0E14;
        border: 1px solid #1C2331;
        border-radius: 12px;
        padding: 10px 12px;
        margin-bottom: 9px;
    }
    .pick-text {
        font-weight: 700;
        font-size: 0.92rem;
        color: #FFFFFF;
    }
    .pick-pass {
        font-weight: 700;
        font-size: 0.88rem;
        color: #F87171;
    }
    .odds-stake {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 4px 9px;
        border-radius: 8px;
        background: rgba(59, 130, 246, 0.16);
        color: #60A5FA;
        border: 1px solid rgba(59, 130, 246, 0.35);
    }
    .odds-stake-high {
        background: rgba(16, 185, 129, 0.16);
        color: #34D399;
        border-color: rgba(16, 185, 129, 0.35);
    }
    .odds-stake-pass {
        background: rgba(239, 68, 68, 0.12);
        color: #F87171;
        border-color: rgba(239, 68, 68, 0.25);
    }
    .analyst-note {
        font-size: 0.82rem;
        color: #D1D5DB;
        line-height: 1.45;
    }

    /* Mobil Seçim Kutuları ve Butonlar */
    .stSelectbox > div > div {
        background-color: #121620 !important;
        border: 1px solid #242C3D !important;
        border-radius: 12px !important;
        color: #FFFFFF !important;
    }
    .stButton > button {
        border-radius: 14px !important;
        height: 48px !important;
        font-weight: 700 !important;
        font-size: 0.95rem !important;
        background: linear-gradient(90deg, #2563EB 0%, #1D4ED8 100%) !important;
        border: none !important;
        color: white !important;
        box-shadow: 0 4px 14px rgba(37, 99, 235, 0.35) !important;
    }
    .stTabs [data-baseweb="tab-list"] {
        background-color: #121620;
        padding: 5px;
        border-radius: 14px;
        border: 1px solid #1F2633;
        justify-content: space-between;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px;
        font-size: 0.82rem;
        font-weight: 600;
        padding: 6px 12px;
        color: #9CA3AF;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1E2638 !important;
        color: #FFFFFF !important;
    }
</style>
""", unsafe_allow_html=True)

# ==============================================================================
# 2. 7 UZMAN ANALİST TANIMLARI
# ==============================================================================
ANALISTLER = [
    {"id": "xg_model", "ad": "1. İstatistik & xG Modeli", "uzmanlik": "Gol beklentisi, şut kalitesi ve form analizi"},
    {"id": "odds_value", "ad": "2. Oran & Değer (Value) Analisti", "uzmanlik": "Küresel piyasa vs TR İddaa oran farkı"},
    {"id": "squad_news", "ad": "3. Kadro & Sakatlık İstihbaratı", "uzmanlik": "Son dakika eksikler, cezalılar ve rotasyon"},
    {"id": "totals_guru", "ad": "4. Alt/Üst & KG Uzmanı", "uzmanlik": "Maç temposu, gol baremleri ve karşılıklı gol"},
    {"id": "handicap_pro", "ad": "5. Handikap & Skor Farkı Analisti", "uzmanlik": "TR İddaa H1/H0/H2 ve fark marjı beklentisi"},
    {"id": "motivation", "ad": "6. Motivasyon & İç/Dış Saha Analisti", "uzmanlik": "Fikstür yoğunluğu, derbi ve saha avantajı"},
    {"id": "risk_chief", "ad": "7. Baş Risk Denetçisi", "uzmanlik": "Sürpriz riski kontrolü ve nihai Stake onayı"}
]

# ==============================================================================
# 3. VERİTABANI VE API BAĞLANTILARI
# ==============================================================================
def init_db():
    conn = sqlite3.connect("mobile_quant_v1.db", check_same_thread=False)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS kayitlar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tarih TEXT,
            mac TEXT,
            analist TEXT,
            tercih TEXT,
            iddaa_oran REAL,
            stake INTEGER,
            yorum TEXT,
            durum TEXT DEFAULT 'Bekliyor'
        )
    ''')
    conn.commit()
    return conn

conn = init_db()

ODDS_API_KEY = st.secrets.get("ODDS_API_KEY", "")
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")

@st.cache_data(ttl=1800)
def getir_sporlar(api_key):
    r = requests.get(f"https://api.the-odds-api.com/v4/sports/?apiKey={api_key}", timeout=15)
    if r.status_code != 200:
        return None, f"Bülten bağlantı hatası ({r.status_code})"
    return r.json(), None

@st.cache_data(ttl=600)
def getir_maclar(api_key, sport_key):
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
    params = {"apiKey": api_key, "regions": "eu", "markets": "h2h,totals", "oddsFormat": "decimal"}
    r = requests.get(url, params=params, timeout=15)
    if r.status_code != 200:
        return None, f"Maç listesi alınamadı ({r.status_code})"
    return r.json(), None

def analiz_yap_7_analist(mac_adi, lig_adi, piyasa_verisi):
    client = genai.Client(api_key=GEMINI_API_KEY)
    
    analist_listesi_str = "\n".join([f"- {a['ad']} ({a['uzmanlik']})" for a in ANALISTLER])

    prompt = f"""
Sen 7 bağımsız spor analistinden oluşan profesyonel bir tahmin ekibini yönetiyorsun.
Görevin: Seçilen maç için arka planda Google Search yaparak güncel sakatlıkları, kadroları, son maç formlarını ve Türkiye İddaa (Nesine / Bilyoner / Misli) güncel oranlarını araştırmak ve 7 analistin her biri için net bir TR İddaa tercihi, İddaa oranı ve 1-10 arası Stake önerisi üretmektir.

MAÇ: {mac_adi} ({lig_adi})
KÜRESEL PİYASA REFERANS VERİLERİ: {piyasa_verisi}

7 ANALİST:
{analist_listesi_str}

KURALLAR:
1. SADECE Türkiye İddaa bülteninde olan marketleri öner: MS 1, MS 0, MS 2, 1-X ÇŞ, 1-2 ÇŞ, X-2 ÇŞ, Handikaplı MS (H1/H0/H2), 1.5 Üst, 2.5 Üst, 2.5 Alt, 3.5 Üst, KG Var, KG Yok, İY 0.5 Üst veya Basketbol MS 1 / MS 2 / Toplam Sayı Alt-Üst.
2. ASLA Asya Handikap veya yabancı terimler kullanma.
3. "iddaa_oran" alanına bu tercihin Türkiye İddaa'daki güncel (veya piyasa marjına göre kalibre edilmiş gerçekçi) oranını yaz (Örn: 1.72).
4. "stake" alanı 1 ile 10 arasında tam sayıdır (1-3: Düşük güven, 4-6: Orta güven, 7-8: Yüksek güven, 9-10: Çok yüksek güven). Değer yoksa tercihe "PAS", stake değerine 0 yaz.
5. "yorum" alanı mobilde rahat okunacak şekilde tek veya iki net cümle olsun.
6. SADECE aşağıdaki geçerli JSON formatını döndür:

{{
  "ortak_karar": {{
    "ana_tercih": "Örn: KG Var veya 2.5 Üst",
    "tahmini_iddaa_orani": 1.68,
    "ortalama_stake": 7,
    "ozet": "7 analistin ortak maç özeti (maksimum 2 cümle)."
  }},
  "analistler": [
    {{
      "ad": "1. İstatistik & xG Modeli",
      "uzmanlik": "Gol beklentisi, şut kalitesi ve form analizi",
      "tercih": "2.5 Üst",
      "iddaa_oran": 1.74,
      "stake": 7,
      "yorum": "Her iki takımın son 5 maçlık gol beklentisi toplam 3.1 seviyesinde; tempo yüksek."
    }}
  ]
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
    
    txt = response.text.strip()
    if txt.startswith("```json"):
        txt = txt[7:]
    if txt.startswith("```"):
        txt = txt[3:]
    if txt.endswith("```"):
        txt = txt[:-3]
    return json.loads(txt.strip())

# ==============================================================================
# 4. MOBİL ÜST BAR & SEKMELER
# ==============================================================================
st.markdown("""
<div class="app-topbar">
    <div class="app-logo">🎯 BetQuant <span style="color:#3B82F6;">AI</span></div>
    <div class="app-badge">● TR İDDAA • 7 ANALİST</div>
</div>
""", unsafe_allow_html=True)

tab_analiz, tab_gecmis = st.tabs(["⚡ Maç Analizi", "📋 Geçmiş & Başarı"])

# ------------------------------------------------------------------------------
# SEKME 1: DOĞRUDAN MAÇ SEÇİMİ VE 7 ANALİST ÇIKTISI
# ------------------------------------------------------------------------------
with tab_analiz:
    if not ODDS_API_KEY or not GEMINI_API_KEY:
        st.error("API anahtarları eksik. Streamlit Secrets ayarlarını kontrol edin.")
    else:
        sporlar, hata = getir_sporlar(ODDS_API_KEY)
        if hata:
            st.error(hata)
        elif sporlar:
            spor_secenekleri = {f"{s['title']} ({s['group']})": s["key"] for s in sporlar if s.get("active")}
            secili_lig = st.selectbox("Lig / Turnuva", list(spor_secenekleri.keys()), label_visibility="collapsed")
            
            maclar, mac_hata = getir_maclar(ODDS_API_KEY, spor_secenekleri[secili_lig])
            if mac_hata:
                st.error(mac_hata)
            elif not maclar:
                st.info("Bu ligde şu an aktif bülten maçı bulunmuyor.")
            else:
                mac_map = {}
                for m in maclar:
                    ev, dep = m["home_team"], m["away_team"]
                    saat = m["commence_time"]
                    tarih_gun = m["commence_time"]
                    etiket = f"{ev} - {dep}  ({tarih_gun} • {saat})"
                    
                    oran_ozet = {}
                    for bm in m.get("bookmakers", [])[:2]:
                        for mkt in bm.get("markets", []):
                            if mkt["key"] == "h2h":
                                oran_ozet["MS"] = {o["name"]: o["price"] for o in mkt["outcomes"]}
                            elif mkt["key"] == "totals":
                                oran_ozet["Alt/Üst"] = {f"{o['name']} {o.get('point','')}": o["price"] for o in mkt["outcomes"]}
                    mac_map[etiket] = {"mac": f"{ev} vs {dep}", "oranlar": oran_ozet}
                
                secili_mac_etiket = st.selectbox("Karşılaşma Seç", list(mac_map.keys()), label_visibility="collapsed")
                secili_veri = mac_map[secili_mac_etiket]
                
                if st.button("🚀 7 Analist ile Maçı Çözümle", use_container_width=True):
                    with st.spinner("7 analist kadroları, xG verilerini ve TR İddaa oranlarını tarıyor..."):
                        try:
                            sonuc = analiz_yap_7_analist(
                                secili_veri["mac"],
                                secili_lig,
                                json.dumps(secili_veri["oranlar"], ensure_ascii=False)
                            )
                            st.session_state["son_analiz"] = {
                                "mac": secili_veri["mac"],
                                "data": sonuc
                            }
                            
                            # Veritabanına kaydet
                            c = conn.cursor()
                            bugun = datetime.now().strftime("%d.%m %H:%M")
                            for a in sonuc.get("analistler", []):
                                c.execute(
                                    "INSERT INTO kayitlar (tarih, mac, analist, tercih, iddaa_oran, stake, yorum) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                    (bugun, secili_veri["mac"], a.get("ad"), a.get("tercih"), float(a.get("iddaa_oran") or 1.0), int(a.get("stake") or 0), a.get("yorum"))
                                )
                            conn.commit()
                        except Exception as e:
                            st.error(f"Analiz sırasında hata oluştu: {e}")

                # Sonuçları Mobil Kartlar Halinde Göster
                if "son_analiz" in st.session_state:
                    aktif = st.session_state["son_analiz"]
                    data = aktif["data"]
                    ortak = data.get("ortak_karar", {})
                    
                    # Ortak Konsensüs Kartı
                    st.markdown(f"""
                    <div class="consensus-box">
                        <div class="consensus-tag">🏆 7 ANALİST ORTAK KARARI • {aktif['mac']}</div>
                        <div class="consensus-pick">{ortak.get('ana_tercih', 'PAS')}</div>
                        <div class="consensus-meta">
                            <span class="meta-chip meta-chip-green">İddaa Oran: {ortak.get('tahmini_iddaa_orani', '-')}</span>
                            <span class="meta-chip">Ortalama Stake: {ortak.get('ortalama_stake', 0)}/10</span>
                        </div>
                        <div class="analyst-note">{ortak.get('ozet', '')}</div>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    # 7 Analistin Bireysel Mobil Kartları
                    for a in data.get("analistler", []):
                        tercih = a.get("tercih", "PAS")
                        oran = a.get("iddaa_oran", 1.0)
                        stake = int(a.get("stake", 0))
                        pas_mi = ("PAS" in tercih.upper()) or (stake == 0)
                        
                        if pas_mi:
                            pill_cls = "odds-stake odds-stake-pass"
                            sag_rozet = "PAS • 0/10"
                            tercih_html = f'<span class="pick-pass">İşlem Yok (PAS)</span>'
                        else:
                            pill_cls = "odds-stake odds-stake-high" if stake >= 7 else "odds-stake"
                            sag_rozet = f"Oran: {oran} • Stake: {stake}/10"
                            tercih_html = f'<span class="pick-text">🎯 {tercih}</span>'
                        
                        st.markdown(f"""
                        <div class="analyst-card">
                            <div class="analyst-top">
                                <div>
                                    <div class="analyst-name">{a.get('ad')}</div>
                                    <div class="analyst-spec">{a.get('uzmanlik')}</div>
                                </div>
                            </div>
                            <div class="pick-row">
                                {tercih_html}
                                <span class="{pill_cls}">{sag_rozet}</span>
                            </div>
                            <div class="analyst-note">{a.get('yorum')}</div>
                        </div>
                        """, unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# SEKME 2: GEÇMİŞ TAHMİNLER VE SONUÇLANDIRMA
# ------------------------------------------------------------------------------
with tab_gecmis:
    c = conn.cursor()
    c.execute("SELECT id, tarih, mac, analist, tercih, iddaa_oran, stake, durum FROM kayitlar WHERE tercih NOT LIKE '%PAS%' ORDER BY id DESC LIMIT 50")
    rows = c.fetchall()
    
    if not rows:
        st.info("Henüz kaydedilmiş aktif bir tahmin bulunmuyor.")
    else:
        kazanan = sum(1 for r in rows if r[7] == "Kazandı")
        kaybeden = sum(1 for r in rows if r[7] == "Kaybetti")
        toplam_sonuc = kazanan + kaybeden
        yuzde = round((kazanan / toplam_sonuc * 100), 1) if toplam_sonuc > 0 else 0
        
        st.markdown(f"""
        <div class="consensus-box" style="margin-top:0;">
            <div class="consensus-tag">📊 PERFORMANS ÖZETİ</div>
            <div class="consensus-meta" style="margin-top:8px; margin-bottom:0;">
                <span class="meta-chip meta-chip-green">Kazanan: {kazanan}</span>
                <span class="meta-chip">Kaybeden: {kaybeden}</span>
                <span class="meta-chip">Başarı: %{yuzde}</span>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        bekleyenler = [r for r in rows if r[7] == "Bekliyor"]
        if bekleyenler:
            secim_map = {f"#{r[0]} | {r[2]} • {r[4]} ({r[5]})": r[0] for r in bekleyenler}
            secilen_kayit = st.selectbox("Sonuçlandırılacak Tahmin", list(secim_map.keys()))
            c1, c2 = st.columns(2)
            with c1:
                if st.button("✅ Kazandı", use_container_width=True):
                    c.execute("UPDATE kayitlar SET durum='Kazandı' WHERE id=?", (secim_map[secilen_kayit],))
                    conn.commit()
                    st.rerun()
            with c2:
                if st.button("❌ Kaybetti", use_container_width=True):
                    c.execute("UPDATE kayitlar SET durum='Kaybetti' WHERE id=?", (secim_map[secilen_kayit],))
                    conn.commit()
                    st.rerun()
        
        for r in rows[:15]:
            durum_renk = "#34D399" if r[7] == "Kazandı" else ("#F87171" if r[7] == "Kaybetti" else "#9CA3AF")
            st.markdown(f"""
            <div class="analyst-card" style="padding:12px 14px;">
                <div style="display:flex; justify-content:space-between; font-size:0.75rem; color:#9CA3AF; margin-bottom:4px;">
                    <span>{r[2]}</span>
                    <span style="color:{durum_renk}; font-weight:700;">{r[7]}</span>
                </div>
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <span style="font-weight:700; font-size:0.88rem; color:#FFF;">{r[4]} <span style="color:#60A5FA;">@{r[5]}</span></span>
                    <span style="font-family:'JetBrains Mono',monospace; font-size:0.75rem; color:#D1D5DB;">Stake {r[6]}/10 • {r[3].split('.')[1].strip()}</span>
                </div>
            </div>
            """, unsafe_allow_html=True)
