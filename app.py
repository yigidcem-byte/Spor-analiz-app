import streamlit as st
import requests
import sqlite3
import json
from datetime import datetime
from google import genai
from google.genai import types

# ==============================================================================
# 1. MOBİL / IPAD UYGULAMA GÖRÜNÜMÜ
# ==============================================================================
st.set_page_config(
    page_title="BetQuant AI • 7 Analist",
    page_icon="🎯",
    layout="centered",
    initial_sidebar_state="collapsed"
)

CSS_STIL = (
    "<style>"
    "@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@600;700&display=swap');"
    "#MainMenu, footer, header {visibility: hidden;}"
    ".block-container {max-width: 540px !important; padding: 1.2rem 1rem 3rem 1rem !important;}"
    ".stApp {background-color: #090B10; color: #F3F4F6; font-family: 'Plus Jakarta Sans', sans-serif;}"
    ".app-topbar {display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; background: #121620; border: 1px solid #1F2633; border-radius: 16px; margin-bottom: 16px;}"
    ".app-logo {font-weight: 800; font-size: 1.1rem; letter-spacing: -0.02em; color: #FFFFFF;}"
    ".app-badge {font-family: 'JetBrains Mono', monospace; font-size: 0.72rem; background: rgba(16, 185, 129, 0.14); color: #34D399; padding: 4px 10px; border-radius: 99px; border: 1px solid rgba(16, 185, 129, 0.3);}"
    ".consensus-box {background: linear-gradient(145deg, #131926 0%, #0E131D 100%); border: 1px solid #263147; border-radius: 18px; padding: 18px; margin: 14px 0 18px 0; box-shadow: 0 8px 24px rgba(0,0,0,0.35);}"
    ".consensus-tag {font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: #60A5FA; margin-bottom: 6px;}"
    ".consensus-pick {font-size: 1.25rem; font-weight: 800; color: #FFFFFF; margin-bottom: 8px;}"
    ".consensus-meta {display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px;}"
    ".meta-chip {font-family: 'JetBrains Mono', monospace; font-size: 0.78rem; padding: 4px 10px; border-radius: 8px; background: #1B2333; color: #E5E7EB; border: 1px solid #2D3748;}"
    ".meta-chip-green {background: rgba(16, 185, 129, 0.15); color: #34D399; border-color: rgba(16, 185, 129, 0.35);}"
    ".analyst-card {background: #121620; border: 1px solid #1E2533; border-radius: 16px; padding: 15px 16px; margin-bottom: 12px;}"
    ".analyst-top {display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 10px;}"
    ".analyst-name {font-weight: 700; font-size: 0.95rem; color: #F9FAFB;}"
    ".analyst-spec {font-size: 0.74rem; color: #9CA3AF; margin-top: 2px;}"
    ".pick-row {display: flex; justify-content: space-between; align-items: center; background: #0B0E14; border: 1px solid #1C2331; border-radius: 12px; padding: 10px 12px; margin-bottom: 9px;}"
    ".pick-text {font-weight: 700; font-size: 0.92rem; color: #FFFFFF;}"
    ".pick-pass {font-weight: 700; font-size: 0.88rem; color: #F87171;}"
    ".odds-stake {font-family: 'JetBrains Mono', monospace; font-size: 0.78rem; font-weight: 700; padding: 4px 9px; border-radius: 8px; background: rgba(59, 130, 246, 0.16); color: #60A5FA; border: 1px solid rgba(59, 130, 246, 0.35);}"
    ".odds-stake-high {background: rgba(16, 185, 129, 0.16); color: #34D399; border-color: rgba(16, 185, 129, 0.35);}"
    ".odds-stake-pass {background: rgba(239, 68, 68, 0.12); color: #F87171; border-color: rgba(239, 68, 68, 0.25);}"
    ".analyst-note {font-size: 0.82rem; color: #D1D5DB; line-height: 1.45;}"
    ".stSelectbox > div > div {background-color: #121620 !important; border: 1px solid #242C3D !important; border-radius: 12px !important; color: #FFFFFF !important;}"
    ".stButton > button {border-radius: 14px !important; height: 48px !important; font-weight: 700 !important; font-size: 0.95rem !important; background: linear-gradient(90deg, #2563EB 0%, #1D4ED8 100%) !important; border: none !important; color: white !important; box-shadow: 0 4px 14px rgba(37, 99, 235, 0.35) !important;}"
    ".stTabs [data-baseweb='tab-list'] {background-color: #121620; padding: 5px; border-radius: 14px; border: 1px solid #1F2633; justify-content: space-between;}"
    ".stTabs [data-baseweb='tab'] {border-radius: 10px; font-size: 0.82rem; font-weight: 600; padding: 6px 12px; color: #9CA3AF;}"
    ".stTabs [aria-selected='true'] {background-color: #1E2638 !important; color: #FFFFFF !important;}"
    "</style>"
)
st.markdown(CSS_STIL, unsafe_allow_html=True)

# ==============================================================================
# 2. 7 UZMAN ANALİST TANIMLARI
# ==============================================================================
ANALISTLER = [
    {"id": "xg_model", "ad": "1. İstatistik & xG Modeli", "uzmanlik": "Gol/sayı beklentisi, şut kalitesi ve form analizi"},
    {"id": "odds_value", "ad": "2. Oran & Değer (Value) Analisti", "uzmanlik": "Küresel piyasa vs TR İddaa oran farkı ve marj analizi"},
    {"id": "squad_news", "ad": "3. Kadro & Taktik Analisti", "uzmanlik": "Oyun yapısı, rotasyon, diziliş ve eşleşme üstünlüğü"},
    {"id": "totals_guru", "ad": "4. Alt/Üst & KG Uzmanı", "uzmanlik": "Maç temposu, gol/sayı baremleri ve karşılıklı gol"},
    {"id": "handicap_pro", "ad": "5. Handikap & Skor Farkı Analisti", "uzmanlik": "TR İddaa H1/H0/H2 ve fark marjı beklentisi"},
    {"id": "motivation", "ad": "6. Motivasyon & İç/Dış Saha Analisti", "uzmanlik": "Fikstür yoğunluğu, hedef baskısı ve saha avantajı"},
    {"id": "risk_chief", "ad": "7. Baş Risk Denetçisi", "uzmanlik": "Sürpriz riski kontrolü ve nihai Stake onayı"}
]

# ==============================================================================
# 3. VERİTABANI VE API BAĞLANTILARI
# ==============================================================================
def init_db():
    conn = sqlite3.connect("mobile_quant_v2.db", check_same_thread=False)
    c = conn.cursor()
    c.execute(
        "CREATE TABLE IF NOT EXISTS kayitlar ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "tarih TEXT, mac TEXT, analist TEXT, tercih TEXT, "
        "iddaa_oran REAL, stake INTEGER, yorum TEXT, durum TEXT DEFAULT 'Bekliyor')"
    )
    conn.commit()
    return conn

conn = init_db()

ODDS_API_KEY = st.secrets.get("ODDS_API_KEY", "")
SPORTS_API_KEY = st.secrets.get("SPORTS_API_KEY", "")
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
    params = {"apiKey": api_key, "regions": "eu,us", "markets": "h2h,spreads,totals", "oddsFormat": "decimal"}
    r = requests.get(url, params=params, timeout=15)
    if r.status_code != 200:
        return None, f"Maç listesi alınamadı ({r.status_code})"
    return r.json(), None

@st.cache_data(ttl=1800)
def getir_takim_form_verisi(ev_takim, dep_takim, sports_key):
    if not sports_key:
        return "Ek form verisi aktif değil."
    try:
        headers = {"x-apisports-key": sports_key}
        ozetler = []
        for takim in [ev_takim, dep_takim]:
            r = requests.get(
                "https://v3.football.api-sports.io/teams",
                headers=headers,
                params={"search": takim.split()[0]},
                timeout=8
            )
            if r.status_code == 200:
                data = r.json().get("response", [])
                if data:
                    t_id = data[0]["team"]["id"]
                    t_ad = data[0]["team"]["name"]
                    f_req = requests.get(
                        "https://v3.football.api-sports.io/fixtures",
                        headers=headers,
                        params={"team": t_id, "last": 5},
                        timeout=8
                    )
                    if f_req.status_code == 200:
                        maclar = f_req.json().get("response", [])
                        skorlar = [
                            f"{m['teams']['home']['name']} {m['goals']['home']}-{m['goals']['away']} {m['teams']['away']['name']}"
                            for m in maclar if m['goals']['home'] is not None
                        ]
                        if skorlar:
                            ozetler.append(f"{t_ad} Son 5 Maç: {', '.join(skorlar)}")
        return " | ".join(ozetler) if ozetler else "Güncel piyasa oranları baz alındı."
    except Exception:
        return "Güncel piyasa oranları baz alındı."

def analiz_yap_7_analist(mac_adi, lig_adi, piyasa_verisi, form_verisi):
    client = genai.Client(api_key=GEMINI_API_KEY)
    analist_listesi_str = "\n".join([f"- {a['ad']} ({a['uzmanlik']})" for a in ANALISTLER])

    prompt = (
        f"Sen 7 bağımsız spor analistinden oluşan profesyonel bir tahmin ekibini yönetiyorsun.\n"
        f"Görevin: Seçilen maçın küresel piyasa oranlarını (marjsız gerçek olasılıkları) ve takım istatistiklerini analiz ederek "
        f"7 analistin her biri için net bir Türkiye İddaa tercihi, gerçekçi TR İddaa oranı ve 1-10 arası Stake önerisi üretmektir.\n\n"
        f"MAÇ: {mac_adi} ({lig_adi})\n"
        f"KÜRESEL BÜRO ORANLARI: {piyasa_verisi}\n"
        f"TAKIM İSTATİSTİK / SON FORM VERİSİ: {form_verisi}\n\n"
        f"7 ANALİST:\n{analist_listesi_str}\n\n"
        f"KURALLAR:\n"
        f"1. SADECE Türkiye İddaa bülteninde olan marketleri öner: MS 1, MS 0, MS 2, 1-X ÇŞ, 1-2 ÇŞ, X-2 ÇŞ, Handikaplı MS (H1/H0/H2), 1.5 Üst, 2.5 Üst, 2.5 Alt, 3.5 Üst, KG Var, KG Yok, İY 0.5 Üst veya Basketbol MS 1 / MS 2 / Handikaplı MS / Toplam Sayı Alt-Üst.\n"
        f"2. ASLA Asya Handikap veya yabancı terimler kullanma.\n"
        f"3. Küresel piyasa oranlarına TR İddaa marjını (~%10-12 düşüş) uygulayarak iddaa_oran alanına gerçekçi Türkiye İddaa oranını yaz.\n"
        f"4. stake alanı 1 ile 10 arasında tam sayıdır (Değer yoksa tercihe PAS, stake değerine 0 yaz).\n"
        f"5. Yanıtı SADECE geçerli JSON formatında döndür:\n"
        f'{{"ortak_karar": {{"ana_tercih": "KG Var", "tahmini_iddaa_orani": 1.68, "ortalama_stake": 7, "ozet": "Kısa özet"}}, '
        f'"analistler": [{{"ad": "1. İstatistik & xG Modeli", "uzmanlik": "Gol beklentisi", "tercih": "2.5 Üst", "iddaa_oran": 1.72, "stake": 7, "yorum": "Kısa gerekçe"}}]}}'
    )

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.2)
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
st.markdown(
    '<div class="app-topbar">'
    '<div class="app-logo">🎯 BetQuant <span style="color:#3B82F6;">AI</span></div>'
    '<div class="app-badge">● TR İDDAA • 7 ANALİST</div>'
    '</div>',
    unsafe_allow_html=True
)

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
                    for bm in m.get("bookmakers", [])[:3]:
                        for mkt in bm.get("markets", []):
                            if mkt["key"] == "h2h" and "MS" not in oran_ozet:
                                oran_ozet["MS"] = {o["name"]: o["price"] for o in mkt["outcomes"]}
                            elif mkt["key"] == "totals" and "Alt/Üst" not in oran_ozet:
                                oran_ozet["Alt/Üst"] = {f"{o['name']} {o.get('point','')}": o["price"] for o in mkt["outcomes"]}
                            elif mkt["key"] == "spreads" and "Handikap" not in oran_ozet:
                                oran_ozet["Handikap"] = {f"{o['name']} ({o.get('point','')})": o["price"] for o in mkt["outcomes"]}
                    mac_map[etiket] = {"ev": ev, "dep": dep, "mac": f"{ev} vs {dep}", "oranlar": oran_ozet}
                
                secili_mac_etiket = st.selectbox("Karşılaşma Seç", list(mac_map.keys()), label_visibility="collapsed")
                secili_veri = mac_map[secili_mac_etiket]
                
                if st.button("🚀 7 Analist ile Maçı Çözümle", use_container_width=True):
                    with st.spinner("7 analist piyasa oranlarını ve istatistikleri çözümlüyor..."):
                        try:
                            form_bilgisi = ""
                            if "Soccer" in secili_lig:
                                form_bilgisi = getir_takim_form_verisi(secili_veri["ev"], secili_veri["dep"], SPORTS_API_KEY)
                            
                            sonuc = analiz_yap_7_analist(
                                secili_veri["mac"],
                                secili_lig,
                                json.dumps(secili_veri["oranlar"], ensure_ascii=False),
                                form_bilgisi
                            )
                            st.session_state["son_analiz"] = {
                                "mac": secili_veri["mac"],
                                "data": sonuc
                            }
                            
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

                if "son_analiz" in st.session_state:
                    aktif = st.session_state["son_analiz"]
                    data = aktif["data"]
                    ortak = data.get("ortak_karar", {})
                    
                    st.markdown(
                        f'<div class="consensus-box">'
                        f'<div class="consensus-tag">🏆 7 ANALİST ORTAK KARARI • {aktif["mac"]}</div>'
                        f'<div class="consensus-pick">{ortak.get("ana_tercih", "PAS")}</div>'
                        f'<div class="consensus-meta">'
                        f'<span class="meta-chip meta-chip-green">İddaa Oran: {ortak.get("tahmini_iddaa_orani", "-")}</span>'
                        f'<span class="meta-chip">Ortalama Stake: {ortak.get("ortalama_stake", 0)}/10</span>'
                        f'</div>'
                        f'<div class="analyst-note">{ortak.get("ozet", "")}</div>'
                        f'</div>',
                        unsafe_allow_html=True
                    )
                    
                    for a in data.get("analistler", []):
                        tercih = a.get("tercih", "PAS")
                        oran = a.get("iddaa_oran", 1.0)
                        stake = int(a.get("stake", 0))
                        pas_mi = ("PAS" in tercih.upper()) or (stake == 0)
                        
                        if pas_mi:
                            pill_cls = "odds-stake odds-stake-pass"
                            sag_rozet = "PAS • 0/10"
                            tercih_html = '<span class="pick-pass">İşlem Yok (PAS)</span>'
                        else:
                            pill_cls = "odds-stake odds-stake-high" if stake >= 7 else "odds-stake"
                            sag_rozet = f"Oran: {oran} • Stake: {stake}/10"
                            tercih_html = f'<span class="pick-text">🎯 {tercih}</span>'
                        
                        st.markdown(
                            f'<div class="analyst-card">'
                            f'<div class="analyst-top"><div>'
                            f'<div class="analyst-name">{a.get("ad")}</div>'
                            f'<div class="analyst-spec">{a.get("uzmanlik")}</div>'
                            f'</div></div>'
                            f'<div class="pick-row">{tercih_html}<span class="{pill_cls}">{sag_rozet}</span></div>'
                            f'<div class="analyst-note">{a.get("yorum")}</div>'
                            f'</div>',
                            unsafe_allow_html=True
                        )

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
        
        st.markdown(
            f'<div class="consensus-box" style="margin-top:0;">'
            f'<div class="consensus-tag">📊 PERFORMANS ÖZETİ</div>'
            f'<div class="consensus-meta" style="margin-top:8px; margin-bottom:0;">'
            f'<span class="meta-chip meta-chip-green">Kazanan: {kazanan}</span>'
            f'<span class="meta-chip">Kaybeden: {kaybeden}</span>'
            f'<span class="meta-chip">Başarı: %{yuzde}</span>'
            f'</div></div>',
            unsafe_allow_html=True
        )
        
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
            analist_kisa = r[3].split(".")[1].strip() if "." in r[3] else r[3]
            st.markdown(
                f'<div class="analyst-card" style="padding:12px 14px;">'
                f'<div style="display:flex; justify-content:space-between; font-size:0.75rem; color:#9CA3AF; margin-bottom:4px;">'
                f'<span>{r[2]}</span><span style="color:{durum_renk}; font-weight:700;">{r[7]}</span></div>'
                f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                f'<span style="font-weight:700; font-size:0.88rem; color:#FFF;">{r[4]} <span style="color:#60A5FA;">@{r[5]}</span></span>'
                f'<span style="font-family:\'JetBrains Mono\',monospace; font-size:0.75rem; color:#D1D5DB;">Stake {r[6]}/10 • {analist_kisa}</span>'
                f'</div></div>',
                unsafe_allow_html=True
            )
