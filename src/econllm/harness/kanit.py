"""Kanit derleyici: arac ciktilarini numarali, kisa ve dogrulanabilir kanit cumlelerine cevirir.

Her kanit cumlesindeki sayi dogrudan arac ciktisindan alinir; model yalnizca bu kanitlara atif yapabilir.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Sequence

from econllm.ayarlar import Evren

Cikti = dict[str, Any]


def _y(deger: Any, birim: str = "%") -> str:
    """Sayiyi metne cevirir; yoksa 'yok' yazar."""
    if deger is None:
        return "yok"
    return f"{birim}{deger}" if birim == "%" else f"{deger}{birim}"


def _kalite(c: Cikti) -> list[str]:
    satirlar = [f"Veri kalite kapisi sonucu {c['kapi_sonucu']} ({c['donem']['baslangic']} - {c['donem']['bitis']}); "
                f"sert engel sayisi {len(c['sert_engeller'])}, uyari sayisi {len(c['uyarilar'])}."]
    satirlar += [f"Sert engel: {s}" for s in c["sert_engeller"]]
    return satirlar


def _gecmis(c: Cikti) -> list[str]:
    ad = c.get("hisse") or c.get("endeks")
    return [f"{ad} {c['ilk_gun']} - {c['son_gun']} ({c['islem_gunu_sayisi']} islem gunu): donem getirisi "
            f"{_y(c['donem_getirisi_yuzde'])}, son kapanis {c['son_kapanis']}, gunluk oynaklik {_y(c['gunluk_oynaklik_yuzde'])}."]


def _gosterge(c: Cikti) -> list[str]:
    t, m, o, d = c["trend"], c["momentum"], c["oynaklik"], c["trend_durumu"]
    kama = {True: "ustunde", False: "altinda", None: "hesaplanamadi"}[t["kapanis_kama_ustunde"]]
    g = c["donem_icinde_gun_sayilari"]
    return [
        f"{c['hisse']} {c['gosterge_tarihi']} gostergeleri: kapanis {c['kapanis']}, RSI14 {m['rsi14']}, Supertrend {d['supertrend']}, "
        f"Ichimoku {d['ichimoku']}, kapanis KAMA'nin {kama}, KAMA 5 gunluk egimi {_y(t['kama_egim_5gun_yuzde'])}.",
        f"{c['hisse']} Bollinger bantlari ({c['gosterge_tarihi']}): alt {o['bollinger_alt']}, orta {o['bollinger_orta']}, ust {o['bollinger_ust']}; "
        f"donemde alt banda dokunulan gun {g['alt_banda_dokunulan_gun']}, ust banda dokunulan gun {g['ust_banda_dokunulan_gun']}.",
    ]


def _destek(c: Cikti) -> list[str]:
    def bolge(ad: str, liste: list[Cikti]) -> str:
        if not liste:
            return f"{ad} bolgesi bulunamadi"
        b = liste[0]
        return f"en cok dokunulan {ad} {b['seviye']} ({b['dokunus_sayisi']} dokunus, son {b['son_dokunus']})"
    return [f"{c['hisse']} (son kapanis {c['son_kapanis']}): {bolge('destek', c['destek_bolgeleri'])}; {bolge('direnc', c['direnc_bolgeleri'])}."]


def _sektor(c: Cikti) -> list[str]:
    g, l = c["en_geride_kalan"], c["lider"]
    siralama = "; ".join(f"{s['hisse']} {_y(s['getiri_yuzde'])} (fark {s['medyana_fark_puan']} puan)" for s in c["siralama_en_zayiftan_en_gucluye"])
    return [
        f"{c['sektor']} ({', '.join(c['hisseler'])}) son {c['pencere_gun']} islem gunu ({c['pencere_baslangic']} - {c['pencere_bitis']}): "
        f"sektor medyan getirisi {_y(c['sektor_medyan_getiri_yuzde'])}.",
        f"En geride kalan {g['hisse']}: getiri {_y(g['getiri_yuzde'])}, sektor medyanina fark {g['medyana_fark_puan']} puan. "
        f"Lider {l['hisse']}: getiri {_y(l['getiri_yuzde'])}, fark {l['medyana_fark_puan']} puan.",
        f"Siralama (zayiftan gucluye): {siralama}.",
    ]


def _oruntu_donemi(ad: str, d: Cikti) -> list[str]:
    k, u = d["kosul_sonrasi_hedef"], d["kosulsuz_hedef"]
    return [
        f"{ad} ({d['donem']['baslangic']} - {d['donem']['bitis']}): {d['tam_hafta_sayisi']} tam haftada kosul {d['kosul_gerceklesme_sayisi']} kez "
        f"gerceklesti; hedef {k['isabet_sayisi']} kez tuttu, {k['isabetsiz_sayisi']} kez tutmadi (isabet {_y(k['isabet_orani_yuzde'])}).",
        f"{ad} kosul sonrasi hedef getirisi: ortalama {_y(k['ortalama_getiri_yuzde'])}, medyan {_y(k['medyan_getiri_yuzde'])}, "
        f"islem maliyeti sonrasi ortalama {_y(k['maliyet_sonrasi_ortalama_yuzde'])}. Kosulsuz (tum haftalar): ortalama "
        f"{_y(u['ortalama_getiri_yuzde'])}, medyan {_y(u['medyan_getiri_yuzde'])}, hedef yonunde oran {_y(u['hedef_yonunde_oran_yuzde'])}.",
        f"{ad} anlamlilik: t istatistigi {d['t_istatistigi']}, p degeri {d['p_degeri']}; degerlendirme: {d['degerlendirme']}.",
    ]


def _gun_etkisi_donemi(ad: str, d: Cikti) -> list[str]:
    return [
        f"{ad} ({d['donem']['baslangic']} - {d['donem']['bitis']}): secilen gunlerde {d['gun_sayisi']} islem gunu var; getiri "
        f"{d['yon_tutan_gun_sayisi']} gun beklenen yonde, {d['yon_tutmayan_gun_sayisi']} gun degil (isabet {_y(d['isabet_orani_yuzde'])}).",
        f"{ad} secilen gunlerin gunluk getirisi: ortalama {_y(d['ortalama_getiri_yuzde'])}, medyan {_y(d['medyan_getiri_yuzde'])}, "
        f"islem maliyeti sonrasi ortalama {_y(d['maliyet_sonrasi_ortalama_yuzde'])}. Diger gunler ({d['diger_gun_sayisi']} gun): "
        f"ortalama {_y(d['diger_gunler_ortalama_yuzde'])}.",
        f"{ad} anlamlilik: t istatistigi {d['t_istatistigi']}, p degeri {d['p_degeri']}; degerlendirme: {d['degerlendirme']}.",
    ]


def _oruntu(c: Cikti) -> list[str]:
    donem = _gun_etkisi_donemi if c.get("mod") == "gun_etkisi" else _oruntu_donemi
    satirlar = [f"{c['hisse']} oruntu testi: {c['oruntu']}; gidis-donus islem maliyeti {_y(c['gidis_donus_maliyet_yuzde'])}."]
    satirlar += donem("Orneklem ici", c["orneklem_ici"])
    if "orneklem_disi" in c:
        satirlar += donem("Orneklem disi", c["orneklem_disi"])
    satirlar.append(f"Oruntu kararliligi: {c['kararlilik']}.")
    return satirlar


def _ufuk_satiri(ufuklar: Cikti) -> str:
    return "; ".join(
        f"{ad.replace('_gun', ' gun')}: {u['tamamlanan_olay']} olayda {u['basarili']} basarili, {u['basarisiz']} basarisiz "
        f"(basari {_y(u['basari_orani_yuzde'])}), ortalama getiri {_y(u['ortalama_getiri_yuzde'])}, medyan {_y(u['medyan_getiri_yuzde'])}"
        for ad, u in ufuklar.items()
    )


def _olay(c: Cikti) -> list[str]:
    tum = c["tum_olaylar"]
    satirlar = [f"{c['hisse']} {c['olay_turu']} ({c['donem']['baslangic']} - {c['donem']['bitis']}): {tum['olay_sayisi']} olay "
                f"(kosulun saglandigi gun sayisi {c['kosulun_saglandigi_gun_sayisi']}; {c['olay_sayma_kurali']}) Beklenen yon: {c['beklenen_yon']}."]
    if tum.get("ufuklar"):
        satirlar.append(f"Tum olaylar - {_ufuk_satiri(tum['ufuklar'])}.")
    for blok in c["kosul_karsilastirmasi"].values():
        if blok["olay_sayisi"] == 0:
            satirlar.append(f"Kosul '{blok['kosul']}': bu kosulu saglayan olay yok (0 olay).")
        else:
            satirlar.append(f"Kosul '{blok['kosul']}' ({blok['olay_sayisi']} olay) - {_ufuk_satiri(blok['ufuklar'])}.")
    rejim = [f"{ad}: {b['olay_sayisi']} olay" + (f" ({_ufuk_satiri(b['ufuklar'])})" if b.get("ufuklar") else "")
             for ad, b in c["piyasa_rejimi"].items()]
    satirlar.append("Piyasa rejimine gore - " + " | ".join(rejim) + ".")
    if c["istatistik_disi_olaylar"]:
        ozet = ", ".join(f"{e['olay_tarihi']} (tamamlanmayan ufuklar: {e['tamamlanmayan_ufuklar_gun']} gun)" for e in c["istatistik_disi_olaylar"])
        satirlar.append(f"Ileri getirisi tamamlanmadigi icin istatistige katilmayan olaylar: {ozet}.")
    else:
        satirlar.append("Tum olaylarin ileri getirisi tamamlandi; istatistik disi olay yok.")
    return satirlar


def _temel(c: Cikti) -> list[str]:
    satirlar = [f"{c['hisse']} icin {c['aciklama_araligi']['baslangic']} - {c['aciklama_araligi']['bitis']} araliginda KAP'ta "
                f"{c['aciklanan_ceyrek_sayisi']} ceyreklik bilanco aciklandi."]
    for q in c["ceyrekler"]:
        if "favok_marji_yuzde" in q:
            satirlar.append(f"{q['donem']} (KAP aciklama {q['kap_aciklama_zamani']}): FAVOK marji {_y(q['favok_marji_yuzde'])}, Net Borc/FAVOK "
                            f"{q['net_borc_favok']}, net kar marji {_y(q['net_kar_marji_yuzde'])}, ROE {_y(q['roe_yuzde'])}.")
        else:
            satirlar.append(f"{q['donem']} (KAP aciklama {q['kap_aciklama_zamani']}): net kar {q['net_kar_mn_tl']} mn TL, ROE {_y(q['roe_yuzde'])}, "
                            f"net kar yillik degisim {_y(q['net_kar_yillik_degisim_yuzde'])}.")
    return satirlar


def _tepki(t: Cikti) -> str:
    parcalar = []
    for ad, u in t.items():
        if ad == "baz_kapanis_tarihi":
            continue
        if u.get("durum") == "eksik_veri":
            parcalar.append(f"{ad.replace('_gun', ' gun')}: EKSIK VERI (pencere tamamlanmadi)")
        else:
            parcalar.append(f"{ad.replace('_gun', ' gun')}: getiri {_y(u['getiri_yuzde'])}, XU100'e gore {u['xu100e_gore_anormal_puan']} puan, "
                            f"sektore gore {u['sektore_gore_anormal_puan']} puan")
    return "; ".join(parcalar)


def _temel_degisim(c: Cikti) -> list[str]:
    satirlar = []
    for a in c["aciklamalar"]:
        if "favok_marji_yuzde" in a:
            bas = (f"{a['donem']} (KAP {a['kap_aciklama_zamani']}, sinif: {a['sinif']}): FAVOK marji {_y(a['favok_marji_yuzde'])} "
                   f"(onceki ceyrege gore {a['favok_marji_ceyreklik_degisim_puan']} puan), Net Borc/FAVOK {a['net_borc_favok']} "
                   f"(degisim {a['net_borc_favok_ceyreklik_degisim']})")
        else:
            bas = (f"{a['donem']} (KAP {a['kap_aciklama_zamani']}, sinif: {a['sinif']}): ROE {_y(a['roe_yuzde'])} "
                   f"(degisim {a['roe_ceyreklik_degisim_puan']} puan), net kar ceyreklik degisim {_y(a['net_kar_ceyreklik_degisim_yuzde'])}")
        satirlar.append(f"{bas}. Aciklama sonrasi - {_tepki(a['fiyat_tepkisi'])}.")
    for sinif, b in c["sinif_karsilastirmasi"].items():
        ufuklar = "; ".join(f"{ad.replace('_gun', ' gun')}: XU100'e gore ortalama {u['ortalama_xu100e_gore_anormal_puan']} puan, sektore gore "
                            f"{u['ortalama_sektore_gore_anormal_puan']} puan ({u['tamamlanan']} aciklama)" for ad, u in b.items() if ad != "aciklama_sayisi")
        satirlar.append(f"'{sinif}' sinifi ({b['aciklama_sayisi']} aciklama) ortalama anormal getiri - {ufuklar}.")
    if c["eksik_veri"]:
        ozet = ", ".join(f"{e['donem']} (aciklama {e['kap_aciklama_zamani']}; tamamlanmayan: {e['tamamlanmayan_ufuklar_gun']} gun)" for e in c["eksik_veri"])
        satirlar.append(f"Eksik veri (getiri penceresi kesim tarihinde tamamlanmadi): {ozet}.")
    else:
        satirlar.append("Tum aciklamalarin getiri pencereleri kesim tarihine kadar tamamlandi; eksik pencere yok.")
    return satirlar


def _makro(c: Cikti) -> list[str]:
    satirlar = []
    for ad, anahtar in (("USD/TRY", "usd_try"), ("EUR/TRY", "eur_try")):
        k = c[anahtar]
        if k.get("durum") != "veri_yok":
            satirlar.append(f"{ad} {k['donem_basi_tarihi']} - {k['donem_sonu_tarihi']}: {k['donem_basi']} -> {k['donem_sonu']} "
                            f"(donem degisimi {_y(k['donem_degisimi_yuzde'])}; son 20 gun {_y(k['son_20_gun_degisimi_yuzde'])}).")
    f = c["tcmb_politika_faizi"]
    if f.get("durum") != "veri_yok":
        satirlar.append(f"TCMB politika faizi: donem basi {_y(f['donem_basi_yuzde'])}, donem sonu {_y(f['donem_sonu_yuzde'])}; donemde "
                        f"{f['donem_ici_degisiklik_sayisi']} degisiklik, sonuncusu {f['son_degisiklik_tarihi']}.")
    t = c["tufe"]
    if t.get("durum") != "veri_yok":
        satirlar.append(f"TUFE (TUIK) son aciklanan ay {t['son_aciklanan_ay']} (yayin {t['yayin_tarihi']}): yillik {_y(t['yillik_enflasyon_yuzde'])}, "
                        f"aylik {_y(t['aylik_enflasyon_yuzde'])}.")
    fed = c["fed_faiz_araligi"]
    if fed.get("durum") != "veri_yok":
        satirlar.append(f"Fed faiz araligi donem sonu {fed['donem_sonu_aralik_yuzde']} (yuzde); donemde {fed['donem_ici_degisiklik_sayisi']} "
                        f"degisiklik, sonuncusu {fed['son_degisiklik_tarihi']}.")
    i = c.get("kur_hisse_iliskisi")
    if i and i.get("durum") != "veri_yok":
        a, b, g = i["kurun_yukseldigi_haftalar"], i["kurun_yukselmedigi_haftalar"], i["kurun_en_cok_yukseldigi_haftalar_ust_ceyrek"]
        satirlar.append(f"{i['kur']} - {i['hisse']} tarihsel iliski ({i['hafta_sayisi']} hafta): haftalik korelasyon {i['haftalik_korelasyon']}, "
                        f"gunluk korelasyon {i['gunluk_korelasyon']}.")
        satirlar.append(f"Kurun yukseldigi {a['hafta_sayisi']} haftada {i['hisse']} {a['hissenin_yukseldigi_hafta']} kez yukseldi, "
                        f"{a['hissenin_dustugu_hafta']} kez dustu (yukselme orani {_y(a['hissenin_yukselme_orani_yuzde'])}; ortalama haftalik getiri "
                        f"{_y(a['hisse_ortalama_getiri_yuzde'])}).")
        if b.get("hafta_sayisi"):
            satirlar.append(f"Kurun yukselmedigi {b['hafta_sayisi']} haftada {i['hisse']} yukselme orani {_y(b['hissenin_yukselme_orani_yuzde'])}, "
                            f"ortalama haftalik getiri {_y(b['hisse_ortalama_getiri_yuzde'])}.")
        if g.get("hafta_sayisi"):
            satirlar.append(f"Kurun en cok yukseldigi {g['hafta_sayisi']} haftada (haftalik kur artisi en az {_y(g['esik_haftalik_kur_degisimi_yuzde'])}) "
                            f"{i['hisse']} yukselme orani {_y(g['hissenin_yukselme_orani_yuzde'])}, ortalama haftalik getiri {_y(g['hisse_ortalama_getiri_yuzde'])}.")
    return satirlar


def _haber(c: Cikti) -> list[str]:
    satirlar = [f"Haber/bildirim olaylari ({c['donem']['baslangic']} - {c['donem']['bitis']}): {c['olay_sayisi']} olay bulundu."]
    satirlar += [f"{o['yayin_zamani']} [{o.get('kaynak', 'kaynak yok')}] {o.get('baslik', '')}" for o in c["olaylar"][-5:]]
    return satirlar


def _konusma(c: Cikti) -> list[str]:
    if "kaynaklar" in c:
        return [f"Konusma kaynagi sayisi: {c['kaynak_sayisi']}."]
    return [f"Konusma kaynagi {c.get('source_id')} ({c.get('kanal')}, yayin {c.get('yayin_zamani')}): konular {c.get('konular')}; "
            "uzman gorusu dogrulanmis gercek degildir."]


def _performans(ad: str, p: Cikti) -> str:
    if not p.get("islem_sayisi"):
        return f"{ad.replace('_gun', ' gun')}: tamamlanmis islem yok"
    return (f"{ad.replace('_gun', ' gun')} elde tutma: {p['islem_sayisi']} islem, ortalama net getiri {_y(p['ortalama_net_getiri_yuzde'])}, "
            f"kazanma orani {_y(p['kazanma_orani_yuzde'])}, bilesik net getiri {_y(p['bilesik_net_getiri_yuzde'])}, azami dusus "
            f"{_y(p['azami_dusus_yuzde'])}, Sharpe {p['sharpe']}, XU100'e fark {p['xu100_farki_puan']} puan")


def _backtest(c: Cikti) -> list[str]:
    satirlar = []
    if c["strateji"] == "sector_laggard_catch_up":
        satirlar.append(f"Gecmis testi ({c['test_donemi']['baslangic']} - {c['test_donemi']['bitis']}), emsaller {', '.join(c['emsaller'])}: "
                        f"esik {c['geride_kalma_esigi_puan']} puan ile {c['olay_sayisi']} geride kalma olayi (odak hisse: {c['odak_hisse']}).")
        for ad, y in c["yakalama_sonuclari"].items():
            satirlar.append(f"{ad.replace('_gun', ' gun')} icinde: {y['tamamlanan_olay']} olayin {y['farki_kapatan_olay']} tanesinde fark kapandi "
                            f"(isabet {_y(y['isabet_orani_yuzde'])}); yanlis pozitif {y['yanlis_pozitif_geride_kalmaya_devam']} "
                            f"({_y(y['yanlis_pozitif_orani_yuzde'])}); medyan goreli getiri {y['medyan_goreli_getiri_puan']} puan.")
    elif c["strateji"] == "technical_event":
        satirlar.append(f"Gecmis testi ({c['test_donemi']['baslangic']} - {c['test_donemi']['bitis']}) {c['hisse']} {c['olay_turu']}: {c['sinyal_sayisi']} sinyal.")
    else:
        p = c["strateji_performansi"]
        k = p["kosul_sonrasi_hedef"]
        return [f"Gecmis testi {c['hisse']} oruntu ({c['oruntu']}): {c['sinyal_sayisi']} sinyal, isabet {_y(k['isabet_orani_yuzde'])}, "
                f"maliyet sonrasi ortalama {_y(k['maliyet_sonrasi_ortalama_yuzde'])}, degerlendirme {p['degerlendirme']}."]
    satirlar += [f"Strateji performansi (maliyet dahil) - {_performans(ad, p)}." for ad, p in c["strateji_performansi"].items()]
    k = c["karsilastirma"]
    satirlar.append(f"Karsilastirma: ayni donemde XU100 al-tut {_y(k['xu100_al_tut_getiri_yuzde'])}; hisse al-tut {k['al_tut_getiri_yuzde']} (yuzde).")
    return satirlar


def _macd_eki(c: Cikti) -> str:
    m = c["momentum"]
    if m["macd"] is None or m["macd_sinyal"] is None:
        return f"{c['hisse']} {c['gosterge_tarihi']} MACD hesaplanamadi (yeterli gecmis veri yok)."
    konum = "ustunde" if m["macd"] > m["macd_sinyal"] else "altinda" if m["macd"] < m["macd_sinyal"] else "ile ayni seviyede"
    return (f"{c['hisse']} {c['gosterge_tarihi']} MACD {m['macd']}, MACD sinyal cizgisi {m['macd_sinyal']}; MACD sinyal cizgisinin {konum}.")


def _ortalama_eki(c: Cikti) -> str:
    t = c["trend"]
    return f"{c['hisse']} {c['gosterge_tarihi']} hareketli ortalamalar: SMA20 {_y(t['sma20'], '')}, SMA50 {_y(t['sma50'], '')}, EMA20 {_y(t['ema20'], '')}."


def _atr_eki(c: Cikti) -> str:
    return f"{c['hisse']} {c['gosterge_tarihi']} ATR14 {_y(c['oynaklik']['atr14'], '')}."


# Arac ciktisinda bulunan ama varsayilan kanit cumlelerinde yer almayan degerler. Yalniz soruda adi gecerse kanita
# eklenir: (sorudaki ad deseni, arac, cumle uretici). Eslestirme gosterge adinadir; belirli bir soruya ozel degildir.
SORUYA_BAGLI_EKLER: dict[str, tuple[re.Pattern[str], str, Callable[[Cikti], str]]] = {
    "macd": (re.compile(r"macd"), "calculate_indicators", _macd_eki),
    "hareketli_ortalama": (re.compile(r"(?<![a-z])sma|(?<![a-z])ema(?![a-z])|hareketli ortalama"), "calculate_indicators", _ortalama_eki),
    "atr": (re.compile(r"(?<![a-z])atr(?![a-z])"), "calculate_indicators", _atr_eki),
}

CIKARICILAR: dict[str, Callable[[Cikti], list[str]]] = {
    "check_data_quality": _kalite, "get_stock_history": _gecmis, "get_index_history": _gecmis,
    "calculate_indicators": _gosterge, "find_support_resistance": _destek, "rank_sector_relative_strength": _sektor,
    "test_weekday_pattern": _oruntu, "detect_reversal_events": _olay, "get_fundamental_metrics": _temel,
    "calculate_fundamental_change": _temel_degisim, "get_macro_context": _makro, "get_news_events": _haber,
    "get_speech_features": _konusma, "run_backtest": _backtest,
}


class KanitDerleyici:
    """Arac cagri kayitlarindan tam kanit paketini uretir."""

    @staticmethod
    def soru_ekleri(soru: str) -> list[str]:
        """Soruda adi gecen ve varsayilan kanit cumlelerinde bulunmayan gostergelerin ek adlari."""
        sade = Evren.metin_sade(soru)
        return [ad for ad, (desen, _, _) in SORUYA_BAGLI_EKLER.items() if desen.search(sade)]

    @staticmethod
    def _bulgular(arac: str, cikti: Cikti, ekler: Sequence[str]) -> list[str]:
        ek_cumleler = [uretici(cikti) for ad, (_, ek_araci, uretici) in SORUYA_BAGLI_EKLER.items() if ad in ekler and ek_araci == arac]
        return CIKARICILAR[arac](cikti) + ek_cumleler

    @staticmethod
    def _duzeltilen_retler(cagrilar: list[dict[str, Any]]) -> set[int]:
        """Soru denetiminin reddettigi ve ayni aracin sonraki basarili cagrisiyla duzeltilen cagrilarin numaralari."""
        basarili = [(c["no"], c["arac"]) for c in cagrilar if c["gecerli"] and not c["cikti"].get("hata")]
        return {c["no"] for c in cagrilar
                if (c["cikti"].get("ayrinti") or {}).get("kaynak") == "soru_denetimi"
                and any(no > c["no"] and arac == c["arac"] for no, arac in basarili)}

    def derle(self, cagrilar: list[dict[str, Any]], ekler: Sequence[str] = (), duzeltilen_retleri_gizle: bool = False) -> list[dict[str, Any]]:
        """'ekler': soru_ekleri() sonucu; bos birakilirsa yalniz varsayilan kanit cumleleri uretilir.

        'duzeltilen_retleri_gizle': model bir cagriyi soru denetimi uyarisindan sonra duzelttiyse, reddedilen ilk
        cagrinin hata metni kanit sayilmaz (cagri iz kaydinda ve kural ihlallerinde durur). Aksi halde model bu
        metni aciklamaya, analiz yapilmamis gibi tasiyabiliyor.
        """
        kanitlar: list[dict[str, Any]] = []
        gizli = self._duzeltilen_retler(cagrilar) if duzeltilen_retleri_gizle else set()

        def ekle(tur: str, cagri: dict[str, Any], ifade: str) -> None:
            kanitlar.append({"id": f"E{len(kanitlar) + 1}", "tur": tur, "arac": cagri["arac"], "cagri_no": cagri["no"], "ifade": ifade})

        for cagri in cagrilar:
            cikti = cagri["cikti"]
            if cagri["no"] in gizli:
                continue
            if not cagri["gecerli"] or cikti.get("hata"):
                ekle("hata", cagri, f"{cagri['arac']} araci sonuc vermedi: {cikti.get('mesaj', 'bilinmeyen hata')}")
                continue
            for ifade in self._bulgular(cagri["arac"], cikti, ekler):
                ekle("bulgu", cagri, ifade)
            uyarilar = list(cikti.get("uyarilar", []))
            for blok in (cikti.get("kur_hisse_iliskisi") or {}, ):
                if blok.get("uyari"):
                    uyarilar.append(blok["uyari"])
            for uyari in uyarilar:
                ekle("uyari", cagri, f"Uyari: {uyari}")
        return kanitlar

    @staticmethod
    def model_ozeti(arac: str, cikti: Cikti, ekler: Sequence[str] = ()) -> str:
        """Arac sonucunun modele gosterilen kisa hali: ayni ciktidan turetilen bulgu cumleleri ve uyarilar.

        Ham cikti iz kaydinda eksiksiz saklanir; modele kisa ozet verilmesi baglami kucultur (hiz ve dogruluk icin).
        """
        if cikti.get("hata"):
            return json.dumps({"arac": arac, "hata": True, "kategori": cikti.get("kategori"), "mesaj": cikti.get("mesaj")}, ensure_ascii=False)
        uyarilar = list(cikti.get("uyarilar", []))
        return json.dumps({"arac": arac, "bulgular": KanitDerleyici._bulgular(arac, cikti, ekler), "uyarilar": uyarilar}, ensure_ascii=False)

    @staticmethod
    def metin(kanitlar: list[dict[str, Any]]) -> str:
        return "\n".join(f"{k['id']}: {k['ifade']}" for k in kanitlar)
