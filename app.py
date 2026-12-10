import importlib.util, os, sys
_d = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("analysts", os.path.join(_d, "__init__.py"), submodule_search_locations=[_d])
_m = importlib.util.module_from_spec(_s)
sys.modules["analysts"] = _m
_s.loader.exec_module(_m)
import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import datetime
from cekirdek.ayarlar_ve_sabitler import TR_SAAT_DILIMI, ZamanVeLigYoneticisi
from veri_toplayici.odds_api_istemci import KureselVeriToplayici
from kasa_yonetimi.kelly_ve_stake20 import KasaVeRiskYoneticisi
from rapor_sentezleyici.derin_analiz_yazari import DerinAnalizSentezleyici
from veritabani_katmani.portfoy_ve_karne import PortfoyVeKarneVeritabani
from analist_cekirdek.karakter_tanimlari import ANALIST_KADROSU
from arayuz_terminal.mobil_kart_ui import MobilTerminalArayuzu


st.set_page_config(
    page_title="BetQuant AI • 7 Analist Terminali",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed"
)

MobilTerminalArayuzu.sayfa_stili_yukle()
db = PortfoyVeKarneVeritabani()


def gizli_anahtar_al(anahtar_adi: str) -> str:
    try:
        return str(st.secrets.get(anahtar_adi, ""))
    except Exception:
        return ""


with st.sidebar:
    st.markdown("### Terminal & API Bağlantıları")
    odds_api_key = st.text_input(
        "The Odds API Key",
        value=gizli_anahtar_al("ODDS_API_KEY"),
        type="password"
    )
    sports_api_key = st.text_input(
        "API-Sports Key (Opsiyonel)",
        value=gizli_anahtar_al("SPORTS_API_KEY"),
        type="password"
    )
    gemini_api_key = st.text_input(
        "Gemini API Key (Opsiyonel)",
        value=gizli_anahtar_al("GEMINI_API_KEY"),
        type="password"
    )
    maks_lig = st.slider(
        "Taranacak Öncelikli Lig Sayısı",
        min_value=6,
        max_value=22,
        value=12
    )
    st.markdown("---")
    st.caption("Gündüz Kuşağı: 09:00 – 23:00 TSİ")
    st.caption("Gece Kuşağı: 23:45 – 08:45 TSİ")
    st.caption("Mimari: 15 Modüllü Kantitatif Motor")


if "havuz" not in st.session_state:
    st.session_state["havuz"] = {
        "gunduz": [],
        "gece": [],
        "taranan_lig_sayisi": 0,
        "hata": ""
    }
if "analist_raporlari" not in st.session_state:
    st.session_state["analist_raporlari"] = []
if "son_tarama" not in st.session_state:
    st.session_state["son_tarama"] = "Henüz tarama yapılmadı"


ozet_metrikler = KureselVeriToplayici.bulten_ozet_istatistikleri(st.session_state["havuz"])
aktif_kusak_bilgi = ZamanVeLigYoneticisi.aktif_kusak_bilgisi_ver()

MobilTerminalArayuzu.ust_kontrol_paneli_ciz(
    ozet=ozet_metrikler,
    aktif_kusak_metni=aktif_kusak_bilgi,
    son_tarama=st.session_state["son_tarama"]
)

col_aksiyon1, col_aksiyon2 = st.columns([2, 1])
with col_aksiyon1:
    tarama_tetikle = st.button(
        "Küresel Piyasayı Tara & 7 Analisti Çalıştır",
        type="primary",
        use_container_width=True
    )
with col_aksiyon2:
    secili_kusak = st.selectbox(
        "Zaman Kuşağı Filtresi",
        ["Tümü", "Gündüz (09:00–23:00)", "Gece (23:45–08:45)"],
        label_visibility="collapsed"
    )

if tarama_tetikle:
    if not odds_api_key:
        st.error("The Odds API anahtarı bulunamadı. Streamlit Secrets veya sol menüden anahtarı girin.")
    else:
        with st.spinner(
            "Sharp emir defterleri, Power/Shin Devig, Dixon-Coles xG, Gaussian tempo ve "
            "25.000 Monte Carlo simülasyonu çalıştırılıyor..."
        ):
            havuz = KureselVeriToplayici.bulteni_tara_ve_dagit(
                odds_api_key=odds_api_key,
                sports_api_key=sports_api_key,
                maks_lig_sayisi=maks_lig
            )

            if havuz.get("hata"):
                st.error(havuz["hata"])
            else:
                ham_kuponlar = KasaVeRiskYoneticisi.tum_analist_kuponlarini_hesapla(havuz)
                zengin_raporlar = DerinAnalizSentezleyici.raporlari_zenginlestir(
                    ham_raporlar=ham_kuponlar,
                    gemini_api_key=gemini_api_key
                )
                simdi_tr = datetime.now(TR_SAAT_DILIMI)
                st.session_state["havuz"] = havuz
                st.session_state["analist_raporlari"] = zengin_raporlar
                st.session_state["son_tarama"] = simdi_tr.strftime("%d.%m.%Y %H:%M TSİ")
                db.analiz_setini_kaydet(simdi_tr.strftime("%Y-%m-%d"), zengin_raporlar)
                st.rerun()


tab_analistler, tab_bulten, tab_kasa = st.tabs([
    "7 Analist Masası",
    "Canlı Bülten & Kantitatif Matris",
    "Kasa & Performans (/20)"
])


with tab_analistler:
    analist_secenekleri = ["Tüm Analistler (7 Uzman)"] + [a["ad"] for a in ANALIST_KADROSU]
    secili_analist = st.selectbox("Uzman Analist Seçimi", analist_secenekleri)

    raporlar = st.session_state["analist_raporlari"]
    if not raporlar:
        st.info(
            "Yukarıdaki 'Küresel Piyasayı Tara & 7 Analisti Çalıştır' butonuna dokunarak "
            "7 analistin 09:00–23:00 ve 23:45–08:45 TSİ kupon veya PAS kararlarını oluşturun."
        )
    else:
        aktif_kupon_sayac = 0
        pas_kupon_sayac = 0
        for r in raporlar:
            for k_kod in ["gunduz", "gece"]:
                if r[k_kod].get("durum") == "AKTIF":
                    aktif_kupon_sayac += 1
                else:
                    pas_kupon_sayac += 1

        st.caption(
            f"Mevcut Taramada Üretilen Aktif Kupon: {aktif_kupon_sayac} | "
            f"Disiplin Gereği PAS Geçilen Kuşak: {pas_kupon_sayac}"
        )

        for kayit in raporlar:
            if secili_analist != "Tüm Analistler (7 Uzman)" and kayit["analist"]["ad"] != secili_analist:
                continue
            MobilTerminalArayuzu.analist_kart_grubu_ciz(kayit, secili_kusak)


with tab_bulten:
    st.subheader("Zaman Kuşaklarına Göre İşlenmiş Kantitatif Bülten")
    kusak_listesi = [
        ("gunduz", "09:00 – 23:00 TSİ Gündüz / Akşam Havuzu"),
        ("gece", "23:45 – 08:45 TSİ Gece / Sabaha Karşı Havuzu")
    ]

    for k_kod, k_baslik in kusak_listesi:
        maclar = st.session_state["havuz"].get(k_kod, [])
        st.markdown(f"**{k_baslik} ({len(maclar)} karşılaşma)**")
        if not maclar:
            st.caption("Bu pencere için aktif bülten verisi bulunmuyor.")
            continue

        satirlar = []
        for m in maclar:
            mat = m.get("matematik", {})
            steam = m.get("steam_endeksi", {})
            lik = m.get("likidite", {})
            xg_veya_barem = (
                f"{mat.get('ev_xg')}-{mat.get('dep_xg')} (Top {mat.get('toplam_xg')})"
                if m["brans"] == "futbol"
                else f"Proj {mat.get('toplam_xg')} / Barem {mat.get('toplam_barem')}"
            )
            satirlar.append({
                "Saat (TSİ)": m["saat_tr"],
                "Lig": m["lig"],
                "Karşılaşma": m["mac"],
                "Sharp MS": str(m.get("sharp_ms", {})),
                "Steam %": f"+%{steam.get('en_yuksek_steam', 0)} ({steam.get('en_guclu_taraf') or '-'})",
                "xG / Barem": xg_veya_barem,
                "Entropi": mat.get("piyasa_entropi", "-"),
                "Likidite": f"{lik.get('likidite_skoru', 0)}/100"
            })
        st.dataframe(pd.DataFrame(satirlar), use_container_width=True, hide_index=True)


with tab_kasa:
    st.subheader("20 Birimlik Portföy Özeti & Analist Karnesi")
    genel_ozet = db.portfoy_genel_ozeti()
    MobilTerminalArayuzu.kasa_kpi_kartlari_ciz(genel_ozet)

    egri_verisi = db.kumulatif_bakiye_egrisi()
    if len(egri_verisi) > 1:
        st.markdown("#### Kümülatif Birim Performans Eğrisi (/20 Ölçeği)")
        df_egri = pd.DataFrame(egri_verisi)
        fig = px.line(
            df_egri,
            x="İşlem",
            y="Kümülatif Birim (/20)",
            hover_data=["Etiket"],
            markers=True
        )
        fig.update_layout(
            paper_bgcolor="#0C1322",
            plot_bgcolor="#0C1322",
            font_color="#E2E8F0",
            height=290,
            margin=dict(l=16, r=16, t=20, b=16)
        )
        st.plotly_chart(fig, use_container_width=True)

    karne_verisi = db.analist_performans_karnesi()
    if karne_verisi:
        st.markdown("#### 7 Analist Performans & Disiplin Tablosu")
        st.dataframe(pd.DataFrame(karne_verisi), use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("Aktif Kupon Sonuçlandırma")
    aktif_kayitlar = db.kuponlari_listele(sadece_aktif=True, limit=45)
    if not aktif_kayitlar:
        st.caption("Henüz sonuçlandırılacak aktif bir kupon bulunmuyor.")
    else:
        for g in aktif_kayitlar:
            c1, c2, c3, c4, c5 = st.columns([3.2, 2.2, 1, 1, 1])
            with c1:
                st.write(f"**{g['analist_ad']}** • {g['tarih']} ({g['kusak'].upper()})")
            with c2:
                st.write(f"Stake: **{g['kupon_stake']}/20** | Oran: **{g['toplam_oran']}** | `{g['durum']}`")
            with c3:
                if st.button("Kazandı", key=f"k_{g['id']}"):
                    db.kupon_durumu_guncelle(g["id"], "KAZANDI")
                    st.rerun()
            with c4:
                if st.button("Kaybetti", key=f"y_{g['id']}"):
                    db.kupon_durumu_guncelle(g["id"], "KAYBETTI")
                    st.rerun()
            with c5:
                if st.button("İade", key=f"i_{g['id']}"):
                    db.kupon_durumu_guncelle(g["id"], "IADE")
                    st.rerun()
