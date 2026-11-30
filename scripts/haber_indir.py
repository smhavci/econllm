"""Haber katmani: cekirdek 30 hissenin KAP ozel durum aciklamalarini (baslik + zaman damgasi) indirip sabitler.

Kaynak: Kamuyu Aydinlatma Platformu (kap.org.tr) - herkese acik resmi bildirim ust verisi. Yalniz baslik, ozet satiri,
yayin zamani ve bildirim numarasi saklanir; bildirim metni kopyalanmaz. Kaldigi yerden devam eder.

Kullanim: uv run python scripts/haber_indir.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

import _ortam  # noqa: F401
from econllm.ayarlar import VERI_DIZINI, Evren, evren_yukle
from econllm.hatalar import EconHata
from econllm.veri.kap_indirici import KapIndirici

HEDEF = VERI_DIZINI / "haber" / "olaylar.json"
ETIKETLER = {
    "bilanco": ["finansal rapor", "faaliyet raporu", "bilanco"], "temettu": ["kar payi", "temettu"],
    "sermaye": ["sermaye art", "bedelsiz", "bedelli", "pay geri alim", "geri alim"],
    "borclanma": ["borclanma", "ihrac", "tahvil", "bono", "kredi"], "sozlesme": ["sozlesme", "ihale", "siparis", "is iliskisi"],
    "yatirim": ["yatirim", "satin alma", "birlesme", "devral", "istirak", "tesis"], "kurumsal": ["genel kurul", "yonetim kurulu", "atama", "esas sozlesme"],
    "derecelendirme": ["derecelendirme", "kredi notu"], "dava_ceza": ["dava", "ceza", "sorusturma"],
    "gelecege_donuk": ["gelecege donuk", "beklenti"],
}


def etiketle(metin: str) -> list[str]:
    sade = Evren.metin_sade(metin)
    return [ad for ad, anahtarlar in ETIKETLER.items() if any(a in sade for a in anahtarlar)] or ["diger"]


def main() -> int:
    evren = evren_yukle()
    HEDEF.parent.mkdir(parents=True, exist_ok=True)
    mevcut = json.loads(HEDEF.read_text(encoding="utf-8")) if HEDEF.exists() else {"olaylar": [], "tamamlanan_hisseler": []}
    olaylar, bitmis = mevcut["olaylar"], set(mevcut["tamamlanan_hisseler"])
    kap, hatalar = KapIndirici(), []
    for kod in evren.cekirdek_kodlar:
        if kod in bitmis:
            continue
        try:
            ham = kap.bildirimler(kod, evren.baslangic, evren.kesim, "ODA")
        except EconHata as hata:
            hatalar.append(f"{kod}: {hata.mesaj}")
            print(f"  HATA   {kod}: {hata.mesaj}", flush=True)
            continue
        for b in ham:
            olaylar.append({"hisse": kod, "yayin_zamani": b["yayin_zamani"], "baslik": b["baslik"], "ozet": b["ozet"][:200],
                            "etiketler": etiketle(f"{b['baslik']} {b['ozet']}"), "kaynak": "KAP",
                            "url": f"https://www.kap.org.tr/tr/Bildirim/{b['bildirim_no']}"})
        bitmis.add(kod)
        print(f"  tamam  {kod}: {len(ham)} bildirim", flush=True)
        HEDEF.write_text(json.dumps({
            "kaynak": "Kamuyu Aydinlatma Platformu (kap.org.tr), bildirim sinifi ODA (ozel durum aciklamalari)",
            "kapsam": f"{evren.baslangic.date()} - {evren.kesim.date()}; yalniz baslik/ozet ust verisi",
            "indirme_zamani_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tamamlanan_hisseler": sorted(bitmis), "olay_sayisi": len(olaylar), "olaylar": olaylar,
        }, ensure_ascii=False), encoding="utf-8")
    print(f"{len(olaylar)} olay, {len(bitmis)} hisse; {len(hatalar)} hata.")
    return 1 if hatalar else 0


if __name__ == "__main__":
    sys.exit(main())
