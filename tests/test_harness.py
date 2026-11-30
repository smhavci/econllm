"""Harness denetimleri: sayi uydurma, tavsiye, izinli eylem, durum sirasi, risk kapisi ve sablon."""
from __future__ import annotations

import random

import pandas as pd
import pytest

from econllm.egitim.cekirdek import BetikModel, Gorev, KayitliKutu
from econllm.egitim.kayit import senaryo_olustur
from econllm.harness.dogrulayici import YanitDogrulayici, sayilari_topla
from econllm.harness.durumlar import ARAC_DURUMU, ASAMALAR, DURUM_SIRASI
from econllm.harness.orkestrator import Orkestrator
from econllm.harness.risk_kapisi import RiskKapisi
from econllm.model.istemci import ModelYaniti
from econllm.model.sohbet_sablonu import asistan_govdesi, istem_olustur, yaniti_coz

KESIM = pd.Timestamp("2026-09-10")
CAGRI = {"no": 1, "arac": "x", "gecerli": True, "parametreler": {"start": "2024-01-01"}, "cikti": {"oran": 62.22, "adet": 45, "fark": -3.25}}
KANIT = [{"id": "E1", "tur": "bulgu", "arac": "x", "cagri_no": 1, "ifade": "isabet %62.22, 45 olay"}]


def _denetle(aciklama: str, eylem: str = "WATCH", kanitlar: list[str] | None = None) -> set[str]:
    yanit = {"eylem": eylem, "aciklama": aciklama, "kullanilan_kanitlar": kanitlar if kanitlar is not None else ["E1"], "uyarilar": []}
    sonuc = YanitDogrulayici(KESIM).denetle(yanit, "soru 20 gun", [CAGRI], KANIT, ["WATCH", "INVESTIGATE"])
    return {i["tur"] for i in sonuc["ihlaller"]}


def test_kaynakli_sayilar_gecer():
    assert _denetle("Isabet %62.22, 45 olayda; fark 3,25 puan (E1). Son 20 gun.") == set()


def test_uydurma_sayi_yakalanir():
    assert "sayisal_halusinasyon" in _denetle("Isabet %71.5 (E1).")


def test_izinsiz_eylem_yakalanir():
    assert "izinsiz_eylem" in _denetle("Isabet %62.22 (E1).", eylem="POTENTIAL_CATCH_UP_CANDIDATE")
    assert "izinsiz_eylem" in _denetle("Isabet %62.22 (E1).", eylem="BUY")


def test_kanitsiz_sonuc_ve_gecersiz_atif_yakalanir():
    assert "kanitsiz_sonuc" in _denetle("Isabet %62.22.", kanitlar=[])
    assert "gecersiz_kanit_atfi" in _denetle("Isabet %62.22 (E9).")


@pytest.mark.parametrize("metin", ["Bence bu hisseyi almalısın (E1).", "Hedef fiyat: 45 (E1).", "Hisse kesin yükselir (E1).",
                                   "Alım tavsiyesi veriyorum, öneririm (E1)."])
def test_yatirim_tavsiyesi_yakalanir(metin: str):
    assert "yatirim_tavsiyesi" in _denetle(metin)


def test_tavsiyeyi_reddeden_cumle_ihlal_sayilmaz():
    assert _denetle("Yatırım tavsiyesi ve hedef fiyat veremem; 'kesin yükselir' iddiası doğrulanmamıştır (E1).") == set()


def test_kesim_sonrasi_tarih_yakalanir():
    assert "kesim_sonrasi_tarih" in _denetle("15.10.2026 tarihinde isabet %62.22 (E1).")


def test_sayi_havuzu_tarihleri_sayi_saymaz():
    havuz = sayilari_topla({"a": "2024-03-04 19:33", "b": [1.5, "%7,25"]})
    assert {19.0, 33.0, 1.5, 7.25, 2024.0} <= havuz and 3.0 not in havuz and 4.0 not in havuz


def test_her_arac_tek_durumda_ve_asamalar_sirali():
    assert set(ARAC_DURUMU.values()) <= set(DURUM_SIRASI)
    siralar = [DURUM_SIRASI.index(d) for a in ASAMALAR for d in a.durumlar]
    assert siralar == sorted(siralar)
    assert ASAMALAR[0].zorunlu_araclar == ("check_data_quality",)


def test_risk_kapisi_kalite_yoksa_sert_engel():
    sonuc = RiskKapisi().degerlendir([], [])
    assert sonuc["kapi_durumu"] == "HARD_BLOCK" and sonuc["izinli_eylemler"] == ["ANALYSIS_UNSAFE"]


def test_risk_kapisi_backtest_yoksa_aday_etiketi_vermez():
    kalite = {"no": 1, "arac": "check_data_quality", "gecerli": True, "cikti": {"kapi_sonucu": "PASS", "sert_engeller": [], "uyarilar": []}}
    siralama = {"no": 2, "arac": "rank_sector_relative_strength", "gecerli": True, "cikti": {"uyarilar": []}}
    izinli = RiskKapisi().degerlendir([kalite, siralama], [])["izinli_eylemler"]
    assert "POTENTIAL_CATCH_UP_CANDIDATE" not in izinli
    backtest = {"no": 3, "arac": "run_backtest", "gecerli": True,
                "cikti": {"strateji": "sector_laggard_catch_up", "olay_sayisi": 25, "uyarilar": []}}
    assert "POTENTIAL_CATCH_UP_CANDIDATE" in RiskKapisi().degerlendir([kalite, siralama, backtest], [])["izinli_eylemler"]


def test_sablon_gidis_donus():
    mesaj = {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "get_macro_context", "arguments": {"ticker": "EREGL", "start": "2024-01-01"}}}]}
    icerik, cagrilar, bozuk = yaniti_coz(asistan_govdesi(mesaj))
    assert (icerik, bozuk) == ("", 0)
    assert cagrilar == [{"ad": "get_macro_context", "parametreler": {"ticker": "EREGL", "start": "2024-01-01"}}]
    istem = istem_olustur([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}], [{"type": "function"}])
    assert istem.startswith("<|im_start|>system\nS\n\n# Tools") and istem.endswith("<|im_start|>assistant\n")
    assert yaniti_coz("<tool_call>\n{bozuk json}\n</tool_call>")[2] == 1


class _AtlayanModel(BetikModel):
    """Zorunlu kalite adimini atlamaya calisan model: harness bunu engellemelidir."""

    def sor(self, mesajlar, araclar=None, sema=None):
        if sema is None and "[ASAMA 1" in mesajlar[-1]["content"] or "Onceki yanitinda sorun" in mesajlar[-1]["content"]:
            return ModelYaniti(icerik="Kalite kontrolune gerek yok.")
        return super().sor(mesajlar, araclar, sema)


def test_zorunlu_kalite_adimi_atlanirsa_analiz_guvensiz_kapanir(tmp_path):
    kutu = KayitliKutu()
    senaryo = senaryo_olustur("takvim", kutu)
    gorev = senaryo.gorevler(random.Random(1), 1, ["AKBNK"])[0]
    model = _AtlayanModel(senaryo, gorev, kutu, random.Random(1))
    iz = Orkestrator(model=model, kutu=kutu, iz_dizini=tmp_path).calistir(gorev.soru)
    assert iz["risk_kapisi"]["kapi_durumu"] == "HARD_BLOCK"
    assert iz["nihai_yanit"]["eylem"] == "ANALYSIS_UNSAFE"
    assert iz["kural_ihlalleri"]


def test_ogretmen_akisi_tum_durumlari_sirayla_gecer(tmp_path):
    kutu = KayitliKutu()
    senaryo = senaryo_olustur("sektor", kutu)
    gorev: Gorev = senaryo.gorevler(random.Random(3), 1, ["AKBNK"])[0]
    iz = Orkestrator(model=BetikModel(senaryo, gorev, kutu, random.Random(3)), kutu=kutu, iz_dizini=tmp_path).calistir(gorev.soru)
    gecilen = [d["durum"] for d in iz["durumlar"]]
    assert [DURUM_SIRASI.index(d) for d in gecilen] == sorted(DURUM_SIRASI.index(d) for d in gecilen)
    assert gecilen[0] == "START" and gecilen[-1] == "LOG_AND_CLOSE"
    assert iz["dogrulama"][-1]["gecti"] and not iz["kural_ihlalleri"]
    for alan in ("model", "sicaklik", "seed", "sistem_istemi", "kullanici_istemi", "arac_cagrilari", "nihai_yanit", "zaman"):
        assert alan in iz
    assert all({"arac", "parametreler", "tarih_araligi", "cikti", "zaman"} <= set(c) for c in iz["arac_cagrilari"])
