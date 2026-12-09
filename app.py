import streamlit as st
import requests
import pandas as pd
import numpy as np
import sqlite3
import math
import json
from datetime import datetime
import plotly.graph_objects as go
import plotly.express as px
from google import genai
from google.genai import types

# ==============================================================================
# 1. SAYFA & KURUMSAL TERMİNAL CSS YAPILANDIRMASI
# ==============================================================================
st.set_page_config(
    page_title="AlphaDesk Quant Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600;700&display=swap');

    :root {
        --bg-main: #090C10;
        --bg-card: #11161F;
        --bg-card-hover: #161D29;
        --border-color: #212936;
        --accent-green: #00E676;
        --accent-red: #FF3B30;
        --accent-amber: #FFAB00;
        --accent-blue: #2979FF;
        --text-primary: #F0F6FC;
        --text-muted: #8B949E;
    }

    .stApp {
        background-color: var(--bg-main);
        color: var(--text-primary);
        font-family: 'Inter', sans-serif;
    }

    /* Üst Terminal Barı */
    .terminal-header {
        background: linear-gradient(90deg, #0D1117 0%, #151C28 100%);
        border: 1px solid var(--border-color);
        border-left: 4px solid var(--accent-blue);
        border-radius: 8px;
        padding: 16px 22px;
        margin-bottom: 18px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .terminal-title {
        font-size: 1.35rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #FFFFFF;
        margin: 0;
    }
    .terminal-subtitle {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        color: var(--text-muted);
        margin-top: 4px;
    }
    .status-badge {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.75rem;
        padding: 5px 10px;
        border-radius: 4px;
        background-color: rgba(0, 230, 118, 0.12);
        color: var(--accent-green);
        border: 1px solid rgba(0, 230, 118, 0.3);
    }

    /* KPI Kartları */
    .kpi-card {
        background-color: var(--bg-card);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .kpi-label {
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: var(--text-muted);
        margin-bottom: 6px;
    }
    .kpi-value {
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.25rem;
        font-weight: 700;
        color: var(--text-primary);
    }
    .kpi-sub {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.74rem;
        color: var(--text-muted);
        margin-top: 4px;
    }

    /* Analist Masa Kartları */
    .desk-card {
        background-color: var(--bg-card);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 12px;
        transition: border-color 0.2s ease;
    }
    .desk-card-pass {
        border-left: 4px solid var(--accent-red);
    }
    .desk-card-strong {
        border-left: 4px solid var(--accent-green);
    }
    .desk-card-mod {
        border-left: 4px solid var(--accent-amber);
    }
    .desk-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
    }
    .desk-name {
        font-weight: 700;
        font-size: 0.98rem;
        color: #FFFFFF;
    }
    .desk-role {
        font-size: 0.76rem;
        color: var(--text-muted);
    }
    .mono-pill {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 3px 9px;
        border-radius: 4px;
    }
    .pill-pass { background: rgba(255,59,48,0.15); color: #FF6B6B; border: 1px solid rgba(255,59,48,0.3); }
    .pill-strong { background: rgba(0,230,118,0.15); color: #00E676; border: 1px solid rgba(0,230,118,0.3); }
    .pill-mod { background: rgba(255,171,0,0.15); color: #FFD54F; border: 1px solid rgba(255,171,0,0.3); }

    /* Sekme ve Buton İyileştirmeleri */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background-color: var(--bg-card);
        padding: 6px;
        border-radius: 8px;
        border: 1px solid var(--border-color);
    }
    .stTabs [data-baseweb="tab"] {
        height: 40px;
        border-radius: 6px;
        color: var(--text-muted);
        font-weight: 600;
        font-size: 0.86rem;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1F2937 !important;
        color: #FFFFFF !important;
    }
</style>
""", unsafe_allow_html=True)

# ==============================================================================
# 2. 7 BAĞIMSIZ KANTİTATİF MASA (TR İDDAA & KÜRESEL PİYASA UYUMLU)
# ==============================================================================
ANALIST_MASALARI = [
    {
        "id": "poisson_xg",
        "ad": "Poisson & xG Dağılım Masası",
        "kod": "QUANT-XG",
        "odak": "Gol/sayı beklentisi (xG, xGA), şut kalitesi, hücum/savunma verimliliği ve Poisson olasılık matrisi üzerinden gerçek olasılıkları hesaplar."
    },
    {
        "id": "sharp_clv",
        "ad": "Keskin Büro & Marjsız Oran Masası",
        "kod": "SHARP-NV",
        "odak": "Küresel keskin büroların (Pinnacle/EU) marjsız gerçek olasılıkları (No-Vig) ile TR İddaa oranlarını kıyaslar; düşük marjlı +EV açıklarını yakalar."
    },
    {
        "id": "tactical_intel",
        "ad": "Kadro, Sakatlık & Taktik İstihbarat",
        "kod": "TAC-INTEL",
        "odak": "Canlı web taramasıyla son dakika sakat/cezalı listelerini, fikstür yorgunluğunu, rotasyon ihtimalini ve taktiksel eşleşme üstünlüklerini tarar."
    },
    {
        "id": "totals_pace",
        "ad": "Alt/Üst & Tempo Mühendisliği",
        "kod": "TOTALS-DESK",
        "odak": "1.5 / 2.5 / 3.5 Alt-Üst, KG Var/Yok ve basketbol toplam sayı baremlerinde maç hızı (Pace), geçiş hücumu ve ikinci yarı kırılmalarını inceler."
    },
    {
        "id": "iddaa_handicap",
        "ad": "İddaa Handikap & Fark Marjı Masası",
        "kod": "HCP-MARGIN",
        "odak": "Yalnızca TR İddaa sistemindeki 3 ihtimalli Handikaplı Maç Sonucu (H1 / H0 / H2) ve basketbol handikap baremlerinde fark marjı değerini ölçer."
    },
    {
        "id": "situational_trend",
        "ad": "Durumsal Motivasyon & İç/Dış Saha Modeli",
        "kod": "SIT-ALPHA",
        "odak": "Derbi dinamikleri, küme/şampiyonluk baskısı, teknik direktör değişimi, ağır yenilgi sonrası reaksiyon ve iç/dış saha performans ayrışmasını değerlendirir."
    },
    {
        "id": "cro_risk",
        "ad": "Baş Risk Yöneticisi (CRO — Veto & Kelly)",
        "kod": "CRO-VETO",
        "odak": "Diğer 6 masanın bulgularındaki varyans tuzaklarını ve düşük örneklem yanılgılarını denetler. Edge %3 altındaysa işlemi veto edip PAS geçer."
    }
]

# ==============================================================================
# 3. VERİTABANI & KASA YÖNETİMİ ALTYAPISI
# ==============================================================================
def init_db():
    conn = sqlite3.connect("alphadesk_quant.db", check_same_thread=False)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS islemler (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tarih TEXT,
            spor TEXT,
            mac TEXT,
            masa_id TEXT,
            masa_ad TEXT,
            secim TEXT,
            market TEXT,
            iddaa_oran REAL,
            gercek_olasilik REAL,
            edge_yuzde REAL,
            guven_puani INTEGER,
            kelly_birim REAL,
            gerekce TEXT,
            durum TEXT DEFAULT 'Beklemede'
        )
    ''')
    conn.commit()
    return conn

conn = init_db()

ODDS_API_KEY = st.secrets.get("ODDS_API_KEY", "")
SPORTS_API_KEY = st.secrets.get("SPORTS_API_KEY", "")
GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")

# ==============================================================================
# 4. KANTİTATİF MATEMATİK MOTORU (NO-VIG, POISSON, FRACTIONAL KELLY)
# ==============================================================================
def hesapla_no_vig(oranlar_dict):
    if not oranlar_dict or len(oranlar_dict) < 2:
        return {}, 0.0
    gecerli = {k: float(v) for k, v in oranlar_dict.items() if float(v) > 1.0}
    if len(gecerli) < 2:
        return {}, 0.0
    inv_sum = sum(1.0 / v for v in gecerli.values())
    marj = (inv_sum - 1.0) * 100.0
    fair_probs = {k: round((1.0 / v) / inv_sum * 100.0, 2) for k, v in gecerli.items()}
    return fair_probs, round(marj, 2)

def hesapla_kelly_birim(gercek_olasilik_yuzde, oran, fraksiyon=0.25, max_birim=5.0):
    """Çeyrek Kelly (0.25x) ile maksimum 5 birim (kasanın %5'i) sınırlı kurumsal pozisyon boyutu."""
    if oran <= 1.0 or gercek_olasilik_yuzde <= 0:
        return 0.0
    p = gercek_olasilik_yuzde / 100.0
    q = 1.0 - p
    b = oran - 1.0
    kelly_tam = ((b * p) - q) / b
    if kelly_tam <= 0:
        return 0.0
    onerilen_yuzde = kelly_tam * fraksiyon * 100.0
    return round(min(onerilen_yuzde, max_birim), 2)

def poisson_olasilik(lmbda, k):
    return (math.exp(-lmbda) * (lmbda ** k)) / math.factorial(k)

def uret_poisson_matrisi(ev_gol_ort, dep_gol_ort, max_gol=6):
    matris = np.zeros((max_gol, max_gol))
    for i in range(max_gol):
        for j in range(max_gol):
            matris[i, j] = poisson_olasilik(ev_gol_ort, i) * poisson_olasilik(dep_gol_ort, j)
    
    ms1 = np.sum(np.tril(matris, -1)) * 100
    ms0 = np.sum(np.diag(matris)) * 100
    ms2 = np.sum(np.triu(matris, 1)) * 100
    
    ust_25 = 0.0
    kg_var = 0.0
    for i in range(max_gol):
        for j in range(max_gol):
            if i + j > 2.5:
                ust_25 += matris[i, j] * 100
            if i > 0 and j > 0:
                kg_var += matris[i, j] * 100
                
    return matris, {
        "MS1": round(ms1, 1),
        "MS0": round(ms0, 1),
        "MS2": round(ms2, 1),
        "2.5 Üst": round(ust_25, 1),
        "2.5 Alt": round(100 - ust_25, 1),
        "KG Var": round(kg_var, 1),
        "KG Yok": round(100 - kg_var, 1)
    }

# ==============================================================================
# 5. VERİ ÇEKME & GEMINI 3.5 FLASH LITE ANALİZ MOTORU
# ==============================================================================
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

def calistir_kantitatif_motor(mac_adi, spor_adi, market_ozeti, iddaa_oranlari):
    client = genai.Client(api_key=GEMINI_API_KEY)
    
    masalar_metni = "\n".join(
        [f"- ID: {m['id']} | Masa: {m['ad']} ({m['kod']}) -> Odak: {m['odak']}" for m in ANALIST_MASALARI]
    )

    prompt = f"""
Sen kurumsal bir spor finansı ve kantitatif analiz terminalinin (AlphaDesk Quant) 7 bağımsız uzman masasını yöneten karar motorusun.
Canlı Google Search araması yaparak bu maçla ilgili en güncel kadro, sakatlık, ceza, form durumu, xG istatistikleri ve hava koşullarını doğrula.

KARŞILAŞMA: {mac_adi} ({spor_adi})
KÜRESEL KESKİN PİYASA & MARJSIZ (NO-VIG) OLASILIK VERİLERİ:
{market_ozeti}

KULLANICININ GİRDİĞİ TR İDDAA ORANLARI:
{iddaa_oranlari if iddaa_oranlari.strip() else "Girilmedi (Küresel keskin piyasa oranlarını referans al)."}

7 BAĞIMSIZ KANTİTATİF MASA:
{masalar_metni}

KESİN KURALLAR:
1. SADECE Türkiye yasal İddaa bülteninde bulunan marketleri öner: MS 1, MS 0, MS 2, Çifte Şans (1-X, 1-2, X-2), İddaa Handikaplı Maç Sonucu (H1, H0, H2), 1.5/2.5/3.5 Alt-Üst, KG Var/Yok, İY/MS veya Basketbol Maç Sonucu / Handikap / Toplam Sayı Alt-Üst.
2. ASLA Asya Handikap, çeyrek handikap (-0.25, -0.75) veya tam iadeli (-1.0) yabancı büro terimleri kullanma.
3. Her masa kendi uzmanlık alanına göre bağımsız karar verir. Girilen İddaa oranında gerçek bir pozitif beklenen değer (+EV / Edge >= %3) YOKSA, masa kesinlikle "PAS" geçmelidir.
4. Güven puanı 1 ile 20 arasındadır (1-11: PAS, 12-14: Düşük Değer, 15-17: Güçlü Değer, 18-20: Maksimum Konviksiyon). PAS kararlarında güven puanı en fazla 10 olmalıdır.
5. Yanıtı SADECE aşağıdaki geçerli JSON şemasında döndür, başına veya sonuna açıklama yazma:

{{
  "tahmini_ev_gol": 1.45,
  "tahmini_dep_gol": 1.15,
  "masalar": [
    {{
      "masa_id": "poisson_xg",
      "masa_ad": "Poisson & xG Dağılım Masası",
      "secim": "PAS veya net İddaa seçimi (Örn: MS 1 / 2.5 Üst / KG Var / H1)",
      "market": "Maç Sonucu / Alt-Üst / Handikap / KG / PAS",
      "iddaa_oran": 1.85,
      "gercek_olasilik": 58.5,
      "edge_yuzde": 4.4,
      "guven_puani": 15,
      "gerekce": "Veriye ve güncel kadro/istatistik bulgusuna dayalı net, kısa teknik gerekçe."
    }}
  ],
  "komite_ozeti": {{
    "nihai_karar": "Komite ortak önerisi veya PAS",
    "ortalama_guven": 14.2,
    "en_yuksek_edge_market": "Örn: 2.5 Üst (+%5.1 EV)",
    "risk_notu": "CRO masasının temel varyans, sakatlık ve piyasa marjı uyarısı."
  }}
}}
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[{"google_search": {}}],
            temperature=0.15
        )
    )
    
    ham = response.text.strip()
    if ham.startswith("```json"):
        ham = ham[7:]
    if ham.startswith("```"):
        ham = ham[3:]
    if ham.endswith("```"):
        ham = ham[:-3]
    return json.loads(ham.strip())

# ==============================================================================
# 6. ÜST TERMİNAL BAŞLIĞI & KASA DURUMU
# ==============================================================================
df_gecmis = pd.read_sql_query("SELECT * FROM islemler ORDER BY id DESC", conn)
aktif_islemler = df_gecmis[~df_gecmis["secim"].str.upper().str.contains("PAS")] if not df_gecmis.empty else pd.DataFrame()

toplam_kar_birim = 0.0
roi_genel = 0.0
if not aktif_islemler.empty:
    kazananlar = aktif_islemler[aktif_islemler["durum"] == "Kazandı"]
    kaybedenler = aktif_islemler[aktif_islemler["durum"] == "Kaybetti"]
    toplam_basilan = aktif_islemler[aktif_islemler["durum"].isin(["Kazandı", "Kaybetti"])]["kelly_birim"].sum()
    net_getiri = sum(kazananlar["kelly_birim"] * (kazananlar["iddaa_oran"] - 1.0)) - kaybedenler["kelly_birim"].sum()
    toplam_kar_birim = round(net_getiri, 2)
    roi_genel = round((net_getiri / toplam_basilan * 100.0), 1) if toplam_basilan > 0 else 0.0

st.markdown(f"""
<div class="terminal-header">
    <div>
        <div class="terminal-title">⚡ ALPHADESK QUANT TERMINAL <span style="font-size:0.85rem; color:#2979FF;">v4.0 PRO</span></div>
        <div class="terminal-subtitle">MULTI-DESK PROBABILITY ENGINE • NO-VIG PRICING • FRACTIONAL KELLY SIZING • TR İDDAA CALIBRATED</div>
    </div>
    <div style="text-align:right;">
        <span class="status-badge">● ENGINE ONLINE | NET: {toplam_kar_birim:+.2f}U | ROI: {roi_genel:+.1f}%</span>
    </div>
</div>
""", unsafe_allow_html=True)

# ==============================================================================
# 7. ANA NAVİGASYON SEKMELERİ
# ==============================================================================
tab_bulten, tab_terminal, tab_poisson, tab_portfoy, tab_manuel = st.tabs([
    "🌐 Küresel Piyasa & Bülten",
    "🧠 7 Masa Kantitatif Terminal",
    "📐 Poisson & Skor Simülatörü",
    "📊 Performans & Kasa Eğrisi",
    "✍️ Özel İddaa Maç Girişi"
])

# ------------------------------------------------------------------------------
# TAB 1: KÜRESEL PİYASA & BÜLTEN
# ------------------------------------------------------------------------------
with tab_bulten:
    if not ODDS_API_KEY:
        st.error("ODDS_API_KEY yapılandırılmamış. Streamlit Secrets bölümünü kontrol edin.")
    else:
        sporlar, hata = getir_aktif_sporlar(ODDS_API_KEY)
        if hata:
            st.error(hata)
        elif sporlar:
            spor_map = {f"[{s['group']}] {s['title']}": s["key"] for s in sporlar if s.get("active")}
            c_sel1, c_sel2 = st.columns([1, 1.4])
            with c_sel1:
                secili_spor_etiket = st.selectbox("1. Branş / Lig Seçimi", list(spor_map.keys()))
            secili_spor_key = spor_map[secili_spor_etiket]
            
            maclar, mac_hata = getir_mac_oranlari(ODDS_API_KEY, secili_spor_key)
            if mac_hata:
                st.error(mac_hata)
            elif not maclar:
                st.info("Bu ligde şu an açık küresel piyasa oranı bulunmuyor.")
            else:
                mac_listesi = {}
                for m in maclar:
                    ev = m["home_team"]
                    dep = m["away_team"]
                    saat = m["commence_time"][:16].replace("T", " ")
                    etiket = f"{ev} vs {dep}  |  {saat} UTC"
                    
                    # Çoklu bürodan en iyi / ortalama oranları topla
                    h2h_tum, totals_tum, spreads_tum = {}, {}, {}
                    buro_sayisi = len(m.get("bookmakers", []))
                    for bm in m.get("bookmakers", []):
                        for mkt in bm.get("markets", []):
                            if mkt["key"] == "h2h":
                                for o in mkt["outcomes"]:
                                    h2h_tum.setdefault(o["name"], []).append(o["price"])
                            elif mkt["key"] == "totals":
                                for o in mkt["outcomes"]:
                                    k_adi = f"{o['name']} {o.get('point', '')}"
                                    totals_tum.setdefault(k_adi, []).append(o["price"])
                            elif mkt["key"] == "spreads":
                                for o in mkt["outcomes"]:
                                    k_adi = f"{o['name']} ({o.get('point', '')})"
                                    spreads_tum.setdefault(k_adi, []).append(o["price"])
                    
                    h2h_ort = {k: round(sum(v)/len(v), 2) for k, v in h2h_tum.items()}
                    totals_ort = {k: round(sum(v)/len(v), 2) for k, v in list(totals_tum.items())[:4]}
                    spreads_ort = {k: round(sum(v)/len(v), 2) for k, v in list(spreads_tum.items())[:4]}
                    
                    fair_h2h, marj_h2h = hesapla_no_vig(h2h_ort)
                    mac_listesi[etiket] = {
                        "mac_adi": f"{ev} vs {dep}",
                        "spor": secili_spor_etiket,
                        "buro_sayisi": buro_sayisi,
                        "h2h": h2h_ort,
                        "fair_h2h": fair_h2h,
                        "marj": marj_h2h,
                        "totals": totals_ort,
                        "spreads": spreads_ort
                    }
                
                with c_sel2:
                    secili_mac_etiket = st.selectbox(f"2. Karşılaşma Seçimi ({len(maclar)} Aktif Maç)", list(mac_listesi.keys()))
                
                veri = mac_listesi[secili_mac_etiket]
                st.session_state["aktif_mac"] = veri
                
                # KPI Şeridi
                k1, k2, k3, k4 = st.columns(4)
                with k1:
                    st.markdown(f"""<div class="kpi-card"><div class="kpi-label">KÜRESEL BÜRO DERİNLİĞİ</div><div class="kpi-value">{veri['buro_sayisi']} Büro</div><div class="kpi-sub">Piyasa Konsensüs Ortalaması</div></div>""", unsafe_allow_html=True)
                with k2:
                    st.markdown(f"""<div class="kpi-card"><div class="kpi-label">PİYASA MARJI (VIG)</div><div class="kpi-value">%{veri['marj']}</div><div class="kpi-sub">İddaa Ort. Marjı: ~%12-16</div></div>""", unsafe_allow_html=True)
                with k3:
                    fair_str = " | ".join([f"{k[:10]}: %{v}" for k, v in veri["fair_h2h"].items()]) if veri["fair_h2h"] else "-"
                    st.markdown(f"""<div class="kpi-card"><div class="kpi-label">MARJSIZ GERÇEK OLASILIK</div><div class="kpi-value" style="font-size:0.95rem;">{fair_str}</div><div class="kpi-sub">No-Vig Fair Probability</div></div>""", unsafe_allow_html=True)
                with k4:
                    st.markdown(f"""<div class="kpi-card"><div class="kpi-label">TERMİNAL DURUMU</div><div class="kpi-value" style="color:#00E676;">HAZIR</div><div class="kpi-sub">Analiz Sekmesine Geçin →</div></div>""", unsafe_allow_html=True)

                # Oran Tabloları ve Görsel Olasılık Grafiği
                col_tbl, col_chart = st.columns([1.2, 1])
                with col_tbl:
                    st.markdown("##### 📋 Küresel Konsensüs Oranları & Adil Değer (Fair Odds)")
                    satirlar = []
                    for secenek, ort_oran in veri["h2h"].items():
                        gercek_p = veri["fair_h2h"].get(secenek, 0)
                        adil_oran = round(100.0 / gercek_p, 2) if gercek_p > 0 else 0
                        satirlar.append({
                            "Market": "Maç Sonucu",
                            "Seçenek": secenek,
                            "Küresel Ort. Oran": ort_oran,
                            "Marjsız Olasılık (%)": f"%{gercek_p}",
                            "Min. +EV İddaa Oranı": adil_oran
                        })
                    for secenek, ort_oran in veri["totals"].items():
                        satirlar.append({
                            "Market": "Alt / Üst",
                            "Seçenek": secenek,
                            "Küresel Ort. Oran": ort_oran,
                            "Marjsız Olasılık (%)": "-",
                            "Min. +EV İddaa Oranı": round(ort_oran * 1.03, 2)
                        })
                    st.dataframe(pd.DataFrame(satirlar), use_container_width=True, hide_index=True)
                
                with col_chart:
                    if veri["fair_h2h"]:
                        fig_prob = go.Figure(go.Bar(
                            x=list(veri["fair_h2h"].values()),
                            y=list(veri["fair_h2h"].keys()),
                            orientation='h',
                            marker_color=['#2979FF', '#8B949E', '#00E676'][:len(veri["fair_h2h"])],
                            text=[f"%{v}" for v in veri["fair_h2h"].values()],
                            textposition='auto'
                        ))
                        fig_prob.update_layout(
                            title="Marjsız Gerçek Olasılık Dağılımı (%)",
                            paper_bgcolor="#11161F",
                            plot_bgcolor="#11161F",
                            font=dict(color="#F0F6FC", size=12),
                            height=260,
                            margin=dict(l=10, r=10, t=40, b=10),
                            xaxis=dict(range=[0, 100], showgrid=True, gridcolor="#212936")
                        )
                        st.plotly_chart(fig_prob, use_container_width=True)

# ------------------------------------------------------------------------------
# TAB 2: 7 MASA KANTİTATİF TERMİNAL
# ------------------------------------------------------------------------------
with tab_terminal:
    aktif_mac = st.session_state.get("aktif_mac")
    if not aktif_mac:
        st.warning("Önce 'Küresel Piyasa & Bülten' sekmesinden bir maç seçin veya 'Özel İddaa Maç Girişi' sekmesini kullanın.")
    else:
        st.markdown(f"#### 🎯 Aktif Karşılaşma: **{aktif_mac['mac_adi']}** `{aktif_mac['spor']}`")
        
        c_in1, c_in2 = st.columns([2.2, 1])
        with c_in1:
            iddaa_oran_girdisi = st.text_input(
                "TR İddaa Bülten Oranlarını Girin (Adil değer ve Kelly birim hesabı için)",
                placeholder="Örn: MS1: 1.82, MS0: 3.35, MS2: 3.70, 2.5 Üst: 1.72, KG Var: 1.64, H1: 3.10"
            )
        with c_in2:
            kasa_bakiye = st.number_input("Toplam Kasa (TL veya Birim)", min_value=100.0, value=10000.0, step=500.0)

        if st.button("⚡ 7 Kantitatif Masayı Çalıştır & Kelly Pozisyonu Hesapla", type="primary", use_container_width=True):
            if not GEMINI_API_KEY:
                st.error("GEMINI_API_KEY eksik!")
            else:
                with st.spinner("Canlı istatistikler taranıyor, marjsız oranlar kıyaslanıyor ve 7 masa bağımsız karar üretiyor..."):
                    try:
                        ozet = (
                            f"Taraf Ort. Oranlar: {aktif_mac['h2h']} | Marjsız Olasılıklar: {aktif_mac['fair_h2h']} | "
                            f"Alt/Üst: {aktif_mac['totals']} | Handikap: {aktif_mac['spreads']}"
                        )
                        sonuc = calistir_kantitatif_motor(
                            aktif_mac["mac_adi"],
                            aktif_mac["spor"],
                            ozet,
                            iddaa_oran_girdisi
                        )
                        
                        # Tahmini gol beklentilerini Poisson sekmesine aktar
                        st.session_state["son_xg"] = (
                            float(sonuc.get("tahmini_ev_gol", 1.35)),
                            float(sonuc.get("tahmini_dep_gol", 1.15)),
                            aktif_mac["mac_adi"]
                        )
                        
                        komite = sonuc.get("komite_ozeti", {})
                        
                        # Komite Konsensüs Özeti
                        st.markdown(f"""
                        <div class="kpi-card" style="border-left: 4px solid #00E676; background: #131B26;">
                            <div class="kpi-label">RİSK KOMİTESİ & KONSENSÜS KARARI</div>
                            <div class="kpi-value" style="color:#00E676;">{komite.get('nihai_karar', 'PAS')} &nbsp;|&nbsp; Ort. Güven: {komite.get('ortalama_guven', 0)}/20 &nbsp;|&nbsp; En İyi Değer: {komite.get('en_yuksek_edge_market', '-')}</div>
                            <div class="kpi-sub" style="color:#D1D5DB; font-family:'Inter',sans-serif; font-size:0.86rem; margin-top:6px;">{komite.get('risk_notu', '')}</div>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        c_db = conn.cursor()
                        zaman = datetime.now().strftime("%Y-%m-%d %H:%M")
                        
                        # 7 Masayı 2 Sütunlu Grid Halinde Göster
                        masalar_sonuc = sonuc.get("masalar", [])
                        cols = st.columns(2)
                        
                        for idx, m_item in enumerate(masalar_sonuc):
                            secim = m_item.get("secim", "PAS")
                            puan = int(m_item.get("guven_puani", 10))
                            oran = float(m_item.get("iddaa_oran") or 1.0)
                            gercek_p = float(m_item.get("gercek_olasilik") or 0.0)
                            edge = float(m_item.get("edge_yuzde") or 0.0)
                            
                            pas_mi = ("PAS" in secim.upper()) or (puan <= 11)
                            kelly_u = 0.0 if pas_mi else hesapla_kelly_birim(gercek_p, oran)
                            tutar_tl = round(kasa_bakiye * (kelly_u / 100.0), 2)
                            
                            if pas_mi:
                                card_cls, pill_cls, durum_etiket = "desk-card-pass", "pill-pass", "PAS (İŞLEM YOK)"
                            elif puan >= 15:
                                card_cls, pill_cls, durum_etiket = "desk-card-strong", "pill-strong", f"{secim} @ {oran}"
                            else:
                                card_cls, pill_cls, durum_etiket = "desk-card-mod", "pill-mod", f"{secim} @ {oran}"
                            
                            kelly_metin = "Pozisyon: 0.00U (0 TL)" if pas_mi else f"Kelly: {kelly_u:.2f}U ({tutar_tl:,.0f} TL)"
                            
                            with cols[idx % 2]:
                                st.markdown(f"""
                                <div class="desk-card {card_cls}">
                                    <div class="desk-header">
                                        <div>
                                            <div class="desk-name">{m_item.get('masa_ad')}</div>
                                            <div class="desk-role">Market: {m_item.get('market')} • Model Olasılık: %{gercek_p} • Edge: {edge:+.1f}%</div>
                                        </div>
                                        <span class="mono-pill {pill_cls}">{durum_etiket}</span>
                                    </div>
                                    <div style="font-size:0.85rem; color:#D1D5DB; margin-bottom:10px; line-height:1.45;">
                                        {m_item.get('gerekce')}
                                    </div>
                                    <div style="display:flex; justify-content:space-between; font-family:'JetBrains Mono',monospace; font-size:0.76rem; color:#8B949E; border-top:1px solid #212936; padding-top:8px;">
                                        <span>Güven Skoru: <strong style="color:#FFF;">{puan}/20</strong></span>
                                        <span style="color:{'#00E676' if kelly_u > 0 else '#8B949E'};"><strong>{kelly_metin}</strong></span>
                                    </div>
                                </div>
                                """, unsafe_allow_html=True)
                            
                            # Veritabanına Kaydet
                            c_db.execute('''
                                INSERT INTO islemler (tarih, spor, mac, masa_id, masa_ad, secim, market, iddaa_oran, gercek_olasilik, edge_yuzde, guven_puani, kelly_birim, gerekce)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                zaman, aktif_mac["spor"], aktif_mac["mac_adi"],
                                m_item.get("masa_id"), m_item.get("masa_ad"), secim,
                                m_item.get("market"), oran, gercek_p, edge, puan, kelly_u, m_item.get("gerekce")
                            ))
                        conn.commit()
                    except Exception as e:
                        st.error(f"Kantitatif motor hatası: {e}")

# ------------------------------------------------------------------------------
# TAB 3: POISSON & SKOR OLASILIK SİMÜLATÖRÜ
# ------------------------------------------------------------------------------
with tab_poisson:
    st.subheader("📐 Bivariate Poisson Gol & İddaa Market Olasılık Simülatörü")
    st.caption("Takımların beklenen gol (xG) değerlerini girerek gerçek skor dağılımını ve İddaa marketlerinin adil oranlarını hesaplayın.")
    
    varsayilan_ev, varsayilan_dep, son_mac_adi = st.session_state.get("son_xg", (1.55, 1.15, "Örnek Karşılaşma"))
    
    cp1, cp2, cp3 = st.columns([1, 1, 1.5])
    with cp1:
        ev_xg = st.number_input("Ev Sahibi Gol Beklentisi (xG)", min_value=0.2, max_value=5.0, value=varsayilan_ev, step=0.05)
    with cp2:
        dep_xg = st.number_input("Deplasman Gol Beklentisi (xG)", min_value=0.2, max_value=5.0, value=varsayilan_dep, step=0.05)
    
    matris, ozet_olasilik = uret_poisson_matrisi(ev_xg, dep_xg)
    
    col_heatmap, col_fair = st.columns([1.3, 1])
    with col_heatmap:
        fig_hm = px.imshow(
            np.round(matris * 100, 1),
            labels=dict(x="Deplasman Gol", y="Ev Sahibi Gol", color="Olasılık (%)"),
            x=["0", "1", "2", "3", "4", "5"],
            y=["0", "1", "2", "3", "4", "5"],
            text_auto=True,
            color_continuous_scale="Blues"
        )
        fig_hm.update_layout(
            title=f"Kesin Skor Olasılık Matrisi (%) — {son_mac_adi}",
            paper_bgcolor="#11161F",
            plot_bgcolor="#11161F",
            font=dict(color="#F0F6FC"),
            height=380
        )
        st.plotly_chart(fig_hm, use_container_width=True)
        
    with col_fair:
        st.markdown("##### 🎯 Model Adil Olasılıkları & Min. +EV İddaa Oranları")
        fair_rows = []
        for mkt_adi, yuzde in ozet_olasilik.items():
            min_oran = round(100.0 / yuzde, 2) if yuzde > 0 else 0
            fair_rows.append({
                "İddaa Marketi": mkt_adi,
                "Model Olasılık (%)": f"%{yuzde}",
                "Adil Oran (0% Marj)": min_oran,
                "Değer Eşiği (+%4 EV)": round(min_oran * 1.04, 2)
            })
        st.dataframe(pd.DataFrame(fair_rows), use_container_width=True, hide_index=True)

# ------------------------------------------------------------------------------
# TAB 4: PERFORMANS & KASA BÜYÜME EĞRİSİ (EQUITY CURVE)
# ------------------------------------------------------------------------------
with tab_portfoy:
    st.subheader("📊 Kurumsal Performans Analitiği & Masa Karneleri")
    df_all = pd.read_sql_query("SELECT * FROM islemler ORDER BY id ASC", conn)
    
    if df_all.empty:
        st.info("Henüz kayıtlı işlem bulunmuyor. Terminalden analiz çalıştırdığınızda tüm veriler buraya işlenir.")
    else:
        bahisler = df_all[~df_all["secim"].str.upper().str.contains("PAS")].copy()
        sonuclanan = bahisler[bahisler["durum"].isin(["Kazandı", "Kaybetti"])].copy()
        
        if not sonuclanan.empty:
            sonuclanan["net_birim"] = np.where(
                sonuclanan["durum"] == "Kazandı",
                sonuclanan["kelly_birim"] * (sonuclanan["iddaa_oran"] - 1.0),
                -sonuclanan["kelly_birim"]
            )
            sonuclanan["kumulatif_kasa"] = sonuclanan["net_birim"].cumsum()
            
            fig_eq = go.Figure()
            fig_eq.add_trace(go.Scatter(
                x=list(range(1, len(sonuclanan) + 1)),
                y=sonuclanan["kumulatif_kasa"],
                mode='lines+markers',
                line=dict(color='#00E676', width=3),
                fill='tozeroy',
                fillcolor='rgba(0, 230, 118, 0.1)',
                name='Kümülatif Net Birim'
            ))
            fig_eq.update_layout(
                title="Kümülatif Kasa Büyüme Eğrisi (Net Birim / Equity Curve)",
                xaxis_title="Sonuçlanan İşlem Sayısı",
                yaxis_title="Net Kâr / Zarar (Birim)",
                paper_bgcolor="#11161F",
                plot_bgcolor="#11161F",
                font=dict(color="#F0F6FC"),
                height=300
            )
            st.plotly_chart(fig_eq, use_container_width=True)
        
        st.markdown("##### 🏆 7 Kantitatif Masanın Bireysel Performans Karnesi")
        karne = []
        for m in ANALIST_MASALARI:
            sub = bahisler[bahisler["masa_id"] == m["id"]]
            kaz = sub[sub["durum"] == "Kazandı"]
            kay = sub[sub["durum"] == "Kaybetti"]
            top_sonuc = len(kaz) + len(kay)
            basari = round(len(kaz) / top_sonuc * 100, 1) if top_sonuc > 0 else 0.0
            net_u = round(sum(kaz["kelly_birim"] * (kaz["iddaa_oran"] - 1.0)) - kay["kelly_birim"].sum(), 2)
            basilan_u = sub[sub["durum"].isin(["Kazandı", "Kaybetti"])]["kelly_birim"].sum()
            yield_pct = round(net_u / basilan_u * 100, 1) if basilan_u > 0 else 0.0
            
            karne.append({
                "Kod": m["kod"],
                "Analist Masası": m["ad"],
                "Aktif Öneri": len(sub),
                "Kazanan": len(kaz),
                "Kaybeden": len(kay),
                "İsabet (%)": f"%{basari}",
                "Net Birim": f"{net_u:+.2f}U",
                "Yield / ROI": f"{yield_pct:+.1f}%"
            })
        st.dataframe(pd.DataFrame(karne), use_container_width=True, hide_index=True)
        
        st.markdown("##### 📝 Açık İşlemleri Sonuçlandır")
        bekleyen = bahisler[bahisler["durum"] == "Beklemede"]
        if not bekleyen.empty:
            c_s1, c_s2, c_s3 = st.columns([2.5, 1.2, 1])
            with c_s1:
                sec_id = st.selectbox(
                    "İşlem Seçin",
                    bekleyen["id"].tolist(),
                    format_func=lambda x: f"#{x} | {bekleyen[bekleyen['id']==x]['mac'].values[0]} — {bekleyen[bekleyen['id']==x]['masa_ad'].values[0]} ({bekleyen[bekleyen['id']==x]['secim'].values[0]} @ {bekleyen[bekleyen['id']==x]['iddaa_oran'].values[0]})"
                )
            with c_s2:
                durum_sec = st.selectbox("Sonuç", ["Kazandı", "Kaybetti", "İade"])
            with c_s3:
                st.write("")
                st.write("")
                if st.button("Kaydet & Güncelle", use_container_width=True):
                    c_u = conn.cursor()
                    c_u.execute("UPDATE islemler SET durum = ? WHERE id = ?", (durum_sec, sec_id))
                    conn.commit()
                    st.rerun()

# ------------------------------------------------------------------------------
# TAB 5: ÖZEL İDDAA MAÇ GİRİŞİ
# ------------------------------------------------------------------------------
with tab_manuel:
    st.subheader("✍️ Bültende Olmayan Maç veya Özel İddaa Bülteni Girişi")
    cm1, cm2 = st.columns(2)
    with cm1:
        m_spor = st.text_input("Branş / Lig", value="Futbol - Trendyol Süper Lig")
        m_mac = st.text_input("Karşılaşma", placeholder="Örn: Galatasaray vs Fenerbahçe")
    with cm2:
        m_oranlar = st.text_area(
            "TR İddaa Market Oranları",
            placeholder="Örn: MS1: 2.05, MS0: 3.30, MS2: 3.15 | H1: 3.60 | 2.5 Üst: 1.65, 2.5 Alt: 2.05 | KG Var: 1.58"
        )
    if st.button("Maçı Kantitatif Terminale Yükle", type="primary"):
        if m_mac and m_oranlar:
            st.session_state["aktif_mac"] = {
                "mac_adi": m_mac,
                "spor": m_spor,
                "buro_sayisi": 1,
                "h2h": {"Manuel İddaa Girişi": m_oranlar},
                "fair_h2h": {},
                "marj": 0.0,
                "totals": {"Manuel": m_oranlar},
                "spreads": {"Manuel": m_oranlar}
            }
            st.success(f"'{m_mac}' yüklendi. Şimdi '7 Masa Kantitatif Terminal' sekmesine geçip analizi başlatabilirsiniz.")
