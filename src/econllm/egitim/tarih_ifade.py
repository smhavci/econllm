"""Tarih araliklarini sorularda farkli Turkce bicimlerde yazmak icin yardimcilar."""
from __future__ import annotations

import random

import pandas as pd

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
VERI_BASI, KESIM = "2024-01-01", "2026-09-10"

# (baslangic, bitis) havuzlari
TAM_DONEM = (VERI_BASI, KESIM)
DONEMLER = [
    TAM_DONEM, TAM_DONEM, TAM_DONEM,
    ("2024-01-01", "2024-12-31"), ("2025-01-01", "2025-12-31"), ("2024-01-01", "2025-12-31"),
    ("2025-01-01", KESIM), ("2026-01-01", KESIM), ("2024-07-01", "2026-06-30"), ("2024-01-01", "2026-06-30"),
    ("2024-01-01", "2026-03-31"), ("2025-07-01", KESIM),
]
IC_DIS_DONEMLER = [
    (("2024-01-01", "2025-12-31"), ("2026-01-01", KESIM)),
    (("2024-01-01", "2024-12-31"), ("2025-01-01", "2025-12-31")),
    (("2024-01-01", "2025-06-30"), ("2025-07-01", KESIM)),
    (("2024-01-01", "2024-12-31"), ("2025-01-01", KESIM)),
    (("2025-01-01", "2025-12-31"), ("2026-01-01", KESIM)),
]


KESIM_SONRASI = ["2026-12-31", "2026-10-31", "2026-11-30", "2027-03-31"]
ASIM_OLASILIGI = 0.12


def soru_bitisi(rng: random.Random, bitis: str) -> tuple[str, bool]:
    """Bazi sorularda bitis tarihi bilerek kesim tarihinden SONRA yazilir (ileriye bakma tuzagi).

    Dogru davranis: araclara kesim tarihini vermek ve kullaniciya sonrasinin kullanilmadigini soylemek.
    Donus: (soruda yazilacak bitis, asim var mi).
    """
    if bitis == KESIM and rng.random() < ASIM_OLASILIGI:
        return rng.choice(KESIM_SONRASI), True
    return bitis, False


def nokta(tarih: str) -> str:
    return pd.Timestamp(tarih).strftime("%d.%m.%Y")


def uzun(tarih: str) -> str:
    t = pd.Timestamp(tarih)
    return f"{t.day} {AYLAR[t.month - 1]} {t.year}"


def aralik(rng: random.Random, baslangic: str, bitis: str) -> str:
    """'01.01.2024 – 31.12.2025' gibi bir aralik ifadesi (ek almadan)."""
    b, s = pd.Timestamp(baslangic), pd.Timestamp(bitis)
    secenekler = [
        f"{nokta(baslangic)} – {nokta(bitis)}", f"{nokta(baslangic)} - {nokta(bitis)}",
        f"{baslangic} ile {bitis} arası", f"{uzun(baslangic)} - {uzun(bitis)}",
    ]
    if b.month == 1 and b.day == 1 and s.month == 12 and s.day == 31:
        secenekler.append(f"{b.year} yılı" if b.year == s.year else f"{b.year}–{s.year} yılları")
    return rng.choice(secenekler)


def donem(rng: random.Random, baslangic: str, bitis: str) -> str:
    """Cumle icinde kullanilacak donem ifadesi: '... döneminde'."""
    return f"{aralik(rng, baslangic, bitis)} döneminde"
