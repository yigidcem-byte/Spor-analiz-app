import json
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional
from cekirdek.ayarlar_ve_sabitler import TR_SAAT_DILIMI


class PortfoyVeKarneVeritabani:
    """
    Kurumsal Kupon Arşivi ve 20 Birimlik Kasa Performans Veritabanı:
    - 7 analistin Gündüz (09:00-23:00) ve Gece (23:45-08:45) kuponlarını saklar
    - PAS geçilen kuşakların disiplin oranını takip eder
    - Sonuçlandırılan kuponlar (KAZANDI / KAYBETTI / IADE) üzerinden analist bazlı
      net /20 birim kâr-zarar, ROI % ve kümülatif bakiye eğrisi üretir.
    """

    def __init__(self, db_yolu: str = "betquant_kurumsal.db"):
        self.db_yolu = db_yolu
        self._semayi_hazirla()

    def _baglanti_ac(self):
        return sqlite3.connect(self.db_yolu, check_same_thread=False)

    def _semayi_hazirla(self):
        with self._baglanti_ac() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS kupon_arsivi (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tarih TEXT NOT NULL,
                    kusak TEXT NOT NULL,
                    analist_id TEXT NOT NULL,
                    analist_ad TEXT NOT NULL,
                    durum TEXT NOT NULL,
                    kupon_stake INTEGER NOT NULL,
                    toplam_oran REAL NOT NULL,
                    ortalama_ev REAL NOT NULL,
                    mac_sayisi INTEGER NOT NULL,
                    detay_json TEXT NOT NULL,
                    kayit_zamani TEXT NOT NULL,
                    UNIQUE(tarih, kusak, analist_id)
                )
            """)
            conn.commit()

    def analiz_setini_kaydet(self, tarih_str: str, raporlar: List[Dict]):
        """7 analistin ürettiği güncel Gündüz/Gece raporlarını veritabanına yazar."""
        simdi_str = datetime.now(TR_SAAT_DILIMI).strftime("%Y-%m-%d %H:%M:%S")
        with self._baglanti_ac() as conn:
            for item in raporlar:
                analist = item["analist"]
                for kusak_kod in ["gunduz", "gece"]:
                    k = item[kusak_kod]
                    durum = "PAS" if k.get("durum") == "PAS" else "BEKLIYOR"

                    conn.execute("""
                        INSERT INTO kupon_arsivi (
                            tarih, kusak, analist_id, analist_ad, durum,
                            kupon_stake, toplam_oran, ortalama_ev, mac_sayisi,
                            detay_json, kayit_zamani
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(tarih, kusak, analist_id) DO UPDATE SET
                            durum = CASE
                                WHEN kupon_arsivi.durum IN ('KAZANDI', 'KAYBETTI', 'IADE')
                                THEN kupon_arsivi.durum
                                ELSE excluded.durum
                            END,
                            kupon_stake = excluded.kupon_stake,
                            toplam_oran = excluded.toplam_oran,
                            ortalama_ev = excluded.ortalama_ev,
                            mac_sayisi = excluded.mac_sayisi,
                            detay_json = excluded.detay_json,
                            kayit_zamani = excluded.kayit_zamani
                    """, (
                        tarih_str,
                        kusak_kod,
                        analist["id"],
                        analist["ad"],
                        durum,
                        int(k.get("kupon_stake", 0)),
                        float(k.get("toplam_oran", 0.0)),
                        float(k.get("ortalama_ev", 0.0)),
                        len(k.get("maclar", [])),
                        json.dumps(k, ensure_ascii=False),
                        simdi_str
                    ))
            conn.commit()

    def kuponlari_listele(
        self,
        sadece_aktif: bool = False,
        kusak_filtre: Optional[str] = None,
        limit: int = 80
    ) -> List[Dict]:
        """Kayıtlı kuponları filtreleyerek döndürür."""
        kosullar: List[str] = []
        parametreler: List = []

        if sadece_aktif:
            kosullar.append("durum != 'PAS'")
        if kusak_filtre in ("gunduz", "gece"):
            kosullar.append("kusak = ?")
            parametreler.append(kusak_filtre)

        where_blogu = f"WHERE {' AND '.join(kosullar)}" if kosullar else ""
        sorgu = f"""
            SELECT id, tarih, kusak, analist_id, analist_ad, durum,
                   kupon_stake, toplam_oran, ortalama_ev, mac_sayisi,
                   detay_json, kayit_zamani
            FROM kupon_arsivi
            {where_blogu}
            ORDER BY id DESC
            LIMIT ?
        """
        parametreler.append(limit)

        with self._baglanti_ac() as conn:
            satirlar = conn.execute(sorgu, tuple(parametreler)).fetchall()

        sonuclar: List[Dict] = []
        for s in satirlar:
            sonuclar.append({
                "id": s[0],
                "tarih": s[1],
                "kusak": s[2],
                "analist_id": s[3],
                "analist_ad": s[4],
                "durum": s[5],
                "kupon_stake": s[6],
                "toplam_oran": s[7],
                "ortalama_ev": s[8],
                "mac_sayisi": s[9],
                "detay": json.loads(s[10]),
                "kayit_zamani": s[11]
            })
        return sonuclar

    def kupon_durumu_guncelle(self, kupon_id: int, yeni_durum: str):
        """Kupon sonucunu KAZANDI, KAYBETTI, IADE veya BEKLIYOR olarak günceller."""
        if yeni_durum not in ("KAZANDI", "KAYBETTI", "IADE", "BEKLIYOR"):
            return
        with self._baglanti_ac() as conn:
            conn.execute(
                "UPDATE kupon_arsivi SET durum = ? WHERE id = ?",
                (yeni_durum, kupon_id)
            )
            conn.commit()

    def analist_performans_karnesi(self) -> List[Dict]:
        """7 analistin tüm zamanlardaki 20 birimlik kasa performans tablosunu hesaplar."""
        with self._baglanti_ac() as conn:
            satirlar = conn.execute("""
                SELECT
                    analist_ad,
                    COUNT(*) as toplam_kusak,
                    SUM(CASE WHEN durum != 'PAS' THEN 1 ELSE 0 END) as aktif_kupon,
                    SUM(CASE WHEN durum = 'PAS' THEN 1 ELSE 0 END) as pas_sayisi,
                    SUM(CASE WHEN durum = 'KAZANDI' THEN 1 ELSE 0 END) as kazanan,
                    SUM(CASE WHEN durum = 'KAYBETTI' THEN 1 ELSE 0 END) as kaybeden,
                    SUM(CASE WHEN durum IN ('KAZANDI', 'KAYBETTI') THEN kupon_stake ELSE 0 END) as riske_edilen,
                    SUM(
                        CASE
                            WHEN durum = 'KAZANDI' THEN (kupon_stake * (toplam_oran - 1.0))
                            WHEN durum = 'KAYBETTI' THEN (-kupon_stake)
                            ELSE 0.0
                        END
                    ) as net_birim,
                    AVG(CASE WHEN durum != 'PAS' THEN toplam_oran ELSE NULL END) as ort_oran
                FROM kupon_arsivi
                GROUP BY analist_id, analist_ad
                ORDER BY net_birim DESC, aktif_kupon DESC
            """).fetchall()

        karne: List[Dict] = []
        for s in satirlar:
            sonuclanan = (s[4] or 0) + (s[5] or 0)
            isabet = round(((s[4] or 0) / sonuclanan) * 100.0, 1) if sonuclanan > 0 else 0.0
            riske = float(s[6] or 0.0)
            net = float(s[7] or 0.0)
            roi = round((net / riske) * 100.0, 1) if riske > 0 else 0.0

            karne.append({
                "Analist": s[0],
                "Taranan Kuşak": s[1],
                "Aktif Kupon": s[2],
                "PAS": s[3],
                "Kazanan": s[4],
                "Kaybeden": s[5],
                "İsabet %": isabet,
                "Riske Edilen (/20)": round(riske, 1),
                "Net Birim (/20)": round(net, 2),
                "ROI %": roi,
                "Ort. Oran": round(float(s[8] or 0.0), 2)
            })
        return karne

    def portfoy_genel_ozeti(self) -> Dict:
        """Üst KPI kartları için toplam kasa ve disiplin istatistiklerini döndürür."""
        karne = self.analist_performans_karnesi()
        if not karne:
            return {
                "toplam_net_birim": 0.0,
                "genel_roi": 0.0,
                "aktif_kupon_sayisi": 0,
                "pas_orani_yuzde": 0.0,
                "lider_analist": "Henüz veri yok"
            }

        toplam_net = sum(x["Net Birim (/20)"] for x in karne)
        toplam_riske = sum(x["Riske Edilen (/20)"] for x in karne)
        toplam_aktif = sum(x["Aktif Kupon"] for x in karne)
        toplam_pas = sum(x["PAS"] for x in karne)
        toplam_kusak = toplam_aktif + toplam_pas

        genel_roi = round((toplam_net / toplam_riske) * 100.0, 1) if toplam_riske > 0 else 0.0
        pas_orani = round((toplam_pas / toplam_kusak) * 100.0, 1) if toplam_kusak > 0 else 0.0

        return {
            "toplam_net_birim": round(toplam_net, 2),
            "genel_roi": genel_roi,
            "aktif_kupon_sayisi": toplam_aktif,
            "pas_orani_yuzde": pas_orani,
            "lider_analist": karne[0]["Analist"]
        }

    def kumulatif_bakiye_egrisi(self) -> List[Dict]:
        """Sonuçlanan kuponların kronolojik kümülatif /20 birim grafiği için veri üretir."""
        with self._baglanti_ac() as conn:
            satirlar = conn.execute("""
                SELECT id, tarih, kusak, analist_ad, durum, kupon_stake, toplam_oran
                FROM kupon_arsivi
                WHERE durum IN ('KAZANDI', 'KAYBETTI')
                ORDER BY id ASC
            """).fetchall()

        if not satirlar:
            return []

        kumulatif = 0.0
        seri: List[Dict] = [{"İşlem": 0, "Kümülatif Birim (/20)": 0.0, "Etiket": "Başlangıç"}]

        for idx, s in enumerate(satirlar, start=1):
            stake = float(s[5])
            oran = float(s[6])
            fark = (stake * (oran - 1.0)) if s[4] == "KAZANDI" else (-stake)
            kumulatif = round(kumulatif + fark, 2)
            seri.append({
                "İşlem": idx,
                "Kümülatif Birim (/20)": kumulatif,
                "Etiket": f"{s[1]} | {s[3]} ({s[2].upper()})"
            })
        return seri
