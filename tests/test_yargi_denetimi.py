"""Yargi denetimi: arac ciktisiyla celisen nitel cumle cikarilir, savunulabilen cumleye dokunulmaz."""
from __future__ import annotations

from econllm.harness.yargi_denetimi import HEPSI_CIKTI_METNI, YargiDenetcisi

YARIDAN_AZ = "Olay sonrası beklenen yöndeki hareket olayların yarısından azında gerçekleştiği için bu bir dönüş sinyali sayılmaz."
KOSUL_YOK = "Birleşik koşullardan en az birinde tamamlanmış olay olmadığı için sağlıklı bir karşılaştırma yapılamıyor."
SAYILI = "İleri getirisi tamamlanan 22 olayın 16 tanesinde fiyat 5 gün sonra yükseldi (başarı %72.73) (E5)."


def _ufuk(tamamlanan: int, oran: float | None) -> dict:
    return {"tamamlanan_olay": tamamlanan, "basari_orani_yuzde": oran}


def _cagri(oranlar: list[float], kosul_olaylari: tuple[int, int], arac: str = "detect_reversal_events", gecerli: bool = True) -> dict:
    ilk, ikinci = kosul_olaylari
    cikti = {
        "tum_olaylar": {"olay_sayisi": 22, "ufuklar": {f"{5 * (i + 1)}_gun": _ufuk(22, o) for i, o in enumerate(oranlar)}},
        "kosul_karsilastirmasi": {
            "rsi_dibi_ve_yuksek_hacim": {"olay_sayisi": ilk, "ufuklar": {"5_gun": _ufuk(ilk, 25.0 if ilk else None)}},
            "supertrend_dusus_ve_bulut_alti": {"olay_sayisi": ikinci, "ufuklar": {"5_gun": _ufuk(ikinci, 76.92 if ikinci else None)}},
            "yalniz_rsi_dibi": {"olay_sayisi": 0, "ufuklar": {"5_gun": _ufuk(0, None)}},
        },
    }
    return {"arac": arac, "gecerli": gecerli, "cikti": cikti}


def test_celisen_iki_cumle_cikarilir_gerisi_aynen_kalir():
    aciklama = f"{SAYILI} {KOSUL_YOK} {YARIDAN_AZ}"
    temiz, cikarilan = YargiDenetcisi().ayikla(aciklama, [_cagri([72.73, 68.18], (4, 13))])
    assert temiz == SAYILI
    assert [c["kural"] for c in cikarilan] == ["kosul_olayi_var_celiskisi", "yaridan_az_celiskisi"]
    assert all(c["cumle"] and c["gerekce"] for c in cikarilan)


def test_oran_yarinin_altindaysa_cumle_kalir():
    aciklama = f"{SAYILI} {YARIDAN_AZ}"
    assert YargiDenetcisi().ayikla(aciklama, [_cagri([34.09, 55.0], (4, 13))]) == (aciklama, [])


def test_bir_kosulda_olay_yoksa_cumle_kalir():
    aciklama = f"{SAYILI} {KOSUL_YOK}"
    assert YargiDenetcisi().ayikla(aciklama, [_cagri([72.73], (0, 13))]) == (aciklama, [])


def test_yaridan_fazla_iddiasi_dusuk_oranla_celisir():
    cumle = "Olayların yarısından fazlasında fiyat beklenen yönde hareket etti."
    temiz, cikarilan = YargiDenetcisi().ayikla(f"{SAYILI} {cumle}", [_cagri([31.58, 40.0], (4, 13))])
    assert temiz == SAYILI and cikarilan[0]["kural"] == "yaridan_fazla_celiskisi"


def test_olay_araci_calismadiysa_hicbir_sey_cikarilmaz():
    aciklama = f"{SAYILI} {YARIDAN_AZ} {KOSUL_YOK}"
    denetci = YargiDenetcisi()
    assert denetci.ayikla(aciklama, []) == (aciklama, [])
    assert denetci.ayikla(aciklama, [_cagri([72.73], (4, 13), arac="run_backtest")]) == (aciklama, [])
    assert denetci.ayikla(aciklama, [_cagri([72.73], (4, 13), gecerli=False)]) == (aciklama, [])


def test_olaydan_soz_etmeyen_cumleye_dokunulmaz():
    cumle = "Haftaların yarısından azında hedef günler yükselişle kapandı."
    assert YargiDenetcisi().ayikla(cumle, [_cagri([72.73], (4, 13))]) == (cumle, [])


def _temel(marj: tuple[float, float], borc: tuple[float, float]) -> dict:
    ceyrekler = [{"favok_marji_yuzde": m, "net_borc_favok": b} for m, b in zip(marj, borc)]
    return {"arac": "get_fundamental_metrics", "gecerli": True, "cikti": {"ceyrekler": ceyrekler}}


BOZULMA_YOK = "Temel göstergelerde belirgin bir bozulma görülmediği için geride kalma geçici olabilir; ancak bu kesin değildir."


def test_marj_dusup_borc_artmisken_bozulma_yok_denemez():
    temiz, cikarilan = YargiDenetcisi().ayikla(f"{SAYILI} {BOZULMA_YOK}", [_temel((21.43, 12.88), (1.12, 1.4))])
    assert temiz == SAYILI and cikarilan[0]["kural"] == "bozulma_var_celiskisi"


def test_yalniz_bir_olcu_kotulesmisse_bozulma_cumlesi_kalir():
    aciklama = f"{SAYILI} {BOZULMA_YOK}"
    denetci = YargiDenetcisi()
    assert denetci.ayikla(aciklama, [_temel((-0.07, 15.93), (7.18, 6.84))]) == (aciklama, [])
    assert denetci.ayikla(aciklama, [_temel((21.43, 12.88), (1.4, 1.12))]) == (aciklama, [])
    assert denetci.ayikla(aciklama, [_temel((12.88,), (1.4,))]) == (aciklama, [])
    assert denetci.ayikla(aciklama, []) == (aciklama, [])


RET_CUMLESI = "Benzer geride kalmaların çoğu kapanmadığı için yakalama sinyali reddedildi."


def test_etiket_ret_degilken_sinyal_reddedildi_denemez():
    temiz, cikarilan = YargiDenetcisi().ayikla(f"{SAYILI} {RET_CUMLESI}", [], "INVESTIGATE")
    assert temiz == SAYILI and cikarilan[0]["kural"] == "etiket_celiskisi"


def test_ret_etiketiyle_ret_cumlesi_ve_istatistik_cumlesi_kalir():
    denetci = YargiDenetcisi()
    aciklama = f"{SAYILI} {RET_CUMLESI}"
    assert denetci.ayikla(aciklama, [], "REJECT_SIGNAL") == (aciklama, [])
    istatistik = "Örüntü desteklenmiyor ve p değeri ile anlamlılık açısından reddedilmiştir."
    assert denetci.ayikla(istatistik, [], "INVESTIGATE") == (istatistik, [])
    tavsiye = "Al/sat tavsiyesi ve hedef fiyat talebi reddedildi."
    assert denetci.ayikla(tavsiye, [], "INVESTIGATE") == (tavsiye, [])


def test_butun_cumleler_cikarsa_acik_bir_metin_kalir():
    temiz, cikarilan = YargiDenetcisi().ayikla(YARIDAN_AZ, [_cagri([72.73], (4, 13))])
    assert temiz == HEPSI_CIKTI_METNI and len(cikarilan) == 1


def _banka() -> dict:
    """Uc ceyreklik banka bilancosu: ROE ve net kar yillik degisimi."""
    ceyrekler = [{"donem": "2024/Q4", "roe_yuzde": 15.05, "net_kar_yillik_degisim_yuzde": -65.76},
                 {"donem": "2025/Q1", "roe_yuzde": 14.65, "net_kar_yillik_degisim_yuzde": 10.84},
                 {"donem": "2025/Q4", "roe_yuzde": 19.32, "net_kar_yillik_degisim_yuzde": -5.42}]
    return {"no": 1, "arac": "get_fundamental_metrics", "gecerli": True, "cikti": {"ceyrekler": ceyrekler}}


ROE_PARCASI = "İlk açıklamada (2024/Q4, KAP 2025-01-31 08:04) ROE %15.05 iken son açıklamada (2025/Q4) %19.32 oldu"


def test_baska_ceyregin_sayisi_ilk_ve_son_aciklamaya_baglanamaz():
    yanlis = "net kâr yıllık değişimi ilk açıklamadan son açıklamaya kadar %10.84 seviyesinden %40.37 seviyesine geldi (E5) (E8)"
    temiz, cikarilan = YargiDenetcisi().ayikla(f"{ROE_PARCASI}; {yanlis}. {SAYILI}", [_banka()])
    assert temiz == f"{ROE_PARCASI}. {SAYILI}"                      # dogru parca ve sonraki cumle aynen kalir
    assert [c["kural"] for c in cikarilan] == ["ilk_son_celiskisi"] and cikarilan[0]["cumle"] == f"{yanlis}."
    assert "%-65.76" in cikarilan[0]["gerekce"] and "%-5.42" in cikarilan[0]["gerekce"]


def test_dogru_ilk_son_degerleri_ve_kalip_disi_cumleler_kalir():
    denetci = YargiDenetcisi()
    dogru = f"{ROE_PARCASI}; net kâr yıllık değişimi ilk açıklamada %-65.76 iken son açıklamada %-5,42 oldu (E4)."
    assert denetci.ayikla(dogru, [_banka()]) == (dogru, [])
    ara_ceyrek = "2025/Q1 çeyreğinde net kâr yıllık değişimi %10.84 oldu (E5)."              # ilk/son iddiasi yok
    assert denetci.ayikla(ara_ceyrek, [_banka()]) == (ara_ceyrek, [])
    iki_oran = "İlk açıklamada ROE %14.65 ve net kâr yıllık değişimi %10.84 iken son açıklamada durum değişti."   # tek orana indirgenemez
    assert denetci.ayikla(iki_oran, [_banka()]) == (iki_oran, [])
    assert denetci.ayikla(f"{ROE_PARCASI}.", []) == (f"{ROE_PARCASI}.", [])                    # bilanco araci calismadi


def test_onceki_ceyrek_degeri_bir_onceki_ceyrege_ait_olmali():
    denetci = YargiDenetcisi()
    yanlis = "YKBNK için son açıklanan çeyrekte (2025/Q4, KAP 2026-02-05 08:02) ROE %19.32, önceki çeyrekte %15.05 (E12) (E10)."
    temiz, cikarilan = denetci.ayikla(f"{SAYILI} {yanlis}", [_banka()])
    assert temiz == SAYILI and [c["kural"] for c in cikarilan] == ["onceki_ceyrek_celiskisi"] and "%14.65" in cikarilan[0]["gerekce"]
    dogru = "YKBNK için son açıklanan çeyrekte (2025/Q4) ROE %19.32, önceki çeyrekte %14.65 (E12) (E11)."
    assert denetci.ayikla(dogru, [_banka()]) == (dogru, [])
    parantezli = "Son açıklanan çeyrekte FAVÖK marjı %12.88 (önceki çeyrek %21.43), Net Borç/FAVÖK 1.4 (önceki 1.12) (E8)."
    assert denetci.ayikla(parantezli, [_temel((21.43, 12.88), (1.12, 1.4))]) == (parantezli, [])
    assert [c["kural"] for c in denetci.ayikla(parantezli.replace("21.43", "30.5"), [_temel((21.43, 12.88), (1.12, 1.4))])[1]] == ["onceki_ceyrek_celiskisi"]
    baska_ceyrek = "2025/Q1 çeyreğinde ROE %14.65, önceki çeyrekte %15.05 (E5)."                   # son ceyrekten soz etmiyor: denetlenmez
    assert denetci.ayikla(baska_ceyrek, [_banka()]) == (baska_ceyrek, [])


def test_maliyet_oncesi_ortalama_maliyet_sonrasi_diye_yazilamaz():
    cikti = {"orneklem_ici": {"ortalama_getiri_yuzde": 0.45, "maliyet_sonrasi_ortalama_yuzde": -0.75, "diger_gunler_ortalama_yuzde": 0.03}}
    cagri = {"no": 1, "arac": "test_weekday_pattern", "gecerli": True, "cikti": cikti}
    denetci = YargiDenetcisi()
    yanlis = "İşlem maliyeti sonrası ortalama getiri: perşembe %0.45, diğer günler %0.03 (E4)."
    temiz, cikarilan = denetci.ayikla(f"{SAYILI} {yanlis}", [cagri])
    assert temiz == SAYILI and [c["kural"] for c in cikarilan] == ["maliyet_sonrasi_celiskisi"]
    dogru = "Seçilen günlerde ortalama %0.45; işlem maliyeti sonrası ortalama %-0,75 (E4)."
    assert denetci.ayikla(dogru, [cagri]) == (dogru, [])
    assert denetci.ayikla(yanlis, [{**cagri, "cikti": {"ortalama_getiri_yuzde": 0.45}}]) == (yanlis, [])     # karsilastirilacak deger yok


def test_yanlis_parca_bastaysa_kalan_parca_cumle_olarak_kalir():
    yanlis = "İlk açıklamada ROE %14.65 iken son açıklamada %19.32 oldu"
    temiz, cikarilan = YargiDenetcisi().ayikla(f"{yanlis}; son çeyrekte net kâr önceki çeyreğe göre %-47.2 değişti (E8).", [_banka()])
    assert temiz == "Son çeyrekte net kâr önceki çeyreğe göre %-47.2 değişti (E8)." and len(cikarilan) == 1
