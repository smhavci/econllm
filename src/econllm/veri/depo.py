"""Sabitlenmis veri setini okuyan tek kapi. Kesim tarihi korumasi burada uygulanir."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from econllm.ayarlar import VERI_DIZINI, Evren, evren_yukle
from econllm.hatalar import BulunamadiHatasi, DogrulamaHatasi, KesimTarihiHatasi

MAKRO_SERILERI = ("usdtry", "eurtry", "politika_faizi", "tufe", "fed")


class VeriDeposu:
    """Tum araclar veriye yalniz bu sinif uzerinden erisir.

    Iki katmanli koruma: (1) kesim tarihinden sonrasi istenirse hata verir,
    (2) okunan her tabloda kesim sonrasina ait satir kalmadigini dogrular.
    """

    def __init__(self, evren: Evren | None = None, dizin: Path | None = None) -> None:
        self.evren = evren or evren_yukle()
        self.dizin = dizin or VERI_DIZINI
        self._onbellek: dict[str, pd.DataFrame] = {}

    @property
    def kesim(self) -> pd.Timestamp:
        return self.evren.kesim

    @property
    def baslangic(self) -> pd.Timestamp:
        return self.evren.baslangic

    def tarih_coz(self, deger: str | pd.Timestamp | None, varsayilan: pd.Timestamp) -> pd.Timestamp:
        """'2026-09-10' ya da '10.09.2026' bicimindeki tarihi cozer; kesim sonrasini reddeder."""
        if deger is None or (isinstance(deger, str) and not deger.strip()):
            return varsayilan
        if isinstance(deger, pd.Timestamp):
            tarih = deger.normalize()
        else:
            metin = str(deger).strip()
            bicim = "%d.%m.%Y" if "." in metin else "%Y-%m-%d"
            try:
                tarih = pd.to_datetime(metin, format=bicim)
            except (ValueError, TypeError) as hata:
                raise DogrulamaHatasi(
                    f"'{deger}' gecerli bir tarih degil. Beklenen bicim: YYYY-AA-GG (or. 2026-09-10)."
                ) from hata
        if tarih > self.kesim:
            raise KesimTarihiHatasi(
                f"{tarih.date()} tarihi veri kesim tarihinden ({self.kesim.date()}) sonra. "
                "Bu tarihten sonraki hicbir veri kullanilamaz.",
                ayrinti={"kesim_tarihi": str(self.kesim.date())},
            )
        return tarih

    def aralik_coz(self, baslangic: str | None, bitis: str | None) -> tuple[pd.Timestamp, pd.Timestamp]:
        ilk = self.tarih_coz(baslangic, self.baslangic)
        son = self.tarih_coz(bitis, self.kesim)
        if ilk > son:
            raise DogrulamaHatasi(f"Baslangic ({ilk.date()}) bitisten ({son.date()}) sonra olamaz.")
        return ilk, son

    def _oku(self, goreli: str, tarih_sutunu: str | None) -> pd.DataFrame:
        if goreli not in self._onbellek:
            yol = self.dizin / goreli
            if not yol.exists():
                raise BulunamadiHatasi(f"Veri dosyasi yok: {goreli}. Once 'scripts/veri_indir.py' calistirilmali.")
            tablo = pd.read_parquet(yol)
            tarihler = tablo.index if tarih_sutunu is None else tablo[tarih_sutunu]
            if len(tablo) and pd.to_datetime(tarihler).max() > self.kesim + pd.Timedelta(days=1):
                raise KesimTarihiHatasi(f"{goreli} dosyasinda kesim tarihinden sonraya ait satir var; veri guvenilmez.")
            self._onbellek[goreli] = tablo
        return self._onbellek[goreli]

    def fiyat(self, kod: str, baslangic: pd.Timestamp | None = None, bitis: pd.Timestamp | None = None) -> pd.DataFrame:
        """Gunluk duzeltilmis OHLCV. Indeks: tarih."""
        temiz = Evren.kod_temizle(kod)
        if temiz != self.evren.endeks_kod:
            temiz = self.evren.hisse(temiz).kod
        tablo = self._oku(f"fiyat/{temiz}.parquet", None)
        son = min(bitis, self.kesim) if bitis is not None else self.kesim
        ilk = baslangic if baslangic is not None else tablo.index.min()
        return tablo[(tablo.index >= ilk) & (tablo.index <= son)]

    def kapanislar(self, kodlar: list[str], bitis: pd.Timestamp | None = None) -> pd.DataFrame:
        """Birden cok hissenin kapanislari, ortak islem gunu takvimine hizali."""
        seriler = {kod: self.fiyat(kod, bitis=bitis)["kapanis"] for kod in kodlar}
        return pd.DataFrame(seriler).sort_index()

    def islem_gunleri(self) -> pd.DatetimeIndex:
        return self.fiyat(self.evren.endeks_kod).index

    def bilanco(self, kod: str) -> pd.DataFrame:
        return self._oku(f"bilanco/{self.evren.hisse(kod).kod}.parquet", None)

    def kap_tarihleri(self, kod: str) -> pd.DataFrame:
        tum = self._oku("kap/finansal_rapor_tarihleri.parquet", "yayin_zamani")
        return tum[tum["kod"] == self.evren.hisse(kod).kod].sort_values("yayin_zamani").reset_index(drop=True)

    def makro(self, ad: str) -> pd.DataFrame:
        if ad not in MAKRO_SERILERI:
            raise DogrulamaHatasi(f"'{ad}' bilinen bir makro seri degil.", ayrinti={"gecerli": list(MAKRO_SERILERI)})
        return self._oku(f"makro/{ad}.parquet", "yayin_tarihi")
