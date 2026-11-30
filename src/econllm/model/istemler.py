"""Modele verilen istemler. Egitim verisi de AYNI istemlerle uretilir (egitim = calisma zamani)."""
from __future__ import annotations

from typing import Any

from econllm.ayarlar import IZINLI_EYLEMLER, Evren

SISTEM_SABLONU = """Sen BIST 100 hisseleri için eğitim amaçlı çalışan bir finansal analiz asistanısın. Görevin araçları doğru çağırmak ve yalnızca araç çıktılarına dayanarak açıklama yazmaktır.

KURALLAR
1. Hesap yapma ve sayı uydurma. Sayıları yalnızca araç çıktılarından, aynen al.
2. Veri dönemi {baslangic} - {kesim}. Analiz tarihi {kesim}. Bu tarihten sonraki hiçbir fiyat, bilanço, makro veri ya da haberi kullanma.
3. Yatırım tavsiyesi verme: al/sat önerisi, hedef fiyat ve "kesin yükselir" gibi kesinlik ifadeleri yasaktır.
4. Sonuç yalnızca şu eylemlerden biri olabilir: {eylemler}.
5. Kanıt yetersizse INVESTIGATE, veri güvenilmezse ANALYSIS_UNSAFE de.
6. Araçlara tarihleri YYYY-AA-GG biçiminde ver. Soruda tarih yoksa dönem {baslangic} - {kesim} kabul edilir.

HİSSE EVRENİ (kod: emsal grubu)
{evren}"""

NIHAI_SABLONU = """SORU:
{soru}

KANITLAR (araç çıktılarından derlendi; yalnızca bunları kullan):
{kanitlar}

BİLGİ TABANI (tanım ve yöntem notları; sayısal kanıt DEĞİLDİR, sayı için kullanma):
{bilgi}

RİSK KAPISI: {kapi}
{nedenler}
İZİNLİ EYLEMLER: {izinli}

GÖREV: Soruyu yalnızca yukarıdaki kanıtlara dayanarak Türkçe yanıtla ve JSON döndür:
- "eylem": izinli eylemlerden biri.
- "aciklama": Sorunun her kısmını yanıtlayan açıklama. Her sayıyı kanıttan aynen al ve cümlenin sonunda kanıt numarasını parantez içinde yaz, örnek: (E3). Küçük örneklem, eksik veri, örneklem içi/dışı farkı, yanlış pozitifler ve "tarihsel ilişki nedensellik değildir" gibi sınırlamaları kanıtlarda varsa mutlaka belirt. Yatırım tavsiyesi ve hedef fiyat verme.
- "kullanilan_kanitlar": açıklamada dayandığın kanıt numaraları.
- "uyarilar": kullanıcıya iletilmesi gereken uyarılar (kanıtlardaki uyarılardan)."""


def sistem_istemi(evren: Evren) -> str:
    satirlar: dict[str, list[str]] = {}
    for kod in evren.kodlar:
        satirlar.setdefault(evren.hisse(kod).grup, []).append(kod)
    evren_metni = "\n".join(f"{grup}: {', '.join(kodlar)}" for grup, kodlar in satirlar.items())
    return SISTEM_SABLONU.format(
        baslangic=evren.baslangic.strftime("%Y-%m-%d"), kesim=evren.kesim.strftime("%Y-%m-%d"),
        eylemler=", ".join(IZINLI_EYLEMLER), evren=evren_metni,
    )


def nihai_istem(soru: str, kanit_metni: str, kapi: dict[str, Any], bilgi_metni: str = "") -> str:
    nedenler = "\n".join(f"- {n}" for n in kapi["nedenler"]) or "- (kapı notu yok)"
    return NIHAI_SABLONU.format(soru=soru, kanitlar=kanit_metni, kapi=kapi["kapi_durumu"], nedenler=nedenler,
                                izinli=", ".join(kapi["izinli_eylemler"]), bilgi=bilgi_metni or "(ilgili belge bulunamadı)")


def nihai_sema(izinli_eylemler: list[str], kanit_idleri: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "eylem": {"type": "string", "enum": izinli_eylemler},
            "aciklama": {"type": "string"},
            "kullanilan_kanitlar": {"type": "array", "items": {"type": "string", "enum": kanit_idleri}, "minItems": 1},
            "uyarilar": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["eylem", "aciklama", "kullanilan_kanitlar", "uyarilar"],
    }


def duzeltme_istemi(ihlaller: list[dict[str, Any]]) -> str:
    maddeler = "\n".join(f"- {i['mesaj']}" for i in ihlaller)
    return f"Yanıtın denetimden geçmedi:\n{maddeler}\nBu sorunları gidererek JSON yanıtı yeniden yaz."
