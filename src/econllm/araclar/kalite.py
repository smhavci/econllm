"""check_data_quality: eksik/bayat veri, donem uyumu, sizinti ve ileriye bakma kontrolleri (risk kapisi)."""
from __future__ import annotations

from typing import Any

import pandas as pd

from econllm.araclar.ortak import Arac, gun, yuzde
from econllm.hatalar import EconHata

KAPI_CIKTILARI = ("PASS", "PASS_WITH_WARNINGS", "INVESTIGATE", "ANALYSIS_UNSAFE", "HARD_BLOCK")
GUNLUK_SINIR = 0.105          # BIST gunluk fiyat marji (+-%10) uzerindeki hareketler veri/duzeltme supheli sayilir
EKSIK_GUN_SERT = 0.05         # islem gunlerinin %5'inden fazlasi eksikse sert engel
EKSIK_GUN_TOLERANS = 2        # endeks ve hisse takvimleri arasindaki 1-2 gunluk fark uyari sayilmaz
KISA_GECMIS = 60
BAYAT_GUN = 5


class CheckDataQuality(Arac):
    ad = "check_data_quality"
    aciklama = (
        "Analizde kullanilacak hisselerin verisini denetler: eksik/bayat fiyat, bozuk gecmis, asiri gunluk hareket, "
        "bilanco-fiyat donem uyumu ve kesim tarihi (ileriye bakma) kontrolleri. Sonuc: PASS, PASS_WITH_WARNINGS, "
        "INVESTIGATE, ANALYSIS_UNSAFE ya da HARD_BLOCK. Her analizde hesap araclarindan ONCE cagrilmasi zorunludur."
    )
    sema = {
        "type": "object",
        "properties": {
            "tickers": {"type": "array", "items": {"type": "string"}, "description": "Denetlenecek hisseler."},
            "start": {"type": "string", "description": "Analiz donemi baslangici, YYYY-AA-GG."},
            "end": {"type": "string", "description": "Analiz donemi bitisi, YYYY-AA-GG."},
            "needs_fundamentals": {"type": "boolean", "description": "Analiz bilanco verisi kullanacaksa true."},
        },
        "required": ["tickers"],
    }

    def calistir(self, tickers: list[str], start: str | None = None, end: str | None = None,
                 needs_fundamentals: bool = False, yalniz_donem: bool = False, **_: Any) -> dict[str, Any]:
        """'yalniz_donem' modele sunulan semada yoktur; hisse icermeyen makro soruda kontrol sistemi tarafindan verilir."""
        sert: list[str] = []
        uyari: list[str] = []
        try:
            ilk, son = self.depo.aralik_coz(start, end)
        except EconHata as hata:
            return self._sonuc("HARD_BLOCK", [hata.mesaj], [], {}, start, end)
        takvim = self.depo.islem_gunleri()
        donem_takvimi = takvim[(takvim >= ilk) & (takvim <= son)]
        ayrinti: dict[str, Any] = {}
        if isinstance(tickers, str):
            tickers = [tickers]
        for ham_kod in tickers or []:
            kod = self.depo.evren.kod_temizle(ham_kod)
            if not self.depo.evren.var_mi(kod):
                sert.append(f"{kod}: calisma evreninde yok (yanlis hisse kodu olabilir).")
                continue
            try:
                ayrinti[kod] = self._hisse(kod, ilk, son, donem_takvimi, bool(needs_fundamentals), sert, uyari)
            except EconHata as hata:
                sert.append(f"{kod}: {hata.mesaj}")
        if not tickers and yalniz_donem:
            uyari.append("Hisse verilmedi: yalniz analiz donemi denetlendi; hisse gerektiren araclar bu analizde kullanilamaz.")
        elif not tickers:
            sert.append("Denetlenecek hisse verilmedi.")
        if len(donem_takvimi) < KISA_GECMIS:
            uyari.append(f"Analiz donemi kisa: {len(donem_takvimi)} islem gunu (esik {KISA_GECMIS}).")
        if sert:
            kapi = "HARD_BLOCK"
        elif len(uyari) >= 4:
            kapi = "INVESTIGATE"
        elif uyari:
            kapi = "PASS_WITH_WARNINGS"
        else:
            kapi = "PASS"
        return self._sonuc(kapi, sert, uyari, ayrinti, gun(ilk), gun(son))

    def _hisse(self, kod: str, ilk: pd.Timestamp, son: pd.Timestamp, takvim: pd.DatetimeIndex,
               temel_gerekli: bool, sert: list[str], uyari: list[str]) -> dict[str, Any]:
        fiyat = self.depo.fiyat(kod, ilk, son)
        if fiyat.empty:
            sert.append(f"{kod}: bu donemde fiyat verisi yok.")
            return {"islem_gunu": 0}
        eksik = takvim.difference(fiyat.index)
        eksik_orani = len(eksik) / len(takvim) if len(takvim) else 0.0
        if eksik_orani > EKSIK_GUN_SERT:
            sert.append(f"{kod}: islem gunlerinin yuzde {yuzde(eksik_orani)} kadari eksik (bozuk fiyat gecmisi).")
        elif len(eksik) > EKSIK_GUN_TOLERANS:
            uyari.append(f"{kod}: {len(eksik)} islem gununde fiyat eksik.")
        if (fiyat[["acilis", "yuksek", "dusuk", "kapanis"]] <= 0).any().any() or fiyat["kapanis"].isna().any():
            sert.append(f"{kod}: sifir/negatif ya da bos fiyat var (bozuk fiyat gecmisi).")
        getiri = fiyat["kapanis"].pct_change().dropna()
        asiri = getiri[getiri.abs() > GUNLUK_SINIR]
        if len(asiri):
            uyari.append(
                f"{kod}: {len(asiri)} gunde gunluk degisim yuzde {yuzde(GUNLUK_SINIR)} sinirini asiyor "
                f"(or. {gun(asiri.index[0])}); bolunme/temettu duzeltmesi ya da veri hatasi olabilir."
            )
        gecikme = len(takvim[takvim > fiyat.index[-1]])
        if gecikme > BAYAT_GUN:
            sert.append(f"{kod}: son fiyat {gun(fiyat.index[-1])}; donem sonuna gore {gecikme} islem gunu bayat.")
        hacimsiz = int((fiyat["hacim"] <= 0).sum())
        if hacimsiz:
            uyari.append(f"{kod}: {hacimsiz} gunde hacim sifir.")
        bilgi: dict[str, Any] = {"islem_gunu": int(len(fiyat)), "eksik_gun": int(len(eksik)),
                                 "asiri_hareket_gunu": int(len(asiri)), "son_fiyat_tarihi": gun(fiyat.index[-1])}
        if temel_gerekli:
            bilgi.update(self._temel(kod, ilk, son, sert, uyari))
        return bilgi

    def _temel(self, kod: str, ilk: pd.Timestamp, son: pd.Timestamp, sert: list[str], uyari: list[str]) -> dict[str, Any]:
        kap = self.depo.kap_tarihleri(kod)
        bilanco = self.depo.bilanco(kod)
        if kap.empty or bilanco.empty:
            sert.append(f"{kod}: bilanco ya da KAP aciklama tarihi yok; fiyat-bilanco donem uyumu kurulamaz.")
            return {"aciklanan_bilanco": 0}
        donemde = kap[(kap["yayin_zamani"] >= ilk) & (kap["yayin_zamani"] < son + pd.Timedelta(days=1))]
        sonrasi = kap[kap["yayin_zamani"] >= self.depo.kesim + pd.Timedelta(days=1)]
        if len(sonrasi):
            sert.append(f"{kod}: kesim tarihinden sonra yayimlanmis bilanco veri setinde bulunuyor (gelecek bilgisi sizintisi).")
        if donemde.empty:
            uyari.append(f"{kod}: bu donemde KAP'ta aciklanmis bilanco yok.")
        duzeltme = int(kap.duplicated(subset=["yil", "ceyrek"]).sum())
        if duzeltme:
            uyari.append(f"{kod}: {duzeltme} donem icin birden fazla finansal rapor bildirimi var (duzeltme olabilir); ilk yayin esas alindi.")
        return {"aciklanan_bilanco": int(donemde.drop_duplicates(subset=["yil", "ceyrek"]).shape[0]),
                "son_aciklama": gun(donemde["yayin_zamani"].max()) if len(donemde) else None}

    def _sonuc(self, kapi: str, sert: list[str], uyari: list[str], ayrinti: dict[str, Any],
               ilk: str | None, son: str | None) -> dict[str, Any]:
        return {
            "arac": self.ad, "kapi_sonucu": kapi, "donem": {"baslangic": ilk, "bitis": son},
            "veri_kesim_tarihi": gun(self.depo.kesim),
            "sert_engeller": sert, "uyarilar": uyari, "hisse_ayrintilari": ayrinti,
            "ileriye_bakma_kontrolu": "Tum seriler kesim tarihinde biter; gostergeler yalniz gecmis veriyi kullanir; "
                                      "bilancolar KAP yayin zamaniyla eslenir.",
            "kural": "HARD_BLOCK ise analiz ANALYSIS_UNSAFE olarak kapatilir; uyarilar nihai aciklamada belirtilmelidir.",
        }
