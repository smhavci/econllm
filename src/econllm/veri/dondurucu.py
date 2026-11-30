"""Tum kaynaklardan veriyi indirip 'data/' altina sabitler ve manifest yazar."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from econllm.ayarlar import Evren
from econllm.hatalar import EconHata
from econllm.veri.bilanco_indirici import BilancoIndirici
from econllm.veri.fiyat_indirici import FiyatIndirici
from econllm.veri.kap_indirici import KapIndirici
from econllm.veri.makro_indirici import MakroIndirici

KAYNAKLAR = {
    "fiyat": "Yahoo Finance (yfinance)",
    "bilanco": "Is Yatirim mali tablolar (isyatirimhisse)",
    "kap": "KAP bildirim sorgusu (kap.org.tr), bildirim sinifi FR",
    "usdtry": "Yahoo Finance USDTRY=X",
    "eurtry": "Yahoo Finance EURTRY=X",
    "politika_faizi": "TCMB (borsapy uzerinden tcmb.gov.tr)",
    "tufe": "TUIK TUFE (borsapy uzerinden tcmb.gov.tr); yayin tarihi kuralla turetildi",
    "fed": "Federal Reserve hedef araligi (FRED: DFEDTARU, DFEDTARL)",
}


class VeriDondurucu:
    """Indirme adimlarini yurutur; her dosyanin kaynagini, zamanini ve ozetini kaydeder."""

    def __init__(self, evren: Evren, hedef: Path) -> None:
        self.evren = evren
        self.hedef = hedef
        self.kayitlar: list[dict] = []
        self.hatalar: list[dict] = []

    def _yaz(self, tablo: pd.DataFrame, goreli: str, kaynak: str) -> None:
        yol = self.hedef / goreli
        yol.parent.mkdir(parents=True, exist_ok=True)
        tablo.to_parquet(yol)
        self.kayitlar.append(
            {
                "dosya": goreli,
                "kaynak": KAYNAKLAR[kaynak],
                "satir": int(len(tablo)),
                "sha256": hashlib.sha256(yol.read_bytes()).hexdigest(),
                "indirme_zamani_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )

    def _dene(self, ad: str, islem) -> None:
        try:
            islem()
            print(f"  tamam  {ad}")
        except EconHata as hata:
            self.hatalar.append({"adim": ad, "kategori": hata.kategori, "mesaj": hata.mesaj})
            print(f"  HATA   {ad}: {hata.mesaj}")

    def fiyatlar(self) -> None:
        indirici = FiyatIndirici(self.evren.baslangic, self.evren.kesim)
        hedefler = [(self.evren.endeks_kod, self.evren.endeks_yahoo)]
        hedefler += [(kod, self.evren.hisse(kod).yahoo) for kod in self.evren.kodlar]
        for kod, yahoo in hedefler:
            self._dene(f"fiyat {kod}", lambda k=kod, y=yahoo: self._yaz(indirici.indir(y), f"fiyat/{k}.parquet", "fiyat"))

    def kap_ve_bilanco(self) -> None:
        kap = KapIndirici()
        bilanco = BilancoIndirici(self.evren.baslangic.year - 2, self.evren.kesim.year)
        kap_baslangic = pd.Timestamp(year=self.evren.baslangic.year - 1, month=1, day=1)
        tum_kap: list[pd.DataFrame] = []
        kap_yolu = self.hedef / "kap/finansal_rapor_tarihleri.parquet"
        onceki_kap = pd.read_parquet(kap_yolu) if kap_yolu.exists() else None
        for kod in self.evren.kodlar:
            tarihler: dict[str, pd.DataFrame] = {}
            # Kaldigi yerden devam: bu hissenin hem KAP tarihleri hem bilancosu zaten sabitlendiyse atla.
            if onceki_kap is not None and (self.hedef / f"bilanco/{kod}.parquet").exists():
                eski = onceki_kap[onceki_kap["kod"] == kod]
                if not eski.empty:
                    tum_kap.append(eski)
                    print(f"  atlandi {kod} (zaten sabit)")
                    continue

            def kap_adimi(k: str = kod) -> None:
                tarihler[k] = kap.indir(k, kap_baslangic, self.evren.kesim)
                tum_kap.append(tarihler[k])

            self._dene(f"kap {kod}", kap_adimi)
            if kod not in tarihler:
                self.hatalar.append({"adim": f"bilanco {kod}", "kategori": "bulunamadi",
                                     "mesaj": "KAP tarihleri alinamadigi icin bilanco sabitlenmedi."})
                continue

            def bilanco_adimi(k: str = kod) -> None:
                ham = bilanco.indir(k, self.evren.hisse(k).mali_tip)
                self._yaz(self._kesim_sonrasini_at(ham, tarihler[k], kap_baslangic), f"bilanco/{k}.parquet", "bilanco")

            self._dene(f"bilanco {kod}", bilanco_adimi)
        if tum_kap:
            self._yaz(pd.concat(tum_kap, ignore_index=True), "kap/finansal_rapor_tarihleri.parquet", "kap")

    def _kesim_sonrasini_at(self, ham: pd.DataFrame, kap: pd.DataFrame, kap_baslangic: pd.Timestamp) -> pd.DataFrame:
        """Kesim tarihine kadar KAP'ta yayimlanmamis donemleri veri setine hic almaz."""
        yayimlanan = set()
        if not kap.empty:
            gecerli = kap[kap["yayin_zamani"] <= self.evren.kesim + pd.Timedelta(days=1)]
            yayimlanan = {(int(y), int(c) * 3) for y, c in zip(gecerli["yil"], gecerli["ceyrek"])}
        # KAP sorgu penceresinden once kapanan donemler zaten kamuya aciktir.
        eski_sinir = (kap_baslangic.year - 1, 9)
        tut = [
            (y, a) in yayimlanan or (y, a) <= eski_sinir
            for y, a in zip(ham["yil"].astype(int), ham["ay"].astype(int))
        ]
        return ham[tut].reset_index(drop=True)

    def makro(self) -> None:
        indirici = MakroIndirici(self.evren.baslangic, self.evren.kesim)
        self._dene("makro usdtry", lambda: self._yaz(indirici.kur("USDTRY"), "makro/usdtry.parquet", "usdtry"))
        self._dene("makro eurtry", lambda: self._yaz(indirici.kur("EURTRY"), "makro/eurtry.parquet", "eurtry"))
        self._dene("makro politika_faizi", lambda: self._yaz(indirici.politika_faizi(), "makro/politika_faizi.parquet", "politika_faizi"))
        self._dene("makro tufe", lambda: self._yaz(indirici.tufe(), "makro/tufe.parquet", "tufe"))
        self._dene("makro fed", lambda: self._yaz(indirici.fed(), "makro/fed.parquet", "fed"))

    def manifest_yaz(self) -> None:
        # Onceki calistirmada sabitlenip bu sefer yeniden indirilmeyen dosyalarin kayitlarini koru.
        manifest_yolu = self.hedef / "manifest.json"
        if manifest_yolu.exists():
            yeni = {k["dosya"] for k in self.kayitlar}
            eski = json.loads(manifest_yolu.read_text(encoding="utf-8")).get("dosyalar", [])
            self.kayitlar = [k for k in eski if k["dosya"] not in yeni and (self.hedef / k["dosya"]).exists()] + self.kayitlar
        manifest = {
            "veri_baslangic": self.evren.baslangic.strftime("%Y-%m-%d"),
            "kesim_tarihi": self.evren.kesim.strftime("%Y-%m-%d"),
            "olusturma_zamani_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dosyalar": self.kayitlar,
            "indirme_hatalari": self.hatalar,
        }
        (self.hedef / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
