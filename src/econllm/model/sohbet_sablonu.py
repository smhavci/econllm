"""Qwen3 (ChatML) sohbet sablonu: mesajlari modelin gordugu duz metne cevirir.

Qwen/Qwen3-4B-Instruct-2507 'tokenizer_config.json' icindeki chat_template'in birebir Python karsiligidir.
Hem egitimde (Colab) hem calisma zamaninda (Ollama, ham istem) AYNI fonksiyon kullanilir; boylece modelin
egitimde gordugu metin ile kullanimda gordugu metin harfi harfine aynidir. Yalniz standart kutuphane kullanir.
"""
from __future__ import annotations

import json
import re
from typing import Any

BASLA, BITIR = "<|im_start|>", "<|im_end|>"
ARAC_BASLIGI = ("# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
                "You are provided with function signatures within <tools></tools> XML tags:\n<tools>")
ARAC_SONU = ("\n</tools>\n\nFor each function call, return a json object with function name and arguments within "
             "<tool_call></tool_call> XML tags:\n<tool_call>\n{\"name\": <function-name>, \"arguments\": <args-json-object>}\n"
             "</tool_call>" + BITIR + "\n")
CAGRI_DESENI = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)


def _json(nesne: Any) -> str:
    return json.dumps(nesne, ensure_ascii=False)


def asistan_govdesi(mesaj: dict[str, Any]) -> str:
    """Asistan mesajinin, '<|im_start|>assistant\\n' sonrasinda uretilen kismi (bitis isareti dahil)."""
    icerik = mesaj.get("content") or ""
    parcalar = [icerik]
    for sira, cagri in enumerate(mesaj.get("tool_calls") or []):
        islev = cagri.get("function", cagri)
        if sira > 0 or icerik:
            parcalar.append("\n")
        parcalar.append('<tool_call>\n{"name": "' + islev["name"] + '", "arguments": ' + _json(islev["arguments"]) + "}\n</tool_call>")
    return "".join(parcalar) + BITIR + "\n"


def istem_olustur(mesajlar: list[dict[str, Any]], araclar: list[dict[str, Any]] | None = None) -> str:
    """Mesajlari, asistanin siradaki yanitini bekleyen ham isteme cevirir."""
    cikti: list[str] = []
    sistem = mesajlar[0]["content"] if mesajlar and mesajlar[0]["role"] == "system" else None
    if araclar:
        cikti.append(BASLA + "system\n" + (sistem + "\n\n" if sistem is not None else "") + ARAC_BASLIGI)
        cikti.extend("\n" + _json(arac) for arac in araclar)
        cikti.append(ARAC_SONU)
    elif sistem is not None:
        cikti.append(BASLA + "system\n" + sistem + BITIR + "\n")
    for sira, mesaj in enumerate(mesajlar):
        rol, icerik = mesaj["role"], mesaj.get("content") or ""
        if rol == "user" or (rol == "system" and sira > 0):
            cikti.append(BASLA + rol + "\n" + icerik + BITIR + "\n")
        elif rol == "assistant":
            cikti.append(BASLA + "assistant\n" + asistan_govdesi(mesaj))
        elif rol == "tool":
            if sira == 0 or mesajlar[sira - 1]["role"] != "tool":
                cikti.append(BASLA + "user")
            cikti.append("\n<tool_response>\n" + icerik + "\n</tool_response>")
            if sira == len(mesajlar) - 1 or mesajlar[sira + 1]["role"] != "tool":
                cikti.append(BITIR + "\n")
    cikti.append(BASLA + "assistant\n")
    return "".join(cikti)


def yaniti_coz(metin: str) -> tuple[str, list[dict[str, Any]], int]:
    """Model ciktisini (icerik, arac cagrilari, bozuk cagri sayisi) olarak cozer."""
    metin = metin.replace(BITIR, "")
    cagrilar: list[dict[str, Any]] = []
    bozuk = 0
    for ham in CAGRI_DESENI.findall(metin):
        try:
            nesne = json.loads(ham)
        except ValueError:
            bozuk += 1
            continue
        if isinstance(nesne, dict) and isinstance(nesne.get("name"), str) and isinstance(nesne.get("arguments", {}), dict):
            cagrilar.append({"ad": nesne["name"], "parametreler": nesne.get("arguments", {})})
        else:
            bozuk += 1
    if "<tool_call>" in metin and not CAGRI_DESENI.search(metin):
        bozuk += 1
    return CAGRI_DESENI.sub("", metin).strip(), cagrilar, bozuk
