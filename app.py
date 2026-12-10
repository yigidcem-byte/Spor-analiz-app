"""
BetQuant AI - Kantitatif Spor Analitiği ve 7 Bağımsız Analist Terminali (app.py)
--------------------------------------------------------------------------------
- iPad ve mobil uyumlu Streamlit arayüzü
- The Odds API & API-Sports canlı bülten entegrasyonu
- Shin & Power Devigging + Dixon-Coles Poisson / Gaussian + 10.000 Monte Carlo
- 7 bağımsız analist (oy hakkı yok, ayrı uzman görüşleri, /20 güven skoru)
- TR İddaa 1.40+ oran filtresi, sabah 1-2 öne çıkan tercih ve SQLite ROI karnesi
"""

from __future__ import annotations

import importlib.util
import os
import sys
from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# Ana dizindeki analist dosyalarını `analysts.*` paketine yönlendirme
# ---------------------------------------------------------------------------
_DIR = os.path.dirname(os.path.abspath(__file__))
if _DIR not in sys.path:
    sys.path.insert(0, _DIR)

if "analysts" not in sys.modules and os.path.exists(os.path.join(_DIR, "__init__.py")):
    _spec = importlib.util.spec_from_file_location(
        "analysts", os.path.join(_DIR, "__init__.py"), submodule_search_locations=[_DIR]
    )
    if _spec and _spec.loader:
        _mod = importlib.util.module_from_spec(_spec)
        sys.modules["analysts"] = _mod
        try:
            _spec.loader.exec_module(_mod)
        except Exception:
            pass

import pandas as pd
import streamlit as st

from orchestrator import (
    MIN_IDDAA_ODDS,
    fetch_fixtures_and_odds,
    init_db,
    run_morning_pipeline,
    save_prediction,
)
from settler import (
    auto_settle_pending,
    get_analyst_scorecards,
    get_predictions,
    settle_single_prediction,
)

st.set_page_config(
    page_title="BetQuant AI Terminal",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1180px; }
    .pick-card {
        background: #111827;
        border: 1px solid #1f2937;
        border-left: 4px solid #10b981;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 12px;
    }
    .analyst-card {
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 8px;
        padding: 12px 14px;
        margin-bottom: 8px;
    }
    .badge-ok {
        background: #064e3b; color: #6ee7b7;
        padding: 2px 8px; border-radius: 6px; font-weight: 600; font-size: 0.82rem;
    }
    .badge-low {
        background: #3f2e12; color: #fcd34d;
        padding: 2px 8px; border-radius: 6px; font-weight: 600; font-size: 0.82rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

init_db()

# ---------------------------------------------------------------------------
# Üst Başlık ve Kontrol Çubuğu
# ---------------------------------------------------------------------------
st.title("📊 BetQuant AI — Kantitatif Analiz Terminali")
st.caption(
    "Shin & Power Devigging • Dixon-Coles Poisson / Gaussian • 10K Monte Carlo • "
    "7 Bağımsız Analist (Oy Birliği Yok) • TR İddaa 1.40+ Kalibrasyonu"
)

col_f1, col_f2, col_f3, col_f4 = st.columns([1.2, 1.2, 1.0, 1.2])
with col_f1:
    sport_choice = st.selectbox("Branş", ["Futbol", "Basketbol", "Buz Hokeyi"], index=0)
with col_f2:
    min_odds_input = st.number_input(
        "Min. TR İddaa Oranı", min_value=1.15, max_value=5.00, value=MIN_IDDAA_ODDS, step=0.05
    )
with col_f3:
    max_picks_input = st.selectbox("Günlük Hedef Tercih", [1, 2, 3], index=1)
with col_f4:
    st.write("")
    run_btn = st.button("🚀 Sabah Bültenini Analiz Et", use_container_width=True, type="primary")

if "pipeline_result" not in st.session_state:
    st.session_state["pipeline_result"] = None

if run_btn:
    with st.spinner("Canlı oranlar çekiliyor, devig & simülasyon ve 7 bağımsız analist çalıştırılıyor..."):
        fixtures = fetch_fixtures_and_odds(sport=sport_choice)
        if not fixtures:
            st.warning(
                "API üzerinden aktif bülten çekilemedi (API anahtarı veya lig takvimi boş olabilir). "
                "Aşağıdaki 'Manuel Maç Ekle' bölümünden istediğin maçın oranlarını girerek hemen analiz edebilirsin."
            )
        else:
            st.session_state["pipeline_result"] = run_morning_pipeline(
                matches=fixtures,
                min_iddaa_odds=min_odds_input,
                max_daily_picks=max_picks_input,
                auto_save_top_picks=False,
            )

# ---------------------------------------------------------------------------
# Manuel Maç / Oran Girişi
# ---------------------------------------------------------------------------
with st.expander("➕ Manuel Maç & Piyasa Oranı Ekle (Tekil Maç Analizi)"):
    mc1, mc2, mc3 = st.columns(3)
    with mc1:
        m_league = st.text_input("Lig", value="Süper Lig")
        m_home = st.text_input("Ev Sahibi", value="Galatasaray")
        m_away = st.text_input("Deplasman", value="Trabzonspor")
    with mc2:
        m_o1 = st.number_input("MS 1 Oranı (Sharp/Avrupa)", min_value=1.05, value=1.72, step=0.02)
        m_ox = st.number_input("MS X Oranı (Futbol)", min_value=1.05, value=3.85, step=0.05)
        m_o2 = st.number_input("MS 2 Oranı", min_value=1.05, value=4.60, step=0.05)
    with mc3:
        m_line = st.number_input("Alt/Üst Baremi", min_value=0.5, value=2.5, step=0.5)
        m_over = st.number_input("Üst Oranı", min_value=1.05, value=1.78, step=0.02)
        m_under = st.number_input("Alt Oranı", min_value=1.05, value=2.04, step=0.02)

    if st.button("Bu Maçı 7 Analistle İncele", use_container_width=True):
        custom_match = {
            "match_id": f"manual_{m_home}_{m_away}_{sport_choice}".replace(" ", "_"),
            "sport": sport_choice,
            "league": m_league,
            "home_team": m_home,
            "away_team": m_away,
            "commence_time": "Manuel Bülten",
            "odds_home": m_o1,
            "odds_draw": m_ox if sport_choice == "Futbol" else None,
            "odds_away": m_o2,
            "odds_over": m_over,
            "odds_under": m_under,
            "total_line": m_line,
        }
        st.session_state["pipeline_result"] = run_morning_pipeline(
            matches=[custom_match],
            min_iddaa_odds=min_odds_input,
            max_daily_picks=max_picks_input,
            auto_save_top_picks=False,
        )

# ---------------------------------------------------------------------------
# Ana Sekmeler
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs(
    [
        "🎯 Günün 1-2 Öne Çıkan Tercihi",
        "🧠 7 Bağımsız Analist Masası",
        "📐 Devig & Monte Carlo Motoru",
        "📒 Portföy & Analist Karnesi (ROI)",
    ]
)

res = st.session_state.get("pipeline_result")

# === SEKME 1: Günün En Güçlü 1-2 Tercihi ===
with tab1:
    if not res:
        st.info("Analiz sonuçlarını görmek için yukarıdan 'Sabah Bültenini Analiz Et' butonuna bas veya manuel maç ekle.")
    else:
        top_picks: List[Dict[str, Any]] = res.get("top_picks", [])
        st.subheader(f"Sabah Filtresi: TR İddaa {min_odds_input:.2f}+ Oranlı Öne Çıkanlar")
        if not top_picks:
            st.warning(
                f"Mevcut maçlarda {min_odds_input:.2f}+ TR İddaa oranını ve minimum güven eşiğini karşılayan "
                "yüksek değerli tercih bulunamadı. Zorlama tercih üretilmedi."
            )
        else:
            for idx, tp in enumerate(top_picks, start=1):
                st.markdown(
                    f"""
                    <div class="pick-card">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                            <div>
                                <strong>#{idx} • {tp['home_team']} - {tp['away_team']}</strong>
                                <span style="color:#9ca3af; font-size:0.88rem;"> ({tp['league']})</span>
                            </div>
                            <div>
                                <span class="badge-ok">Güven: {tp['confidence_20']} / 20</span>
                                <span class="badge-ok" style="margin-left:6px;">TR İddaa Tahmini: {tp['iddaa_odds']:.2f}</span>
                            </div>
                        </div>
                        <div style="margin-top:8px; font-size:1.02rem;">
                            <strong>Pazar:</strong> {tp['market']} &nbsp;|&nbsp;
                            <strong>Tercih:</strong> <span style="color:#34d399;">{tp['selection']}</span> &nbsp;|&nbsp;
                            <strong>Analist:</strong> {tp['analyst_name']}
                        </div>
                        <div style="margin-top:6px; color:#d1d5db; font-size:0.92rem;">
                            {tp['reasoning']}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"💾 #{idx} Tercihini SQLite Portföye Kaydet ({tp['selection']})",
                    key=f"save_top_{idx}_{tp['match_id']}_{tp['analyst_id']}",
                ):
                    row_id = save_prediction(tp)
                    st.success(f"Portföye kaydedildi (Kayıt #{row_id}).")

# === SEKME 2: 7 Bağımsız Analist Masası ===
with tab2:
    if not res or not res.get("matches"):
        st.info("Önce bir bülten veya manuel maç analizi çalıştır.")
    else:
        for m_bundle in res["matches"]:
            m = m_bundle["match"]
            with st.expander(
                f"⚽ {m['home_team']} vs {m['away_team']} — {m['league']}", expanded=True
            ):
                for op in m_bundle["analysts"]:
                    badge_cls = "badge-ok" if op["iddaa_odds"] >= min_odds_input else "badge-low"
                    st.markdown(
                        f"""
                        <div class="analyst-card">
                            <div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:6px;">
                                <strong>{op['analyst_name']}</strong>
                                <span>
                                    <span class="{badge_cls}">İddaa: {op['iddaa_odds']:.2f}</span>
                                    <span class="badge-ok" style="margin-left:6px;">Güven: {op['confidence_20']}/20</span>
                                </span>
                            </div>
                            <div style="margin-top:5px;">
                                <strong>{op['market']}:</strong> {op['selection']}
                                <span style="color:#9ca3af; font-size:0.85rem;"> (Adil Oran: {op['fair_odds']:.2f} | EV: %{op['ev_pct']:+.1f})</span>
                            </div>
                            <div style="margin-top:4px; color:#cbd5e1; font-size:0.88rem;">{op['reasoning']}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        f"➕ Portföye Ekle ({op['analyst_id']} — {op['selection']})",
                        key=f"add_{m['match_id']}_{op['analyst_id']}",
                    ):
                        rec = {
                            "match_id": m["match_id"],
                            "sport": m["sport"],
                            "league": m["league"],
                            "home_team": m["home_team"],
                            "away_team": m["away_team"],
                            "commence_time": m.get("commence_time", ""),
                            **op,
                        }
                        rid = save_prediction(rec)
                        st.success(f"Kaydedildi (#{rid}).")

# === SEKME 3: Devig & Monte Carlo Motoru ===
with tab3:
    if not res or not res.get("matches"):
        st.info("Kantitatif motor çıktılarını görmek için analiz çalıştır.")
    else:
        for m_bundle in res["matches"]:
            m = m_bundle["match"]
            q = m_bundle["quant"]
            st.markdown(f"#### {m['home_team']} - {m['away_team']} ({m['league']})")
            qc1, qc2 = st.columns(2)
            with qc1:
                st.write("**Shin & Power Devigging (Adil Olasılıklar)**")
                st.json({"Shin Devig": q["devig_shin"], "Power Devig": q["devig_power"]})
            with qc2:
                st.write("**Dixon-Coles / Gaussian & 10.000 Monte Carlo**")
                st.json(q["simulation"])
            st.divider()

# === SEKME 4: Portföy & Analist Karnesi ===
with tab4:
    sc1, sc2 = st.columns([1.2, 2.8])
    with sc1:
        if st.button("🔄 Biten Maçları API'den Sonuçlandır", use_container_width=True):
            summary = auto_settle_pending()
            st.info(
                f"Kontrol edilen: {summary['checked']} | "
                f"Otomatik sonuçlanan: {summary['settled']} | "
                f"Manuel istatistik bekleyen: {summary['needs_manual']}"
            )

    st.subheader("7 Analist Performans & ROI Karnesi")
    scorecards = get_analyst_scorecards()
    if scorecards:
        df_cards = pd.DataFrame(scorecards).drop(columns=["analyst_id"], errors="ignore")
        st.dataframe(df_cards, use_container_width=True, hide_index=True)

    st.subheader("Kayıtlı Tahminler & Manuel Sonuçlandırma")
    status_opt = st.selectbox("Durum Filtresi", ["TÜMÜ", "BEKLEMEDE", "KAZANDI", "KAYBETTİ", "İADE"])
    preds = get_predictions(status_filter=status_opt)
    if not preds:
        st.write("Bu filtrede henüz kayıtlı tahmin bulunmuyor.")
    else:
        df_preds = pd.DataFrame(preds)[
            [
                "id",
                "league",
                "home_team",
                "away_team",
                "analyst_name",
                "market",
                "selection",
                "iddaa_odds",
                "confidence_20",
                "status",
                "actual_result",
                "profit_unit",
            ]
        ]
        st.dataframe(df_preds, use_container_width=True, hide_index=True)

        pending_list = [p for p in preds if p["status"] == "BEKLEMEDE"]
        if pending_list:
            with st.expander("✍️ Bekleyen Tahmini Manuel Sonuçlandır (Korner / Kart / İY dahil)"):
                sel_id = st.selectbox(
                    "Tahmin ID",
                    [p["id"] for p in pending_list],
                    format_func=lambda x: next(
                        f"#{p['id']} | {p['home_team']}-{p['away_team']} | {p['selection']} ({p['analyst_id']})"
                        for p in pending_list
                        if p["id"] == x
                    ),
                )
                mc_a, mc_b, mc_c, mc_d = st.columns(4)
                with mc_a:
                    ms_h = st.number_input("MS Ev Gol", min_value=0, value=1, step=1)
                    ms_a = st.number_input("MS Dep Gol", min_value=0, value=0, step=1)
                with mc_b:
                    iy_h = st.number_input("İY Ev Gol (-1=Yok)", min_value=-1, value=-1, step=1)
                    iy_a = st.number_input("İY Dep Gol (-1=Yok)", min_value=-1, value=-1, step=1)
                with mc_c:
                    k_tot = st.number_input("Toplam Korner (-1=Yok)", min_value=-1, value=-1, step=1)
                with mc_d:
                    c_tot = st.number_input("Toplam Kart (-1=Yok)", min_value=-1, value=-1, step=1)

                if st.button("Kaydı Sonuçlandır"):
                    out = settle_single_prediction(
                        prediction_id=int(sel_id),
                        home_score=int(ms_h),
                        away_score=int(ms_a),
                        ht_home=None if iy_h < 0 else int(iy_h),
                        ht_away=None if iy_a < 0 else int(iy_a),
                        total_corners=None if k_tot < 0 else int(k_tot),
                        total_cards=None if c_tot < 0 else int(c_tot),
                    )
                    if out.get("ok"):
                        st.success(f"Sonuç işlendi: {out['status']} ({out['profit_unit']:+.2f} birim)")
                        st.rerun()
                    else:
                        st.error(out.get("error", "Sonuçlandırılamadı."))
