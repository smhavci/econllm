"""Onizlenebilir strateji uzayi (odev PDF'i bolum 29): A-E varyantlarini ayni backtest olculeriyle karsilastirir.

Kullanim: uv run python scripts/strateji_varyantlari.py
Cikti: reports/arastirma_06_strateji_varyantlari.md ve .json. Model kullanilmaz; tum sayilar deterministik hesaptir.

Varyantlar (her biri bir oncekinin ustune bir kanit katmani ekler):
  A  Teknik            : alt Bollinger bandina dokunus (yeni donem)
  B  + Sektor goreli   : hisse 20 gunde emsal medyaninin en az 3 puan gerisinde
  C  + Temel           : o gun kamuya acik son bilanco 'kotulesen' sinifinda degil
  D  + Makro           : USD/TRY son 20 gunde yuzde 5'ten fazla artmamis
  E  + Haber baglami   : son 10 gunde 'dava_ceza' etiketli KAP bildirimi yok
"""
from __future__ import annotations

import json
import sys
from typing import Any

import pandas as pd

import _ortam  # noqa: F401
from econllm.araclar.backtest_motoru import BacktestMotoru
from econllm.araclar.olaylar import OLAYLAR, olay_gunleri
from econllm.araclar.sektor import SektorAnalizcisi
from econllm.araclar.temel import CalculateFundamentalChange
from econllm.araclar.temel_hesap import TemelHesaplayici
from econllm.ayarlar import KOK, VERI_DIZINI
from econllm.gostergeler.tablo import GostergeTablosu
from econllm.hatalar import EconHata
from econllm.veri.depo import VeriDeposu

UFUK, PENCERE = 10, 20
GERIDE_ESIK, KUR_ESIK, HABER_GUN = -0.03, 0.05, 10
RISKLI_ETIKETLER = {"dava_ceza"}
DONEMLER = {"egitim (2024-01-01 - 2025-06-30)": ("2024-01-01", "2025-06-30"),
            "sinama (2025-07-01 - 2026-09-10)": ("2025-07-01", "2026-09-10")}
VARYANTLAR = {"A": "Teknik", "B": "A + sektor goreli", "C": "B + temel", "D": "C + makro", "E": "D + haber baglami"}


class VaryantUretici:
    """Her hisse icin A sinyallerini bulur ve B-E filtrelerini o gun bilinen bilgiyle uygular."""

    def __init__(self) -> None:
        self.depo = VeriDeposu()
        self.tablolar = GostergeTablosu(self.depo)
        self.temel = TemelHesaplayici(self.depo)
        self.sektor = SektorAnalizcisi(self.depo)
        kur = self.depo.makro("usdtry").set_index("tarih")["deger"]
        self.kur_degisim = kur / kur.shift(PENCERE) - 1
        haber_yolu = VERI_DIZINI / "haber" / "olaylar.json"
        olaylar = json.loads(haber_yolu.read_text(encoding="utf-8"))["olaylar"] if haber_yolu.exists() else []
        self.riskli_haber: dict[str, list[pd.Timestamp]] = {}
        for o in olaylar:
            if RISKLI_ETIKETLER & set(o["etiketler"]):
                self.riskli_haber.setdefault(o["hisse"], []).append(pd.Timestamp(o["yayin_zamani"]))
        self.endeks = self.depo.fiyat(self.depo.evren.endeks_kod)["kapanis"]

    def goreli_fark(self, kod: str) -> pd.Series:
        uyeler = self.depo.evren.grup_uyeleri(self.depo.evren.hisse(kod).grup)
        if len(uyeler) >= 2:
            return self.sektor.fark_serisi(uyeler, PENCERE, self.depo.kesim)[1][kod]
        hisse = self.depo.fiyat(kod)["kapanis"]
        return (hisse / hisse.shift(PENCERE) - 1) - (self.endeks / self.endeks.shift(PENCERE) - 1)

    def temel_sinifi(self, kod: str, tarih: pd.Timestamp) -> str:
        try:
            tam = self.temel.tablo(kod)
        except EconHata:
            return "bilinmiyor"
        gorunen = tam[tam["yayin_zamani"] < tarih + pd.Timedelta(hours=18)]  # o gun seans kapanisina kadar yayimlananlar
        if gorunen.empty:
            return "bilinmiyor"
        (yil, ceyrek), satir = gorunen.sort_values("yayin_zamani").iloc[-1].name, gorunen.sort_values("yayin_zamani").iloc[-1]
        return CalculateFundamentalChange._degisim(tam, yil, ceyrek, satir, self.temel.sanayi_mi(kod))["sinif"]

    def sinyaller(self) -> dict[str, list[dict[str, Any]]]:
        sonuc: dict[str, list[dict[str, Any]]] = {v: [] for v in VARYANTLAR}
        for kod in self.depo.evren.cekirdek_kodlar:
            tablo = self.tablolar.hesapla(kod)
            baslangiclar, _ = olay_gunleri(OLAYLAR["bollinger_lower_touch"], tablo)
            fark = self.goreli_fark(kod)
            for tarih in tablo.index[baslangiclar]:
                sinyal = {"tarih": tarih, "hisse": kod}
                sonuc["A"].append(sinyal)
                if tarih not in fark.index or pd.isna(fark.at[tarih]) or fark.at[tarih] > GERIDE_ESIK:
                    continue
                sonuc["B"].append(sinyal)
                if self.temel_sinifi(kod, tarih) == "kotulesen":
                    continue
                sonuc["C"].append(sinyal)
                kur = self.kur_degisim[self.kur_degisim.index <= tarih]
                if kur.empty or pd.isna(kur.iloc[-1]) or kur.iloc[-1] > KUR_ESIK:
                    continue
                sonuc["D"].append(sinyal)
                if any(tarih - pd.Timedelta(days=HABER_GUN) <= h <= tarih + pd.Timedelta(hours=18) for h in self.riskli_haber.get(kod, [])):
                    continue
                sonuc["E"].append(sinyal)
        return sonuc


def main() -> int:
    uretici = VaryantUretici()
    motor = BacktestMotoru(uretici.depo)
    sinyaller = uretici.sinyaller()
    ozet: dict[str, Any] = {"ufuk_gun": UFUK, "varsayimlar": motor.varsayimlar(), "donemler": {}}
    govde = [
        "Her varyant bir öncekinin üstüne bir kanıt katmanı ekler; hepsi aynı kurallarla test edilir: sinyal t günü kapanışında oluşur, "
        f"giriş t+1 kapanışı, {UFUK} işlem günü elde tutma, gidiş-dönüş maliyeti %{motor.varsayimlar()['gidis_donus_maliyet_yuzde']}. "
        "Evren: 30 çekirdek hisse. Filtreler yalnızca sinyal günü bilinen bilgiyi kullanır (bilanço için KAP yayın zamanı).\n",
        "| Varyant | Kullanılan kanıt |\n|---|---|\n"
        "| A | Alt Bollinger bandına dokunuş (yeni dönem) |\n"
        f"| B | A + hisse {PENCERE} günde emsal medyanının en az {abs(int(GERIDE_ESIK * 100))} puan gerisinde |\n"
        "| C | B + o gün kamuya açık son bilanço 'kötüleşen' sınıfında değil |\n"
        f"| D | C + USD/TRY son {PENCERE} günde %{int(KUR_ESIK * 100)}'ten fazla artmamış |\n"
        f"| E | D + son {HABER_GUN} günde dava/ceza etiketli KAP bildirimi yok |\n",
    ]
    for ad, (ilk, son) in DONEMLER.items():
        ilk_t, son_t = pd.Timestamp(ilk), pd.Timestamp(son)
        satirlar = []
        ozet["donemler"][ad] = {}
        for v, aciklama in VARYANTLAR.items():
            secilen = [s for s in sinyaller[v] if ilk_t <= s["tarih"] <= son_t]
            islemler, eksik = motor.islemler(secilen, UFUK, son_t)
            p = motor.performans(islemler, UFUK)
            ozet["donemler"][ad][v] = {"sinyal": len(secilen), "istatistik_disi": eksik, **p}
            satirlar.append(f"| {v} ({aciklama}) | {len(secilen)} | {p.get('islem_sayisi', 0)} | {p.get('ortalama_net_getiri_yuzde', '-')} | "
                            f"{p.get('kazanma_orani_yuzde', '-')} | {p.get('azami_dusus_yuzde', '-')} | {p.get('sharpe', '-')} | "
                            f"{p.get('xu100_farki_puan', '-')} |")
        govde += [f"\n## Dönem: {ad}\n",
                  "| Varyant | Sinyal | İşlem | Ort. net getiri % | Kazanma % | Azami düşüş % | Sharpe | XU100 farkı (puan) |\n|---|---|---|---|---|---|---|---|\n"
                  + "\n".join(satirlar) + "\n"]
    govde.append(
        "\n## Yorum sınırları\n\n"
        "- Eşikler (3 puan, %5, 10 gün) sonuçlara bakılmadan önce sabitlenmiştir; en iyi sonucu verecek şekilde aranmamıştır.\n"
        "- Katman eklendikçe sinyal sayısı azalır; az sayıda işleme dayanan sonuçlar güvenilir değildir.\n"
        "- İşlemler tarih sırasıyla art arda bileşiklenir; aynı anda açık pozisyonlar ayrı sermaye olarak modellenmemiştir.\n"
        "- 'Eğitim' ve 'sınama' dönemleri arasındaki fark, kuralın dönemden döneme kararlı olmadığını gösterebilir.\n"
        "- Geçmiş test sonucu gelecek getiriyi garanti etmez; bu tablo yatırım tavsiyesi değildir.\n")
    (KOK / "reports" / "arastirma_06_strateji_varyantlari.md").write_text(
        "# Önizlenebilir strateji uzayı: A-E varyantları\n\n> Bu rapor eğitim ve araştırma amaçlıdır. Sayılar deterministik hesaptır.\n\n"
        + "\n".join(govde), encoding="utf-8")
    (KOK / "reports" / "arastirma_06_strateji_varyantlari.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    for ad, blok in ozet["donemler"].items():
        print(ad, {v: (b["sinyal"], b.get("ortalama_net_getiri_yuzde"), b.get("kazanma_orani_yuzde")) for v, b in blok.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
