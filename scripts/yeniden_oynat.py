"""Karar gunlugu ve yeniden oynatma (replay): kayitli bir analizin arac cagrilarini tekrar calistirip sonuclari karsilastirir.

Kullanim:
  uv run python scripts/yeniden_oynat.py                       # kayitli analizleri listele
  uv run python scripts/yeniden_oynat.py <iz dosyasi ya da analiz kimligi>
  uv run python scripts/yeniden_oynat.py <...> --karar RED --gerekce "azami dusus cok yuksek"   # insan kararini kaydet

Yeniden oynatma modeli calistirmaz: kayittaki arac cagrilari ayni parametrelerle yeniden yapilir. Araclar deterministik
ve veri sabit oldugu icin ciktilar birebir ayni olmalidir; fark varsa raporlanir.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import _ortam  # noqa: F401
from econllm.araclar.kutu import AracKutusu
from econllm.ayarlar import IZ_DIZINI
from econllm.harness.iz import EpizodikBellek, simdi
from econllm.harness.kanit import KanitDerleyici
from econllm.harness.risk_kapisi import RiskKapisi

KARARLAR = ("KABUL", "DEGISTIR", "RED")


def iz_bul(ad: str) -> Path | None:
    yol = Path(ad)
    if yol.exists():
        return yol
    eslesen = sorted(IZ_DIZINI.rglob(f"*{ad}*.json"))
    return eslesen[0] if eslesen else None


def listele() -> None:
    for yol in sorted(IZ_DIZINI.rglob("*.json")):
        try:
            iz = json.loads(yol.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if "analiz_kimligi" not in iz:
            continue
        yanit, inceleme = iz.get("nihai_yanit") or {}, iz.get("insan_incelemesi") or {}
        print(f"{iz['analiz_kimligi']}  {yanit.get('eylem', '-'):32s} inceleme={inceleme.get('karar', '-'):9s} {iz['kullanici_istemi'][:70]}")


def main() -> int:
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("iz", nargs="?")
    ayrac.add_argument("--karar", choices=KARARLAR)
    ayrac.add_argument("--gerekce", default=None)
    secenek = ayrac.parse_args()
    if not secenek.iz:
        listele()
        return 0
    yol = iz_bul(secenek.iz)
    if yol is None:
        print(f"HATA: '{secenek.iz}' ile eslesen iz kaydi bulunamadi.", file=sys.stderr)
        return 1
    iz = json.loads(yol.read_text(encoding="utf-8"))
    print(f"Analiz: {iz['analiz_kimligi']}\nSoru: {iz['kullanici_istemi']}\nModel: {iz['model'].get('ad')} | sicaklik {iz['sicaklik']} | seed {iz['seed']}")
    print("Durumlar: " + " > ".join(f"{d['durum']}({d['sonuc']})" for d in iz["durumlar"]))
    kutu = AracKutusu()
    farkli = 0
    yeniden = []
    for c in iz["arac_cagrilari"]:
        # Durum izni olmayan ya da soru denetiminin reddettigi cagri hic calistirilmamistir; kayittaki ret aynen korunur.
        calistirildi = c["gecerli"] and (c["cikti"].get("ayrinti") or {}).get("kaynak") != "soru_denetimi"
        yeni = kutu.cagir(c["arac"], c["parametreler"]) if calistirildi else c["cikti"]
        ayni = yeni == c["cikti"]
        farkli += not ayni
        yeniden.append({**c, "cikti": yeni})
        print(f"  {c['no']}. [{c['durum']}] {c['arac']} {json.dumps(c['parametreler'], ensure_ascii=False)} -> {'AYNI' if ayni else 'FARKLI'}")
    # Soruya bagli ek kanitlar (or. MACD) izde kayitlidir; eski kayitlarda bu alan yoktur ve ek uretilmez.
    paket = iz["kanit_paketi"]
    kanit_ayni = KanitDerleyici().derle(yeniden, paket.get("soruya_bagli_ekler", []), paket.get("duzeltilen_retler_gizli", False)) == paket["tam"]
    kapi = RiskKapisi().degerlendir(yeniden, [i["mesaj"] for i in iz["kural_ihlalleri"] if "asamasi" in i["mesaj"]])
    kapi_ayni = kapi["kapi_durumu"] == (iz.get("risk_kapisi") or {}).get("kapi_durumu")
    print(f"Arac ciktilari: {len(yeniden) - farkli}/{len(yeniden)} birebir ayni | kanit paketi {'ayni' if kanit_ayni else 'FARKLI'} | "
          f"risk kapisi {kapi['kapi_durumu']} ({'ayni' if kapi_ayni else 'FARKLI'})")
    yanit = iz["nihai_yanit"]
    print(f"Kayitli sonuc: {yanit['eylem']} | taahhut edilen kanit: {[k['id'] for k in iz['kanit_paketi']['taahhut_edilen']]}")
    print(f"Insan incelemesi: {(iz.get('insan_incelemesi') or {}).get('karar')} - {(iz.get('insan_incelemesi') or {}).get('gerekce')}")
    if secenek.karar:
        iz["insan_incelemesi"] = {"karar": secenek.karar, "gerekce": secenek.gerekce, "inceleyen": "kullanici", "zaman": simdi()}
        yol.write_text(json.dumps(iz, ensure_ascii=False, indent=2), encoding="utf-8")
        EpizodikBellek().kaydet(iz)
        print(f"Insan karari kaydedildi: {secenek.karar} ({secenek.gerekce}); epizodik bellege islendi.")
    return 0 if not farkli and kanit_ayni and kapi_ayni else 2


if __name__ == "__main__":
    sys.exit(main())
