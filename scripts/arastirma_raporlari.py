"""Dort zorunlu senaryo + makro icin arastirma raporlarini hesap araclarindan uretir (model kullanilmaz).

Kullanim: uv run python scripts/arastirma_raporlari.py
Cikti: reports/arastirma_01..05_*.md ve reports/arastirma_ozet.json. Tum sayilar arac ciktisidir.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from typing import Any

import _ortam  # noqa: F401
from econllm.araclar.kutu import AracKutusu
from econllm.araclar.olaylar import OLAYLAR
from econllm.ayarlar import KOK

RAPOR = KOK / "reports"
BAS, SON = "2024-01-01", "2026-09-10"
UYARI = ("> Bu rapor eğitim ve araştırma amaçlıdır. Sayılar deterministik araç çıktılarıdır; tarihsel sonuçlar gelecek getiriyi "
         "garanti etmez ve yatırım tavsiyesi değildir.\n")


def tablo(basliklar: list[str], satirlar: list[list[Any]]) -> str:
    def h(deger: Any) -> str:
        return "-" if deger is None else str(deger)
    cikti = ["| " + " | ".join(basliklar) + " |", "|" + "---|" * len(basliklar)]
    cikti += ["| " + " | ".join(h(d) for d in satir) + " |" for satir in satirlar]
    return "\n".join(cikti) + "\n"


def yaz(ad: str, baslik: str, govde: list[str]) -> None:
    (RAPOR / ad).write_text(f"# {baslik}\n\n{UYARI}\nVeri dönemi: {BAS} - {SON} (analiz tarihi {SON}).\n\n" + "\n".join(govde), encoding="utf-8")
    print(f"  yazildi: reports/{ad}")


def sektor_raporu(kutu: AracKutusu, ozet: dict) -> None:
    evren = kutu.depo.evren
    satirlar, isabetler = [], []
    for grup, ad in evren.grup_adlari.items():
        if len(evren.grup_uyeleri(grup)) < 2:
            continue
        r = kutu.cagir("rank_sector_relative_strength", {"sector": grup, "horizon": 20, "end": SON})
        g = r["en_geride_kalan"]
        b = kutu.cagir("run_backtest", {"strategy": "sector_laggard_catch_up", "sector": grup, "ticker": g["hisse"],
                                        "start": BAS, "end": SON, "horizons": [5, 10, 20], "lookback": 20})
        y, p = b["yakalama_sonuclari"], b["strateji_performansi"]["20_gun"]
        satirlar.append([ad, len(r["hisseler"]), r["sektor_medyan_getiri_yuzde"], g["hisse"], g["medyana_fark_puan"], b["olay_sayisi"],
                         y["5_gun"]["isabet_orani_yuzde"], y["10_gun"]["isabet_orani_yuzde"], y["20_gun"]["isabet_orani_yuzde"],
                         y["20_gun"]["yanlis_pozitif_orani_yuzde"], p.get("ortalama_net_getiri_yuzde"), p.get("xu100_farki_puan")])
        if y["20_gun"]["isabet_orani_yuzde"] is not None:
            isabetler.append(y["20_gun"]["isabet_orani_yuzde"])
    ozet["sektor"] = {"grup_sayisi": len(satirlar), "isabet_20g_yuzde_50_ustu_grup": sum(i > 50 for i in isabetler)}
    yaz("arastirma_01_sektor_geride_kalan.md", "Senaryo 1 - Sektör geride kalanı ve yakalama (catch-up)", [
        "Her emsal grubunda son 20 işlem gününde medyanın en çok gerisinde kalan hisse ve aynı hissenin geçmişteki benzer "
        "geride kalmalarının (eşik = bugünkü fark) 5/10/20 günde kapanma oranı. Yanlış pozitif = hisse geride kalmaya devam etti.\n",
        tablo(["Emsal grubu", "Hisse sayısı", "Medyan getiri %", "Geride kalan", "Fark (puan)", "Benzer olay", "İsabet 5g %",
               "İsabet 10g %", "İsabet 20g %", "Yanlış pozitif 20g %", "Ort. net getiri 20g %", "XU100 farkı (puan)"], satirlar),
        f"\n**Özet:** {len(satirlar)} grubun {ozet['sektor']['isabet_20g_yuzde_50_ustu_grup']} tanesinde 20 günlük isabet oranı %50'nin "
        "üzerindedir. Olay sayısı 10'un altında olan satırlar istatistiksel olarak güvenilir değildir. Geride kalma tek başına sinyal "
        "sayılmaz; temel ve makro kanıtla birlikte değerlendirilmelidir.\n",
    ])


def takvim_raporu(kutu: AracKutusu, ozet: dict) -> None:
    oruntuler = [("Pzt-Sal-Çar düşüş → Per-Cum yükseliş", ["MON", "TUE", "WED"], "down", ["THU", "FRI"], "up"),
                 ("Pazartesi düşüş → Cuma yükseliş", ["MON"], "down", ["FRI"], "up")]
    govde, sayim = [], Counter()
    for ad, kosul, kyon, hedef, hyon in oruntuler:
        satirlar = []
        for kod in kutu.depo.evren.cekirdek_kodlar:
            c = kutu.cagir("test_weekday_pattern", {"ticker": kod, "condition_days": kosul, "condition_direction": kyon,
                                                    "target_days": hedef, "target_direction": hyon, "start": BAS, "end": "2025-12-31",
                                                    "oos_start": "2026-01-01", "oos_end": SON})
            i, d = c["orneklem_ici"], c["orneklem_disi"]
            sayim[c["kararlilik"]] += 1
            satirlar.append([kod, i["kosul_gerceklesme_sayisi"], i["kosul_sonrasi_hedef"]["isabet_orani_yuzde"],
                             i["kosul_sonrasi_hedef"]["maliyet_sonrasi_ortalama_yuzde"], i["t_istatistigi"],
                             d["kosul_gerceklesme_sayisi"], d["kosul_sonrasi_hedef"]["isabet_orani_yuzde"],
                             d["kosul_sonrasi_hedef"]["maliyet_sonrasi_ortalama_yuzde"], d["t_istatistigi"], c["kararlilik"]])
        govde += [f"## {ad}\n", "Örneklem içi: 2024-01-01 - 2025-12-31; örneklem dışı: 2026-01-01 - 2026-09-10.\n",
                  tablo(["Hisse", "İçi: koşul", "İçi: isabet %", "İçi: maliyet sonrası ort. %", "İçi: t", "Dışı: koşul", "Dışı: isabet %",
                         "Dışı: maliyet sonrası ort. %", "Dışı: t", "Kararlılık"], satirlar)]
    toplam = sum(sayim.values())
    ozet["takvim"] = {"test_sayisi": toplam, "kararlilik_dagilimi": dict(sayim)}
    govde.append(f"\n## Çoklu test değerlendirmesi\n\nToplam {toplam} test yapıldı (30 hisse × 2 örüntü). Kararlılık dağılımı: "
                 f"{dict(sayim)}. Bu kadar test yapıldığında birkaç örüntünün yalnızca şansla anlamlı görünmesi beklenir; bu yüzden yalnızca hem "
                 "örneklem içinde hem dışında desteklenen ('kararli') örüntüler dikkate değerdir ve onlar da gelecek için garanti değildir.\n")
    yaz("arastirma_02_haftanin_gunu.md", "Senaryo 2 - Haftanın günü ve çok günlü örüntüler", govde)


def teknik_raporu(kutu: AracKutusu, ozet: dict) -> None:
    kodlar = kutu.depo.evren.cekirdek_kodlar
    havuz_satirlari, havuz_ozeti = [], {}
    for olay, tanim in OLAYLAR.items():
        toplam = Counter()
        agirlikli = 0.0
        for kod in kodlar:
            c = kutu.cagir("detect_reversal_events", {"ticker": kod, "event_type": olay, "start": BAS, "end": SON})
            u = (c["tum_olaylar"].get("ufuklar") or {}).get("5_gun")
            toplam["olay"] += c["tum_olaylar"]["olay_sayisi"]
            if u and u["tamamlanan_olay"]:
                toplam["tamam"] += u["tamamlanan_olay"]
                toplam["basarili"] += u["basarili"]
                agirlikli += u["ortalama_getiri_yuzde"] * u["tamamlanan_olay"]
        oran = round(100 * toplam["basarili"] / toplam["tamam"], 2) if toplam["tamam"] else None
        ortalama = round(agirlikli / toplam["tamam"], 2) if toplam["tamam"] else None
        havuz_ozeti[olay] = {"olay": toplam["olay"], "basari_5g_yuzde": oran, "ortalama_5g_yuzde": ortalama}
        havuz_satirlari.append([olay, "yukarı" if tanim.beklenen_yon == 1 else "aşağı", toplam["olay"], toplam["tamam"],
                                toplam["basarili"], oran, ortalama])
    hisse_satirlari = []
    for kod in kodlar:
        c = kutu.cagir("detect_reversal_events", {"ticker": kod, "event_type": "bollinger_lower_touch", "start": BAS, "end": SON})
        b = kutu.cagir("run_backtest", {"strategy": "technical_event", "ticker": kod, "event_type": "bollinger_lower_touch",
                                        "start": BAS, "end": SON, "horizons": [5]})
        u = (c["tum_olaylar"].get("ufuklar") or {}).get("5_gun", {})
        k1, k2 = c["kosul_karsilastirmasi"]["rsi_dibi_ve_yuksek_hacim"], c["kosul_karsilastirmasi"]["supertrend_dusus_ve_bulut_alti"]
        p = b["strateji_performansi"]["5_gun"]
        hisse_satirlari.append([kod, c["tum_olaylar"]["olay_sayisi"], u.get("basarili"), u.get("basarisiz"), u.get("basari_orani_yuzde"),
                                u.get("ortalama_getiri_yuzde"), k1["olay_sayisi"], k2["olay_sayisi"], p.get("ortalama_net_getiri_yuzde"),
                                p.get("kazanma_orani_yuzde"), p.get("xu100_farki_puan"), len(c["istatistik_disi_olaylar"])])
    ozet["teknik"] = havuz_ozeti
    yaz("arastirma_03_teknik_donus_olaylari.md", "Senaryo 3 - Teknik dönüş olayları", [
        "## Olay aileleri (30 hisse havuzu, 5 günlük ufuk)\n",
        "Başarı = olaydan 5 gün sonraki kapanış beklenen yönde. Ortalama getiri, hisse bazlı ortalamaların olay sayısıyla ağırlıklı ortalamasıdır.\n",
        tablo(["Olay türü", "Beklenen yön", "Olay", "Tamamlanan", "Başarılı", "Başarı %", "Ort. 5g getiri %"], havuz_satirlari),
        "\n## Alt Bollinger bandı dokunuşu - hisse bazında\n",
        "Net getiri: olaydan sonraki gün kapanışta giriş, 5 gün elde tutma, işlem maliyeti dahil.\n",
        tablo(["Hisse", "Olay", "Başarılı", "Başarısız", "Başarı %", "Ort. 5g %", "RSI dibi+yüksek hacim olay", "Supertrend düşüş+bulut altı olay",
               "Backtest ort. net %", "Kazanma %", "XU100 farkı (puan)", "İstatistik dışı olay"], hisse_satirlari),
        "\n**Not:** Birleşik koşulları sağlayan olay sayıları hisse başına çok azdır (çoğu 10'un altında); bu koşullara ilişkin oranlar "
        "tek tek hisselerde güvenilir değildir. Veri 2024-01-01'de başladığı için Ichimoku bulutu ilk 78 işlem gününde hesaplanamaz.\n",
    ])


def temel_raporu(kutu: AracKutusu, ozet: dict) -> None:
    satirlar = []
    havuz = {s: {u: [0.0, 0] for u in ("1_gun", "5_gun", "20_gun")} for s in ("iyilesen", "karisik", "kotulesen")}
    for kod in kutu.depo.evren.cekirdek_kodlar:
        c = kutu.cagir("calculate_fundamental_change", {"ticker": kod, "start": BAS, "end": SON})
        if c.get("hata"):
            satirlar.append([kod, "veri yok", None, None, None, None, None, None])
            continue
        k = c["sinif_karsilastirmasi"]
        for sinif, blok in k.items():
            for ufuk in havuz[sinif]:
                u = blok[ufuk]
                if u["tamamlanan"] and u["ortalama_xu100e_gore_anormal_puan"] is not None:
                    havuz[sinif][ufuk][0] += u["ortalama_xu100e_gore_anormal_puan"] * u["tamamlanan"]
                    havuz[sinif][ufuk][1] += u["tamamlanan"]
        satirlar.append([kod, c["aciklama_sayisi"], k["iyilesen"]["aciklama_sayisi"], k["karisik"]["aciklama_sayisi"],
                         k["kotulesen"]["aciklama_sayisi"], k["iyilesen"]["5_gun"]["ortalama_xu100e_gore_anormal_puan"],
                         k["kotulesen"]["5_gun"]["ortalama_xu100e_gore_anormal_puan"], len(c["eksik_veri"])])
    havuz_satirlari = [[sinif, *[round(t / n, 2) if n else None for t, n in ufuklar.values()], ufuklar["5_gun"][1]]
                       for sinif, ufuklar in havuz.items()]
    ozet["temel"] = {s: {u: (round(t / n, 2) if n else None) for u, (t, n) in ufuklar.items()} for s, ufuklar in havuz.items()}
    yaz("arastirma_04_temel_veri_fiyat_tepkisi.md", "Senaryo 4 - Çeyreklik temel veriler ve açıklama sonrası fiyat tepkisi", [
        "Her bilanço, çeyrek sonu tarihiyle değil KAP'taki ilk Finansal Rapor bildiriminin zamanıyla eşlenmiştir. Sınıflandırma önceki "
        "çeyreğe göredir (sanayi: FAVÖK marjı ve Net Borç/FAVÖK; finans: net kâr ve ROE). Anormal getiri = hisse getirisi - XU100 getirisi.\n",
        "## 30 hisse havuzu: sınıfa göre ortalama XU100'e göre anormal getiri (puan)\n",
        tablo(["Sınıf", "1 gün", "5 gün", "20 gün", "Açıklama sayısı (5g)"], havuz_satirlari),
        "\n## Hisse bazında\n",
        tablo(["Hisse", "Açıklama", "İyileşen", "Karışık", "Kötüleşen", "İyileşen: 5g anormal (puan)", "Kötüleşen: 5g anormal (puan)",
               "Eksik pencere"], satirlar),
        "\n**Yorum sınırı:** Bu tablo tarihsel birlikteliği gösterir; 'iyi bilanço = fiyat artar' sonucu çıkarılamaz. Hisse başına sınıf "
        "sayıları çok küçüktür. Tutarlar TMS 29 düzeltmeli olabilir ve çeyreklik değerler birikimli tutarların farkıdır (yaklaşık).\n",
    ])


def makro_raporu(kutu: AracKutusu, ozet: dict) -> None:
    m = kutu.cagir("get_macro_context", {"start": BAS, "end": SON})
    satirlar = []
    for kod in kutu.depo.evren.cekirdek_kodlar:
        i = kutu.cagir("get_macro_context", {"start": BAS, "end": SON, "ticker": kod})["kur_hisse_iliskisi"]
        a, g = i["kurun_yukseldigi_haftalar"], i["kurun_en_cok_yukseldigi_haftalar_ust_ceyrek"]
        satirlar.append([kod, i["haftalik_korelasyon"], a["hafta_sayisi"], a["hissenin_yukselme_orani_yuzde"], a["hisse_ortalama_getiri_yuzde"],
                         g.get("hissenin_yukselme_orani_yuzde"), g.get("hisse_ortalama_getiri_yuzde")])
    u, e, f, t, fed = m["usd_try"], m["eur_try"], m["tcmb_politika_faizi"], m["tufe"], m["fed_faiz_araligi"]
    ozet["makro"] = {"usd_try_degisim_yuzde": u["donem_degisimi_yuzde"], "politika_faizi_son_yuzde": f["donem_sonu_yuzde"]}
    yaz("arastirma_05_makro_baglam.md", "Makro ve bağlamsal kanıt entegrasyonu", [
        "## Dönem özeti\n",
        tablo(["Gösterge", "Dönem başı", "Dönem sonu", "Not"], [
            ["USD/TRY", u["donem_basi"], u["donem_sonu"], f"dönem değişimi %{u['donem_degisimi_yuzde']}"],
            ["EUR/TRY", e["donem_basi"], e["donem_sonu"], f"dönem değişimi %{e['donem_degisimi_yuzde']}"],
            ["TCMB politika faizi (%)", f["donem_basi_yuzde"], f["donem_sonu_yuzde"], f"{f['donem_ici_degisiklik_sayisi']} değişiklik"],
            ["TÜFE yıllık (%)", t["donem_basinda_bilinen_yillik_yuzde"], t["yillik_enflasyon_yuzde"], f"son açıklanan ay {t['son_aciklanan_ay']}"],
            ["Fed faiz aralığı (%)", fed["donem_basi_aralik_yuzde"], fed["donem_sonu_aralik_yuzde"], f"{fed['donem_ici_degisiklik_sayisi']} değişiklik"],
        ]),
        "\n## USD/TRY ile hisse getirisi arasındaki tarihsel ilişki (haftalık)\n",
        tablo(["Hisse", "Haftalık korelasyon", "Kurun yükseldiği hafta", "Bu haftalarda hisse yükselme %", "Ort. haftalık getiri %",
               "Kurun en çok yükseldiği haftalarda yükselme %", "Bu haftalarda ort. getiri %"], satirlar),
        "\n**Yorum sınırı:** Korelasyon nedensellik değildir. Makro seriler yayın tarihleriyle hizalanmıştır; TÜFE yayın günü kuralla "
        "türetilmiştir (yaklaşık). Haber ve konuşma katmanının durumu teknik raporun 'sınırlamalar' bölümünde açıklanmıştır.\n",
    ])


def main() -> int:
    RAPOR.mkdir(exist_ok=True)
    kutu = AracKutusu()
    ozet: dict[str, Any] = {"veri_donemi": [BAS, SON]}
    for uretici in (sektor_raporu, takvim_raporu, teknik_raporu, temel_raporu, makro_raporu):
        uretici(kutu, ozet)
    (RAPOR / "arastirma_ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(ozet, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
