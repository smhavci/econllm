"""Proje genelinde kullanilan hata siniflari.

Her hata bir sinif (kategori) tasir; boylece arac -> harness -> kullanici
zincirinde nedeni kaybolmadan iletilir.
"""
from __future__ import annotations


class EconHata(Exception):
    """Tum proje hatalarinin tabani."""

    kategori = "beklenmeyen"

    def __init__(self, mesaj: str, *, ayrinti: dict | None = None) -> None:
        super().__init__(mesaj)
        self.mesaj = mesaj
        self.ayrinti = ayrinti or {}

    def sozluk(self) -> dict:
        return {"hata": True, "kategori": self.kategori, "mesaj": self.mesaj, "ayrinti": self.ayrinti}


class DogrulamaHatasi(EconHata):
    """Girdi gecersiz (yanlis parametre, bilinmeyen hisse, hatali tarih)."""

    kategori = "dogrulama"


class BulunamadiHatasi(EconHata):
    """Istenen veri dondurulmus veri setinde yok."""

    kategori = "bulunamadi"


class KesimTarihiHatasi(EconHata):
    """Kesim tarihinden (10.09.2026) sonrasina ait veri istendi."""

    kategori = "kesim_tarihi"


class DisServisHatasi(EconHata):
    """Dis kaynak (veri saglayici, yerel model sunucusu) yanit vermedi."""

    kategori = "dis_servis"


class MesgulHatasi(EconHata):
    """Kaynak su an baska bir is icin kullaniliyor (or. yerel model bir soruyu yanitliyor)."""

    kategori = "mesgul"


class YetkiHatasi(EconHata):
    """Bu durumda bu aracin cagrilmasina izin yok."""

    kategori = "yetki"
