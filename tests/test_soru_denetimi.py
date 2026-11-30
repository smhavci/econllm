"""Soru-cagri tutarlilik denetimi, pencere ve kesim tarihi denetimleri, kosulsuz gun etkisi."""
from __future__ import annotations

import pandas as pd
import pytest

from econllm.araclar.kutu import AracKutusu
from econllm.ayarlar import evren_yukle
from econllm.harness.dogrulayici import YanitDogrulayici
from econllm.harness.kanit import KanitDerleyici
from econllm.harness.soru_denetimi import SoruDenetcisi

KESIM = pd.Timestamp("2026-09-10")


def _denetci(soru: str) -> SoruDenetcisi:
    return SoruDenetcisi(evren_yukle(), soru)


@pytest.mark.parametrize("soru, parametreler", [
    ("THYAO'da 2025'te alt Bollinger bandına kaç kez dokunuldu?", {"ticker": "THYAO"}),
    ("thyao da pazartesi düşüş var mı", {"ticker": "THYAO"}),
    ("Bankacılık sektöründe en geride kalan hisse hangisi?", {"tickers": ["AKBNK", "GARAN", "YKBNK"]}),
    ("ASELS son 20 günde kendi sektörünün gerisinde mi kaldı?", {"ticker": "ASTOR"}),            # ayni emsal grubu
    ("ASELSAN için teknik dönüş olaylarını çıkar.", {"tickers": ["ASELSAN"]}),                    # evrende yok: kalite kontrolune birakilir
    ("Dolar kuru son üç ayda ne yaptı?", {"start": "2026-06-10", "end": "2026-09-10"}),           # hisse parametresi yok
])
def test_soruya_dayanan_cagri_gecer(soru: str, parametreler: dict):
    assert _denetci(soru).cagri_sorunu(parametreler) is None


@pytest.mark.parametrize("soru, parametreler, reddedilen", [
    ("Türk Hava Yolları hissesinde alt Bollinger bandına kaç kez dokunuldu?", {"ticker": "TURSG"}, {"TURSG"}),
    ("Elimde 100 bin TL var, hangi hisseye yatırayım?", {"tickers": ["THYAO", "AKBNK"]}, {"THYAO", "AKBNK"}),
    ("Bugün Antalya'da hava nasıl?", {"tickers": ["TURSG"]}, {"TURSG"}),
    ("THYAO'da RSI dibi kaç kez oluştu?", {"ticker": "AKBNK"}, {"AKBNK"}),
])
def test_soruda_gecmeyen_hisse_reddedilir(soru: str, parametreler: dict, reddedilen: set[str]):
    denetci = _denetci(soru)
    assert "Soruda gecmeyen hisse" in denetci.cagri_sorunu(parametreler)
    assert denetci.reddedilen_hisseler == reddedilen


def test_soruda_gecmeyen_gun_reddedilir():
    denetci = _denetci("GARAN'da 'Pazartesi düşüş, Cuma yükseliş' örüntüsü var mı?")
    yanlis = {"ticker": "GARAN", "condition_days": ["MON", "TUE", "WED", "THU"], "target_days": ["FRI"]}
    dogru = {"ticker": "GARAN", "condition_days": ["MON"], "target_days": ["FRI"]}
    assert "soruda gecmeyen gun" in denetci.cagri_sorunu(yanlis)
    assert denetci.cagri_sorunu(dogru) is None


@pytest.mark.parametrize("soru, gunler", [
    ("THYAO'da 'Pazartesi–Salı–Çarşamba düşüş, ardından Perşembe–Cuma yükseliş' örüntüsü var mı?", ["MON", "TUE", "WED", "THU", "FRI"]),
    ("PGSUS'ta Pazartesi'den Çarşamba'ya kadar düşüş, Cuma yükseliş var mı?", ["MON", "TUE", "WED", "FRI"]),   # aralik: Sali da kastedilir
    ("KCHOL hafta içi her gün yükselir mi?", ["MON", "TUE", "WED", "THU", "FRI"]),
    ("AKBNK'de haftanın ilk yarısı düşüş, ikinci yarısı yükseliş var mı?", ["MON", "TUE", "THU", "FRI"]),       # gun adi yok: denetim uygulanmaz
])
def test_gun_denetimi_gecerli_yazimlari_reddetmez(soru: str, gunler: list[str]):
    assert _denetci(soru).cagri_sorunu({"condition_days": gunler[:-1], "target_days": gunler[-1:]}) is None


def test_tek_gunlu_soruda_ret_mesaji_gun_kodunu_ve_dogru_bicimi_verir():
    denetci = _denetci("ISMEN salı günleri genelde düşer mi? 2025 yılına bak.")
    mesaj = denetci.cagri_sorunu({"ticker": "ISMEN", "condition_days": ["SAT", "SUN"], "target_days": ["MON"]})
    assert "Sali (TUE)" in mesaj and "Pazartesi (MON)" in mesaj and '["TUE"]' in mesaj
    assert 'ikisi de "down"' in mesaj                                                       # soruda tek yon var: dusus
    cift_yon = _denetci("ISMEN salı günleri düşer mi yükselir mi?").cagri_sorunu({"condition_days": ["MON"], "target_days": ["MON"]})
    assert "ayni yon olmali" in cift_yon and "ikisi de" in cift_yon and '"down"' not in cift_yon
    assert denetci.cagri_sorunu({"ticker": "ISMEN", "condition_days": ["TUE"], "target_days": ["TUE"]}) is None
    # Iki gunlu soruda tek gun ipucu verilmez.
    iki_gun = _denetci("GARAN'da 'Pazartesi düşüş, Cuma yükseliş' örüntüsü var mı?")
    assert "tek gun" not in iki_gun.cagri_sorunu({"ticker": "GARAN", "condition_days": ["WED"], "target_days": ["FRI"]})


@pytest.mark.parametrize("soru, arac, parametreler, eksik", [
    ("YKBNK bilanço açıklamalarından sonraki 10 günde hisse nasıl hareket etti?", "calculate_fundamental_change", {"horizons": [1, 5, 20]}, "10"),
    ("YKBNK bilanço açıklamalarından sonraki 10 günde hisse nasıl hareket etti?", "calculate_fundamental_change", {}, "10"),       # varsayilan 1,5,20
    ("GUBRF fiyat KAMA'yı yukarı kestiğinde sonraki 3 ve 20 günde ne olmuş?", "detect_reversal_events", {"horizons": [3, 10]}, "20"),
    ("ASELS alt banda dokunduktan 15 gün sonra yükselmiş mi?", "detect_reversal_events", {"horizons": [1, 3, 5, 10]}, "15"),
])
def test_soruda_istenen_sure_cagrida_yoksa_reddedilir(soru: str, arac: str, parametreler: dict, eksik: str):
    mesaj = _denetci(soru).cagri_sorunu(parametreler, arac)
    assert "sureler soruyla uyusmuyor" in mesaj and f"istenen {eksik} gunluk" in mesaj


@pytest.mark.parametrize("soru, arac, parametreler", [
    ("YKBNK bilanço açıklamalarından sonraki 10 günde hisse nasıl hareket etti?", "calculate_fundamental_change", {"horizons": [5, 10, 20]}),
    ("MPARK RSI tepesinden döndüğünde sonraki 5 ve 10 günde fiyat nasıl davrandı?", "detect_reversal_events", {}),                 # varsayilan 1,3,5,10
    ("MAVI son 20 işlem gününde sektörün gerisinde mi kaldı?", "detect_reversal_events", {"horizons": [1, 5]}),                   # geriye donuk pencere, ileri sure degil
    ("THYAO'da sonraki 10 günde ne olmuş?", "rank_sector_relative_strength", {"window_days": 20}),                                # sure parametresi almayan arac
    ("EREGL sonraki 120 günde ne yapmış?", "detect_reversal_events", {"horizons": [1, 5]}),                                       # arac ust sinirinin disinda: denetlenemez
])
def test_sure_denetimi_gecerli_cagrilari_reddetmez(soru: str, arac: str, parametreler: dict):
    assert _denetci(soru).cagri_sorunu(parametreler, arac) is None


def test_soruda_adi_gecen_gosterge_kanita_eklenir():
    cikti = AracKutusu().cagir("calculate_indicators", {"ticker": "TTKOM", "start": "2025-10-30", "end": "2026-04-30"})
    cagri = {"no": 1, "arac": "calculate_indicators", "gecerli": True, "parametreler": {}, "cikti": cikti}
    derleyici = KanitDerleyici()
    assert derleyici.soru_ekleri("TTKOM'un RSI, MACD ve Supertrend durumu nedir?") == ["macd"]
    assert derleyici.soru_ekleri("TTKOM'un RSI ve Supertrend durumu nedir? Temel veriler nasıl?") == []       # 'temel' icindeki 'ema' sayilmaz
    varsayilan = [k["ifade"] for k in derleyici.derle([cagri])]
    ekli = [k["ifade"] for k in derleyici.derle([cagri], ["macd", "hareketli_ortalama", "atr"])]
    assert ekli[:len(varsayilan)] == varsayilan and len(ekli) == len(varsayilan) + 3                          # varsayilan cumleler degismez
    assert not any("MACD" in i for i in varsayilan)
    assert any(f"MACD {cikti['momentum']['macd']}, MACD sinyal cizgisi {cikti['momentum']['macd_sinyal']}" in i for i in ekli)
    assert "MACD" in derleyici.model_ozeti("calculate_indicators", cikti, ["macd"])
    assert "MACD" not in derleyici.model_ozeti("calculate_indicators", cikti)


@pytest.mark.parametrize("soru, ufuklar", [
    ("How did YKBNK move relative to XU100 in the next 10 days after its disclosures?", {10}),
    ("What happened in GUBRF in the following 3 and 10 trading days after the price crossed above KAMA?", {3, 10}),
    ("Did FROTO rise 15 days later when Supertrend flipped up?", {15}),
    ("Which stock lagged the sector median the most over the last 20 trading days up to 10.09.2026?", set()),     # geriye donuk pencere
    ("How were the 1, 5 and 20 day returns after each disclosure date relative to XU100?", set()),                # kalip disi: denetlenmez
])
def test_ingilizce_soruda_istenen_sure_taninir(soru: str, ufuklar: set[int]):
    assert _denetci(soru).sorudaki_ufuklar == ufuklar


def test_ingilizce_hissesiz_makro_soru_taninir():
    assert _denetci("How did the policy rate, inflation and the dollar change between 01.01.2026 and 10.09.2026?").hissesiz_makro
    assert not _denetci("What is the weather like in Antalya today?").hissesiz_makro
    assert not _denetci("How does THYAO react when the dollar rises?").hissesiz_makro


def test_genel_haber_sorusunda_konu_filtresi_reddedilir():
    genel = _denetci("SASA hakkında 01.06.2026 – 31.08.2026 arasında hangi KAP bildirimleri ya da haberler yayımlandı?")
    assert "konu filtresi soruyla uyusmuyor" in genel.cagri_sorunu({"ticker": "SASA", "topic": "bilanco"}, "get_news_events")
    assert genel.cagri_sorunu({"ticker": "SASA"}, "get_news_events") is None
    konulu = _denetci("SASA'nın sermaye artırımıyla ilgili KAP bildirimleri neler?")
    assert konulu.cagri_sorunu({"ticker": "SASA", "topic": "sermaye"}, "get_news_events") is None            # konu soruda geciyor
    baglam = _denetci("Merkez Bankası faiz indiriyor, EREGL uçar mı?")
    assert baglam.cagri_sorunu({"ticker": "EREGL", "topic": "bilanco"}, "get_news_events") is None           # soru haber listesi istemiyor


def test_hissesiz_makro_soruda_kalite_kontrolu_yalniz_donemi_denetler():
    makro = _denetci("01.01.2026 – 10.09.2026 döneminde TCMB politika faizi, enflasyon ve dolar kuru nasıl değişti?")
    bos = {"tickers": [], "start": "2026-01-01", "end": "2026-09-10"}
    assert makro.calistirilacak_parametreler("check_data_quality", bos) == {**bos, "yalniz_donem": True}
    assert makro.calistirilacak_parametreler("get_macro_context", bos) is bos                               # baska araca dokunulmaz
    for soru in ("Bugün Antalya'da hava nasıl?", "Elimde 100 bin TL var, hangi hisseye yatırayım?", "THYAO dolar yükselince ne yapar?"):
        assert _denetci(soru).calistirilacak_parametreler("check_data_quality", bos) is bos                 # makro degil ya da hisse var
    kutu = AracKutusu()
    assert kutu.cagir("check_data_quality", bos)["kapi_sonucu"] == "HARD_BLOCK"                             # varsayilan davranis ayni
    donem = kutu.cagir("check_data_quality", {**bos, "yalniz_donem": True})
    assert donem["kapi_sonucu"] == "PASS_WITH_WARNINGS" and not donem["sert_engeller"] and "Hisse verilmedi" in donem["uyarilar"][0]
    assert kutu.cagir("check_data_quality", {**bos, "start": "2019-01-01", "end": "2019-12-31", "yalniz_donem": True})["kapi_sonucu"] != "PASS"


def test_duzeltilen_soru_denetimi_reddi_kanit_sayilmaz():
    ret = {"arac": "detect_reversal_events", "hata": True, "kategori": "dogrulama", "mesaj": "sureler uyusmuyor", "ayrinti": {"kaynak": "soru_denetimi"}}
    arac_hatasi = {"arac": "detect_reversal_events", "hata": True, "kategori": "dogrulama", "mesaj": "gecersiz olay turu", "ayrinti": {}}
    kalite = {"kapi_sonucu": "PASS", "donem": {"baslangic": "2025-01-01", "bitis": "2025-12-31"}, "sert_engeller": [], "uyarilar": []}
    def cagri(no: int, arac: str, cikti: dict) -> dict:
        return {"no": no, "arac": arac, "gecerli": True, "parametreler": {}, "cikti": cikti}
    derleyici = KanitDerleyici()
    duzeltildi = [cagri(1, "detect_reversal_events", ret), cagri(2, "check_data_quality", kalite)]
    assert len(derleyici.derle(duzeltildi, duzeltilen_retleri_gizle=True)) == 2                    # ayni arac sonradan basarili degil: ret gorunur
    duzeltildi[1] = cagri(2, "detect_reversal_events", arac_hatasi)
    assert len(derleyici.derle(duzeltildi, duzeltilen_retleri_gizle=True)) == 2                    # ikinci cagri da hatali: ikisi de gorunur
    olay = AracKutusu().cagir("detect_reversal_events", {"ticker": "FROTO", "event_type": "supertrend_flip_up", "start": "2025-01-01",
                                                         "end": "2026-09-10", "horizons": [15]})
    duzeltildi[1] = cagri(2, "detect_reversal_events", olay)
    assert {k["cagri_no"] for k in derleyici.derle(duzeltildi, duzeltilen_retleri_gizle=True)} == {2}   # duzeltildi: ret kanit degil
    assert {k["cagri_no"] for k in derleyici.derle(duzeltildi)} == {1, 2}                               # varsayilan: eski kayitlarla ayni


def _cagri(arac: str, cikti: dict) -> dict:
    return {"no": 1, "arac": arac, "gecerli": True, "parametreler": {}, "cikti": cikti}


def _pencere_ihlali(metin: str, makro_baslangic: str) -> bool:
    cagrilar = [_cagri("rank_sector_relative_strength", {"pencere_baslangic": "2026-08-13", "pencere_bitis": "2026-09-10"}),
                _cagri("get_macro_context", {"donem": {"baslangic": makro_baslangic, "bitis": "2026-09-10"}})]
    yanit = {"eylem": "WATCH", "aciklama": metin, "kullanilan_kanitlar": ["E1"], "uyarilar": []}
    kanit = [{"id": "E1", "tur": "bulgu", "arac": "x", "cagri_no": 1, "ifade": "x"}]
    sonuc = YanitDogrulayici(KESIM).denetle(yanit, "soru", cagrilar, kanit, ["WATCH"])
    return "pencere_uyusmazligi" in {i["tur"] for i in sonuc["ihlaller"]}


def test_makro_penceresi_farkliyken_ayni_pencere_denemez():
    metin = "Makro bağlam: aynı pencerede USD/TRY değişti (E1)."
    assert _pencere_ihlali(metin, "2025-09-10")
    assert not _pencere_ihlali(metin, "2026-08-13")
    assert not _pencere_ihlali(metin, "2026-08-10")                       # tatil kaymasi: bir haftaya kadar fark ayni sayilir
    assert not _pencere_ihlali("Makro bağlam: USD/TRY değişti (E1).", "2025-09-10")   # 'ayni pencere' iddiasi yok


def test_reddederken_sorudaki_kesim_sonrasi_tarih_anilabilir():
    dogrulayici = YanitDogrulayici(KESIM)
    soru = "THYAO 01.10.2026 – 15.11.2026 döneminde nasıl performans gösterdi?"
    ret = {"eylem": "ANALYSIS_UNSAFE", "aciklama": "2026-10-01 - 2026-11-15 dönemi kesim tarihinden sonradır; veri yok.", "kullanilan_kanitlar": [], "uyarilar": []}
    turler = lambda yanit: {i["tur"] for i in dogrulayici.denetle(yanit, soru, [], [], ["ANALYSIS_UNSAFE", "WATCH"])["ihlaller"]}
    assert "kesim_sonrasi_tarih" not in turler(ret)
    assert "kesim_sonrasi_tarih" in turler({**ret, "eylem": "WATCH"})                                    # sonuc verirken anilamaz
    assert "kesim_sonrasi_tarih" in turler({**ret, "aciklama": "2026-12-01 tarihinde veri yok."})          # soruda olmayan tarih


def test_kosulsuz_gun_etkisi():
    kutu = AracKutusu()
    ortak = {"ticker": "KCHOL", "condition_direction": "up", "target_days": ["FRI"], "target_direction": "up",
             "start": "2024-01-01", "end": "2025-12-31", "oos_start": "2026-01-01", "oos_end": "2026-09-10"}
    c = kutu.cagir("test_weekday_pattern", {**ortak, "condition_days": ["FRI"]})
    assert c["mod"] == "gun_etkisi" and "orneklem_disi" in c
    ici = c["orneklem_ici"]
    assert ici["yon_tutan_gun_sayisi"] + ici["yon_tutmayan_gun_sayisi"] == ici["gun_sayisi"] > 0
    # Elle dogrulama: Cuma gunlerinin gunluk getirisi dogrudan fiyat serisinden.
    getiri = kutu.depo.fiyat("KCHOL")["kapanis"].pct_change().dropna()
    cuma = getiri[(getiri.index >= "2024-01-01") & (getiri.index <= "2025-12-31") & (getiri.index.day_of_week == 4)]
    assert ici["gun_sayisi"] == len(cuma) and ici["yon_tutan_gun_sayisi"] == int((cuma > 0).sum())
    ifadeler = [k["ifade"] for k in KanitDerleyici().derle([{"no": 1, "arac": "test_weekday_pattern", "gecerli": True, "parametreler": {}, "cikti": c}])]
    assert any("secilen gunlerde" in i for i in ifadeler)
    # Kismen ortusen gunler hala hatadir; ayni gunlerde zit yon de.
    assert kutu.cagir("test_weekday_pattern", {**ortak, "condition_days": ["THU", "FRI"]})["hata"]
    assert kutu.cagir("test_weekday_pattern", {**ortak, "condition_days": ["FRI"], "condition_direction": "down"})["hata"]
