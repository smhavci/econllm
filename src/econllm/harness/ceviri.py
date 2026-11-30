"""Ingilizce sorulan soruda, denetimden gecmis Turkce aciklamanin Ingilizce cevirisi.

Model Turkce soru-cevap verisiyle egitildi ve aciklamayi Turkce yazar. Soru Ingilizceyse ayni yerel model, onaylanmis
aciklamayi Ingilizceye cevirir. Ceviri analizin bir parcasi degildir: arac cagrilari, kanitlar, etiket ve denetimler
ceviriden once tamamlanir ve degismez. Ceviri her zaman Turkce asil metnin yaninda gosterilir; cevirideki sayilar ve
kanit atiflari Turkce metinle karsilastirilir ve saptanan her fark ceviriyle birlikte acikca bildirilir. Ceviri farki
analizin bir kural ihlali degildir: denetimden gecen ve esas alinan metin Turkce olandir.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from econllm.harness.dogrulayici import json_coz

INGILIZCE_SOZLER = frozenset(
    "the is are was were did does do how what which when where who why in of and to with between over after before "
    "during from at on for it this that these those has have had can could should would will than there their".split())
TURKCE_HARF = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
ASGARI_INGILIZCE_SOZ = 3
AZAMI_CEVIRI_DENEMESI = 2
# Kontrol sisteminin (modelin degil) nihai yanita ekledigi uyarilar ve sabit Ingilizce karsiliklari.
HARNESS_UYARILARI = (
    (re.compile(r"^Modelin açıklamasındaki (\d+) cümle araç çıktılarıyla ya da seçilen etiketle çeliştiği için gösterilmedi"),
     "{0} sentence(s) of the model's explanation contradicted the tool outputs or the chosen label and are not shown "
     "(details in the Verification tab)."),
    (re.compile(r"^Soruda geçmeyen hisse için araç çağrısı engellendi"),
     "A tool call for a stock that is not named in the question was blocked; no analysis was made."),
)
SAYI = re.compile(r"-?\d+(?:[.,]\d+)?")
KANIT_ATFI = re.compile(r"\bE\d+\b")
CEVIRI_ISTEMI = (
    "You are a translator. Translate the Turkish financial analysis text and its warnings into English. "
    "Keep every number, date, percentage, ticker code, capital-letter label (for example INVESTIGATE) and evidence reference "
    "such as (E5) exactly as written. Keep dates and months in their numeric form (2026-08 stays 2026-08, never 'August 2026') "
    "and never spell a number out in words. Do not add, remove, round or reinterpret anything. Use these terms: FAVÖK = EBITDA, "
    "Net Borç/FAVÖK = Net Debt/EBITDA, isabet = hit rate, yanlış pozitif = false positive, geçmiş testi = backtest, "
    "örneklem içi/dışı = in-sample/out-of-sample, KAP stays KAP; 'MACD sinyal çizgisinin altında/üstünde' means "
    "'MACD is below/above its signal line'. Return JSON with the fields "
    "'explanation' (the translated text) and 'warnings' (the translated warnings, same order and count)."
)
CEVIRI_SEMASI = {
    "type": "object",
    "properties": {"explanation": {"type": "string"}, "warnings": {"type": "array", "items": {"type": "string"}}},
    "required": ["explanation", "warnings"],
}


def ingilizce_mi(soru: str) -> bool:
    """Soru Ingilizce mi? Turkce'ye ozgu harf yoksa ve yeterince Ingilizce islev sozcugu varsa evet."""
    if TURKCE_HARF.search(soru):
        return False
    sozler = re.findall(r"[a-z]+", soru.lower())
    return sum(soz in INGILIZCE_SOZLER for soz in sozler) >= ASGARI_INGILIZCE_SOZ


class AciklamaCevirmeni:
    """Onaylanmis aciklamayi yerel modelle cevirir ve ceviriyi kaynak metinle karsilastirir."""

    def __init__(self, model: Any) -> None:
        self.model = model

    def cevir(self, yanit: dict[str, Any], iz: Any) -> dict[str, Any]:
        """Ceviri kaydini dondurur: metinler ve kaynakla saptanan farklar. Model cagrisi ize 'ceviri' asamasiyla yazilir."""
        aciklama, tum_uyarilar = str(yanit.get("aciklama", "")), [str(u) for u in yanit.get("uyarilar", [])]
        # Kontrol sisteminin kendi yazdigi uyarilar modele cevirtilmez; sabit Ingilizce karsiliklari kullanilir.
        sabit = {sira: self._sabit_karsilik(u) for sira, u in enumerate(tum_uyarilar)}
        uyarilar = [u for sira, u in enumerate(tum_uyarilar) if sabit[sira] is None]
        sonuc = self._modelle_cevir(aciklama, uyarilar, iz)
        if "uyarilar" in sonuc and len(sonuc["uyarilar"]) == len(uyarilar):
            cevrilen = iter(sonuc["uyarilar"])
            sonuc["uyarilar"] = [sabit[sira] if sabit[sira] is not None else next(cevrilen) for sira in range(len(tum_uyarilar))]
        return sonuc

    @staticmethod
    def _sabit_karsilik(uyari: str) -> str | None:
        for desen, sablon in HARNESS_UYARILARI:
            eslesme = desen.search(uyari)
            if eslesme:
                return sablon.format(*eslesme.groups())
        return None

    def _modelle_cevir(self, aciklama: str, uyarilar: list[str], iz: Any) -> dict[str, Any]:
        mesajlar = [{"role": "system", "content": CEVIRI_ISTEMI},
                    {"role": "user", "content": json.dumps({"explanation": aciklama, "warnings": uyarilar}, ensure_ascii=False)}]
        son: dict[str, Any] | None = None
        for deneme in range(1, AZAMI_CEVIRI_DENEMESI + 1):
            ham = self.model.sor(mesajlar, sema=CEVIRI_SEMASI)
            iz.llm("ceviri", list(mesajlar), [], ham)
            cozulen = json_coz(ham.icerik)
            if not isinstance(cozulen, dict) or not isinstance(cozulen.get("explanation"), str) or not isinstance(cozulen.get("warnings"), list):
                ipucu = "it was not valid JSON with the fields 'explanation' and 'warnings'"
            else:
                ceviri, ceviri_uyarilari = cozulen["explanation"].strip(), [str(u).strip() for u in cozulen["warnings"]]
                farklar = self.farklar(aciklama, uyarilar, ceviri, ceviri_uyarilari)
                son = {"dil": "en", "gecti": not farklar, "deneme": deneme, "aciklama": ceviri, "uyarilar": ceviri_uyarilari, "farklar": farklar}
                if not farklar:
                    return son
                ipucu = "; ".join(f["mesaj"] for f in farklar)
            # Kaynakla birebir uyusmayan ceviri icin modele neyin tutmadigi bildirilir ve bir kez daha denenir.
            mesajlar += [{"role": "assistant", "content": ham.icerik},
                         {"role": "user", "content": f"The translation does not match the source: {ipucu}. Translate the same source "
                                                     "again and copy every number and every evidence reference exactly."}]
        # Son ceviri, saptanan farklarla birlikte doner: analiz Turkce metinle tamamlanmistir, ceviri yalniz yardimci gosterimdir.
        return son or {"dil": "en", "gecti": False, "deneme": AZAMI_CEVIRI_DENEMESI, "farklar": [],
                       "neden": "The model did not return a readable translation (output limit or format)."}

    @staticmethod
    def farklar(aciklama: str, uyarilar: list[str], ceviri: str, ceviri_uyarilari: list[str]) -> list[dict[str, Any]]:
        """Ceviri ile onaylanmis kaynak arasinda saptanan farklar; bos liste = sayilar ve kanit atiflari birebir ayni."""
        bulunan: list[dict[str, Any]] = []
        if not ceviri:
            bulunan.append({"tur": "empty", "eksik": [], "fazla": [], "mesaj": "the translation is empty"})
        if len(ceviri_uyarilari) != len(uyarilar):
            bulunan.append({"tur": "warnings", "eksik": [], "fazla": [],
                            "mesaj": f"the source has {len(uyarilar)} warning(s), the translation has {len(ceviri_uyarilari)}"})
        kaynak, hedef = " ".join([aciklama, *uyarilar]), " ".join([ceviri, *ceviri_uyarilari])
        atifsiz = (KANIT_ATFI.sub(" ", kaynak), KANIT_ATFI.sub(" ", hedef))
        for tur, ad, desen, (k_metin, h_metin) in (("references", "evidence reference(s)", KANIT_ATFI, (kaynak, hedef)),
                                                   ("numbers", "number(s)", SAYI, atifsiz)):
            # Ondalik ayiraci ceviride degisebilir (15,05 -> 15.05); karsilastirma noktaya indirgenerek yapilir.
            k = Counter(s.replace(",", ".") for s in desen.findall(k_metin))
            h = Counter(s.replace(",", ".") for s in desen.findall(h_metin))
            if k != h:
                eksik, fazla = sorted((k - h).elements()), sorted((h - k).elements())
                parcalar = ([f"missing in the translation: {', '.join(eksik)}"] if eksik else []) + \
                           ([f"only in the translation: {', '.join(fazla)}"] if fazla else [])
                bulunan.append({"tur": tur, "eksik": eksik, "fazla": fazla, "mesaj": f"{ad} — {'; '.join(parcalar)}"})
        return bulunan
