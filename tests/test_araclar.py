"""Araclarin sabitlenmis gercek veri uzerinde sinanmasi: kesim tarihi, eksik veri ve tutarlilik."""
from __future__ import annotations

import json

import pandas as pd
import pytest

from econllm.araclar.kutu import AracKutusu
from econllm.araclar.ortak import ileri_getiri
from econllm.hatalar import KesimTarihiHatasi

BEKLENEN_ARACLAR = {
    "get_stock_history", "get_index_history", "calculate_indicators", "detect_reversal_events", "find_support_resistance",
    "rank_sector_relative_strength", "test_weekday_pattern", "get_fundamental_metrics", "calculate_fundamental_change",
    "get_macro_context", "get_news_events", "get_speech_features", "run_backtest", "check_data_quality", "build_evidence_bundle",
}


@pytest.fixture(scope="module")
def kutu() -> AracKutusu:
    return AracKutusu()


def test_onbes_arac_kayitli(kutu):
    assert set(kutu.adlar) == BEKLENEN_ARACLAR


def test_veri_kesim_tarihini_asmaz(kutu):
    depo = kutu.depo
    for kod in [*depo.evren.kodlar, depo.evren.endeks_kod]:
        assert depo.fiyat(kod).index.max() <= depo.kesim
    assert depo._oku("kap/finansal_rapor_tarihleri.parquet", "yayin_zamani")["yayin_zamani"].max() < depo.kesim + pd.Timedelta(days=1)
    for seri in ("usdtry", "eurtry", "politika_faizi", "tufe", "fed"):
        assert depo.makro(seri)["yayin_tarihi"].max() <= depo.kesim


def test_kesim_sonrasi_tarih_reddedilir(kutu):
    with pytest.raises(KesimTarihiHatasi):
        kutu.depo.tarih_coz("2026-09-11", kutu.depo.kesim)
    sonuc = kutu.cagir("get_stock_history", {"ticker": "THYAO", "end": "2026-12-31"})
    assert sonuc["hata"] and sonuc["kategori"] == "kesim_tarihi"


def test_bilinmeyen_hisse_dogrulama_hatasi(kutu):
    sonuc = kutu.cagir("calculate_indicators", {"ticker": "XXXXX"})
    assert sonuc["hata"] and sonuc["kategori"] == "dogrulama"


def test_zorunlu_parametre_eksikse_hata(kutu):
    assert kutu.cagir("detect_reversal_events", {"ticker": "ASELS"})["kategori"] == "dogrulama"


def test_ileri_getiri_veri_yetmezse_none():
    seri = pd.Series([10.0, 11.0, 12.0])
    assert ileri_getiri(seri, 0, 2) == pytest.approx(0.2)
    assert ileri_getiri(seri, 1, 2) is None


def test_sektor_siralamasi_medyan_tutarli(kutu):
    c = kutu.cagir("rank_sector_relative_strength", {"tickers": ["BIMAS", "MGROS", "MAVI"], "horizon": 20})
    getiriler = sorted(s["getiri_yuzde"] for s in c["siralama_en_zayiftan_en_gucluye"])
    assert c["sektor_medyan_getiri_yuzde"] == pytest.approx(getiriler[1])
    assert c["en_geride_kalan"]["getiri_yuzde"] == getiriler[0]
    for s in c["siralama_en_zayiftan_en_gucluye"]:
        assert s["medyana_fark_puan"] == pytest.approx(s["getiri_yuzde"] - c["sektor_medyan_getiri_yuzde"], abs=0.02)


def test_olay_sayilari_tutarli(kutu):
    c = kutu.cagir("detect_reversal_events", {"ticker": "ASELS", "event_type": "bollinger_lower_touch"})
    for u in c["tum_olaylar"]["ufuklar"].values():
        assert u["basarili"] + u["basarisiz"] == u["tamamlanan_olay"] <= c["tum_olaylar"]["olay_sayisi"]
    assert len(c["olay_tarihleri"]) == c["tum_olaylar"]["olay_sayisi"]


def test_tamamlanmayan_olay_istatistige_girmez(kutu):
    """Analiz tarihi son olaydan 2 gun sonraya cekilince o olay 5 ve 10 gunluk istatistikten cikmali."""
    tam = kutu.cagir("detect_reversal_events", {"ticker": "ASELS", "event_type": "bollinger_lower_touch"})
    son_olay = pd.Timestamp(tam["olay_tarihleri"][-1])
    takvim = kutu.depo.fiyat("ASELS").index
    bitis = takvim[takvim.get_loc(son_olay) + 2].strftime("%Y-%m-%d")
    c = kutu.cagir("detect_reversal_events", {"ticker": "ASELS", "event_type": "bollinger_lower_touch", "end": bitis})
    eksik = {e["olay_tarihi"]: e["tamamlanmayan_ufuklar_gun"] for e in c["istatistik_disi_olaylar"]}
    assert eksik[son_olay.strftime("%Y-%m-%d")] == [3, 5, 10]
    assert c["tum_olaylar"]["ufuklar"]["5_gun"]["tamamlanan_olay"] < c["tum_olaylar"]["olay_sayisi"]
    assert bitis not in json.dumps(c["tum_olaylar"])


def test_bilanco_yalniz_kap_tarihinden_sonra_gorunur(kutu):
    """2024-07-31 itibariyla 2024/Q2 bilancosu (Agustos'ta aciklandi) gorunmemelidir."""
    c = kutu.cagir("get_fundamental_metrics", {"ticker": "TUPRS", "start": "2024-01-01", "end": "2024-07-31"})
    donemler = [q["donem"] for q in c["ceyrekler"]]
    assert "2024/Q2" not in donemler and "2024/Q1" in donemler
    for q in c["ceyrekler"]:
        assert q["kap_aciklama_zamani"][:10] <= "2024-07-31"


def test_bilanco_tepkisi_eksik_pencere_isaretlenir(kutu):
    """Aciklamadan 8 islem gunu sonra bakildiginda 20 gunluk pencere eksik veri olmalidir."""
    c = kutu.cagir("calculate_fundamental_change", {"ticker": "TUPRS", "start": "2024-01-01", "end": "2026-08-14"})
    son = c["aciklamalar"][-1]
    assert son["donem"] == "2026/Q2"
    assert son["fiyat_tepkisi"]["20_gun"]["durum"] == "eksik_veri"
    assert "getiri_yuzde" in son["fiyat_tepkisi"]["5_gun"]
    assert c["eksik_veri"][0]["tamamlanmayan_ufuklar_gun"] == [20]


def test_oruntu_orneklem_ici_disi_ayri(kutu):
    c = kutu.cagir("test_weekday_pattern", {
        "ticker": "THYAO", "condition_days": ["MON", "TUE", "WED"], "condition_direction": "down",
        "target_days": ["THU", "FRI"], "target_direction": "up", "start": "2024-01-01", "end": "2025-12-31",
        "oos_start": "2026-01-01", "oos_end": "2026-09-10"})
    assert c["orneklem_ici"]["donem"]["bitis"] == "2025-12-31" and c["orneklem_disi"]["donem"]["baslangic"] == "2026-01-01"
    k = c["orneklem_ici"]["kosul_sonrasi_hedef"]
    assert k["isabet_sayisi"] + k["isabetsiz_sayisi"] == c["orneklem_ici"]["kosul_gerceklesme_sayisi"]
    assert any("Coklu test" in u for u in c["uyarilar"])


def test_backtest_sinyal_kaydirma_ve_maliyet(kutu):
    c = kutu.cagir("run_backtest", {"strategy": "technical_event", "ticker": "ASELS", "event_type": "bollinger_lower_touch", "horizons": [5]})
    p = c["strateji_performansi"]["5_gun"]
    assert c["varsayimlar"]["sinyal_kaydirma_gun"] == 1
    assert p["ortalama_net_getiri_yuzde"] == pytest.approx(p["ortalama_brut_getiri_yuzde"] - c["varsayimlar"]["gidis_donus_maliyet_yuzde"], abs=0.02)


def test_kalite_kapisi_gecersiz_hissede_sert_engel(kutu):
    assert kutu.cagir("check_data_quality", {"tickers": ["TSLA"]})["kapi_sonucu"] == "HARD_BLOCK"
    assert kutu.cagir("check_data_quality", {"tickers": ["THYAO"]})["kapi_sonucu"] in ("PASS", "PASS_WITH_WARNINGS")
