import streamlit as st
from typing import Dict, List


class MobilTerminalArayuzu:
    """
    iPad ve Mobil Odaklı Koyu Finansal Terminal Arayüzü:
    - Tek sütunlu okunabilir kart yapısı ve finansal tabular rakam hizalaması
    - 20 üzerinden disiplinli stake rozetleri, EV% ve Monte Carlo stres göstergeleri
    - Uzun paragraf analizleri gözü yormadan sunan kontrastlı tipografi
    """

    @staticmethod
    def sayfa_stili_yukle():
        st.markdown("""
        <style>
            .stApp {
                background-color: #070B14;
                color: #F1F5F9;
            }
            .block-container {
                padding-top: 1.1rem;
                padding-bottom: 3.2rem;
                max-width: 1060px;
            }
            .bq-hero {
                background: linear-gradient(135deg, #0D1526 0%, #162238 100%);
                border: 1px solid #293854;
                border-radius: 16px;
                padding: 18px 20px;
                margin-bottom: 14px;
            }
            .bq-hero-title {
                font-size: 1.42rem;
                font-weight: 800;
                color: #F8FAFC;
                letter-spacing: -0.02em;
                margin: 0;
            }
            .bq-hero-sub {
                font-size: 0.85rem;
                color: #94A3B8;
                margin-top: 5px;
                line-height: 1.45;
            }
            .status-strip {
                display: flex;
                flex-wrap: wrap;
                gap: 8px;
                margin-bottom: 14px;
            }
            .status-chip {
                background-color: #0E1628;
                border: 1px solid #23314D;
                border-radius: 10px;
                padding: 6px 12px;
                font-size: 0.80rem;
                color: #CBD5E1;
                font-variant-numeric: tabular-nums;
            }
            .analyst-header-card {
                background-color: #0F172A;
                border-left: 4px solid #10B981;
                border-top: 1px solid #1E293B;
                border-right: 1px solid #1E293B;
                border-bottom: 1px solid #1E293B;
                border-radius: 12px;
                padding: 14px 16px;
                margin-top: 20px;
                margin-bottom: 10px;
            }
            .coupon-active-box {
                background-color: #0C1322;
                border: 1px solid #22304A;
                border-radius: 14px;
                padding: 15px 16px;
                margin-bottom: 12px;
            }
            .coupon-pas-box {
                background-color: #0A0F1A;
                border: 1px dashed #334155;
                border-radius: 14px;
                padding: 15px 16px;
                margin-bottom: 12px;
            }
            .pill-stake {
                display: inline-block;
                background-color: rgba(16, 185, 129, 0.16);
                color: #34D399;
                border: 1px solid rgba(16, 185, 129, 0.42);
                font-weight: 800;
                font-size: 0.83rem;
                padding: 4px 11px;
                border-radius: 999px;
                font-variant-numeric: tabular-nums;
            }
            .pill-odds {
                display: inline-block;
                background-color: rgba(245, 158, 11, 0.15);
                color: #FBBF24;
                border: 1px solid rgba(245, 158, 11, 0.38);
                font-weight: 800;
                font-size: 0.83rem;
                padding: 4px 11px;
                border-radius: 999px;
                margin-left: 6px;
                font-variant-numeric: tabular-nums;
            }
            .pill-ev {
                display: inline-block;
                background-color: rgba(56, 189, 248, 0.14);
                color: #38BDF8;
                border: 1px solid rgba(56, 189, 248, 0.35);
                font-weight: 700;
                font-size: 0.80rem;
                padding: 4px 10px;
                border-radius: 999px;
                margin-left: 6px;
                font-variant-numeric: tabular-nums;
            }
            .pill-pas {
                display: inline-block;
                background-color: rgba(100, 116, 139, 0.18);
                color: #CBD5E1;
                border: 1px solid #475569;
                font-weight: 700;
                font-size: 0.78rem;
                padding: 3px 10px;
                border-radius: 999px;
            }
            .match-detail-card {
                background-color: #111A2E;
                border: 1px solid #243352;
                border-radius: 12px;
                padding: 15px;
                margin-top: 10px;
                margin-bottom: 10px;
            }
            .match-heading {
                font-size: 1.03rem;
                font-weight: 800;
                color: #F8FAFC;
            }
            .match-subline {
                font-size: 0.80rem;
                color: #94A3B8;
                margin-top: 2px;
            }
            .match-pick-bar {
                color: #34D399;
                font-weight: 800;
                font-size: 0.93rem;
                margin-top: 8px;
                font-variant-numeric: tabular-nums;
            }
            .match-quant-strip {
                font-size: 0.78rem;
                color: #CBD5E1;
                background-color: #080E1A;
                border: 1px solid #1C2942;
                padding: 7px 11px;
                border-radius: 8px;
                margin-top: 8px;
                margin-bottom: 11px;
                line-height: 1.45;
                font-variant-numeric: tabular-nums;
            }
            .match-essay-text {
                font-size: 0.92rem;
                line-height: 1.68;
                color: #E2E8F0;
                white-space: pre-line;
            }
            .kpi-box {
                background-color: #0E1628;
                border: 1px solid #23314D;
                border-radius: 12px;
                padding: 13px 15px;
                text-align: left;
            }
            .kpi-label {
                font-size: 0.76rem;
                color: #94A3B8;
                text-transform: uppercase;
                letter-spacing: 0.04em;
            }
            .kpi-val {
                font-size: 1.32rem;
                font-weight: 800;
                color: #F8FAFC;
                margin-top: 3px;
                font-variant-numeric: tabular-nums;
            }
        </style>
        """, unsafe_allow_html=True)

    @staticmethod
    def ust_kontrol_paneli_ciz(ozet: Dict, aktif_kusak_metni: str, son_tarama: str):
        st.markdown(f"""
        <div class="bq-hero">
            <div class="bq-hero-title">BetQuant AI • 15 Modüllü Kurumsal Analist Terminali</div>
            <div class="bq-hero-sub">
                {aktif_kusak_metni} &nbsp;•&nbsp; Son Tarama: <b>{son_tarama}</b>
            </div>
        </div>
        <div class="status-strip">
            <div class="status-chip">Gündüz (09:00–23:00): <b>{ozet.get('gunduz_sayisi', 0)} Maç</b></div>
            <div class="status-chip">Gece (23:45–08:45): <b>{ozet.get('gece_sayisi', 0)} Maç</b></div>
            <div class="status-chip">Sharp Hareketli: <b>{ozet.get('sharp_hareketli_mac', 0)} Maç</b></div>
            <div class="status-chip">Taranan Lig: <b>{ozet.get('taranan_lig', 0)}</b></div>
            <div class="status-chip">Kasa Ölçeği: <b>1 – 20 Birim</b></div>
        </div>
        """, unsafe_allow_html=True)

    @classmethod
    def analist_kart_grubu_ciz(cls, kayit: Dict, kusak_filtresi: str = "Tümü"):
        analist = kayit["analist"]
        st.markdown(f"""
        <div class="analyst-header-card">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                <div>
                    <span style="font-size:1.14rem; font-weight:800; color:#F8FAFC;">{analist['ad']}</span>
                    <span style="font-size:0.84rem; color:#94A3B8; margin-left:8px;">{analist['unvan']}</span>
                </div>
                <span class="pill-pas">{analist['rozet']} • Disiplin Eşiği: {analist['min_kupon_stake']}/20</span>
            </div>
            <div style="font-size:0.81rem; color:#94A3B8; margin-top:6px;">
                {analist['analiz_felsefesi']}
            </div>
        </div>
        """, unsafe_allow_html=True)

        kusaklar: List[Dict] = []
        if kusak_filtresi in ("Tümü", "Gündüz (09:00–23:00)"):
            kusaklar.append(kayit["gunduz"])
        if kusak_filtresi in ("Tümü", "Gece (23:45–08:45)"):
            kusaklar.append(kayit["gece"])

        for k in kusaklar:
            if k.get("durum") == "PAS":
                cls._pas_kupon_karti_ciz(k)
            else:
                cls._aktif_kupon_karti_ciz(k)

    @staticmethod
    def _pas_kupon_karti_ciz(kupon: Dict):
        st.markdown(f"""
        <div class="coupon-pas-box">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-bottom:6px;">
                <span style="font-weight:700; font-size:0.93rem; color:#CBD5E1;">{kupon['kusak_etiket']}</span>
                <span class="pill-pas">PAS GEÇİLDİ • İŞLEM YOK</span>
            </div>
            <div style="font-size:0.88rem; line-height:1.58; color:#94A3B8;">
                “{kupon['pas_nedeni']}”
            </div>
        </div>
        """, unsafe_allow_html=True)

    @staticmethod
    def _aktif_kupon_karti_ciz(kupon: Dict):
        stres = kupon.get("stres_testi", {})
        tutma = stres.get("ortak_tutma_yuzde", 0.0)
        risk_etiket = stres.get("risk_seviyesi", "DENGELİ")

        st.markdown(f"""
        <div class="coupon-active-box">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <span style="font-weight:800; font-size:0.98rem; color:#F8FAFC;">{kupon['kusak_etiket']}</span>
                <div>
                    <span class="pill-stake">Kupon Güveni: {kupon['kupon_stake']}/20</span>
                    <span class="pill-odds">Toplam Oran: {kupon['toplam_oran']}</span>
                    <span class="pill-ev">Ort. EV: +%{kupon['ortalama_ev']}</span>
                </div>
            </div>
            <div style="font-size:0.79rem; color:#94A3B8; margin-top:8px; font-variant-numeric:tabular-nums;">
                25K Monte Carlo Ortak Tutma İhtimali: <b>%{tutma}</b> &nbsp;•&nbsp;
                Portföy Sınıfı: <b>{risk_etiket}</b> &nbsp;•&nbsp;
                Seçilen Maç Sayısı: <b>{len(kupon.get('maclar', []))}</b>
            </div>
        </div>
        """, unsafe_allow_html=True)

        for m in kupon.get("maclar", []):
            st.markdown(f"""
            <div class="match-detail-card">
                <div class="match-heading">{m['mac']}</div>
                <div class="match-subline">{m['lig']} &nbsp;•&nbsp; Başlangıç: {m['saat_tr']} TSİ &nbsp;•&nbsp; {m.get('likidite_etiket', '')}</div>
                <div class="match-pick-bar">
                    Tercih: {m['tercih']} @ {m['iddaa_oran']} &nbsp;|&nbsp; Tekil Güven: {m['mac_stake']}/20
                </div>
                <div class="match-quant-strip">
                    Model Gerçek Olasılık: <b>%{m['model_olasilik']}</b> &nbsp;•&nbsp;
                    Net EV: <b>+%{m['ev_yuzde']}</b> &nbsp;•&nbsp;
                    Olasılık Kenarı: <b>+%{m.get('edge_yuzde', 0)}</b> &nbsp;•&nbsp;
                    Kesirli Kelly: <b>%{m['kelly_yuzde']}</b><br/>
                    {m['teknik_not']}
                </div>
                <div class="match-essay-text">{m['yorum']}</div>
            </div>
            """, unsafe_allow_html=True)

    @staticmethod
    def kasa_kpi_kartlari_ciz(genel_ozet: Dict):
        c1, c2, c3, c4 = st.columns(4)
        net_val = genel_ozet.get("toplam_net_birim", 0.0)
        net_renk = "#34D399" if net_val >= 0 else "#F87171"

        with c1:
            st.markdown(f"""
            <div class="kpi-box">
                <div class="kpi-label">Net Birim (/20 Ölçeği)</div>
                <div class="kpi-val" style="color:{net_renk};">{net_val:+.2f} br</div>
            </div>
            """, unsafe_allow_html=True)
        with c2:
            st.markdown(f"""
            <div class="kpi-box">
                <div class="kpi-label">Portföy ROI %</div>
                <div class="kpi-val">%{genel_ozet.get('genel_roi', 0.0)}</div>
            </div>
            """, unsafe_allow_html=True)
        with c3:
            st.markdown(f"""
            <div class="kpi-box">
                <div class="kpi-label">PAS Disiplin Oranı</div>
                <div class="kpi-val">%{genel_ozet.get('pas_orani_yuzde', 0.0)}</div>
            </div>
            """, unsafe_allow_html=True)
        with c4:
            st.markdown(f"""
            <div class="kpi-box">
                <div class="kpi-label">Dönem Lideri</div>
                <div class="kpi-val" style="font-size:1.05rem;">{genel_ozet.get('lider_analist', '-')}</div>
            </div>
            """, unsafe_allow_html=True)
