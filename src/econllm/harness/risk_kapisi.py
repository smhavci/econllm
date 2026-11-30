"""Risk ve veri kalite kapisi: analiz guvenli mi, hangi eylem etiketlerine izin var?"""
from __future__ import annotations

from typing import Any

from econllm.araclar.ortak import AZ_ORNEK_ESIGI

TEMEL_EYLEMLER = ["HOLD", "WATCH", "INVESTIGATE", "REJECT_SIGNAL", "ANALYSIS_UNSAFE"]
# Aday etiketi icin: (senaryo araci, gerekli backtest stratejisi ya da None = herhangi bir backtest)
ADAY_KOSULLARI = {
    "POTENTIAL_CATCH_UP_CANDIDATE": ("rank_sector_relative_strength", "sector_laggard_catch_up"),
    "TECHNICAL_REVERSAL_CANDIDATE": ("detect_reversal_events", "technical_event"),
    "FUNDAMENTAL_IMPROVEMENT_CANDIDATE": ("calculate_fundamental_change", None),
}
ANALIZ_ARACLARI = {
    "calculate_indicators", "find_support_resistance", "rank_sector_relative_strength", "test_weekday_pattern",
    "detect_reversal_events", "get_fundamental_metrics", "calculate_fundamental_change", "get_macro_context",
    "get_news_events", "get_speech_features",
}


class RiskKapisi:
    """Deterministik kapi. Cikti: kapi durumu, nedenler ve modelin secebilecegi eylemler."""

    def degerlendir(self, cagrilar: list[dict[str, Any]], ihlaller: list[str]) -> dict[str, Any]:
        basarili = [c for c in cagrilar if c["gecerli"] and not c["cikti"].get("hata")]
        hatali = [c for c in cagrilar if not c["gecerli"] or c["cikti"].get("hata")]
        kalite = next((c["cikti"] for c in basarili if c["arac"] == "check_data_quality"), None)
        analiz = [c for c in basarili if c["arac"] in ANALIZ_ARACLARI]
        backtestler = [c["cikti"] for c in basarili if c["arac"] == "run_backtest"]
        nedenler: list[str] = []

        if kalite is None:
            nedenler.append("Zorunlu veri kalite kontrolu (check_data_quality) basariyla calismadi.")
            return self._sonuc("HARD_BLOCK", nedenler, ["ANALYSIS_UNSAFE"])
        if kalite["kapi_sonucu"] == "HARD_BLOCK":
            nedenler.append("Veri kalite kontrolu sert engel verdi: " + " | ".join(kalite["sert_engeller"]))
            return self._sonuc("HARD_BLOCK", nedenler, ["ANALYSIS_UNSAFE"])
        if any(c["cikti"].get("kategori") == "kesim_tarihi" for c in hatali):
            nedenler.append("Kesim tarihinden (veri sonu) sonrasina ait veri istendi; bu veri kullanilamaz.")
        if not analiz:
            nedenler.append("Hicbir analiz araci basarili sonuc vermedi; sonuc icin kanit yok.")
            return self._sonuc("ANALYSIS_UNSAFE", nedenler, ["ANALYSIS_UNSAFE", "INVESTIGATE"])

        nedenler += [f"Arac hatasi: {c['arac']} - {c['cikti'].get('mesaj', '')}" for c in hatali]
        nedenler += ihlaller
        uyari_sayisi = sum(len(c["cikti"].get("uyarilar", [])) for c in basarili)
        if kalite["kapi_sonucu"] != "PASS":
            nedenler.append(f"Veri kalite kontrolu: {kalite['kapi_sonucu']}.")

        izinli = list(TEMEL_EYLEMLER)
        araclar = {c["arac"] for c in analiz}
        for etiket, (senaryo_araci, strateji) in ADAY_KOSULLARI.items():
            uygun = [b for b in backtestler if strateji is None or b.get("strateji") == strateji]
            if senaryo_araci not in araclar:
                continue
            if not uygun:
                nedenler.append(f"{etiket} icin gecmis testi (run_backtest) yapilmadi; bu etiket kullanilamaz.")
                continue
            if self._ornek_sayisi(uygun[-1]) < AZ_ORNEK_ESIGI:
                nedenler.append(f"{etiket} icin gecmis testindeki olay sayisi {AZ_ORNEK_ESIGI} altinda; bu etiket kullanilamaz.")
                continue
            izinli.append(etiket)

        if hatali or kalite["kapi_sonucu"] == "INVESTIGATE":
            durum = "INVESTIGATE"
        elif uyari_sayisi or nedenler:
            durum = "PASS_WITH_WARNINGS"
        else:
            durum = "PASS"
        return self._sonuc(durum, nedenler, izinli, uyari_sayisi)

    @staticmethod
    def _ornek_sayisi(backtest: dict[str, Any]) -> int:
        return int(backtest.get("olay_sayisi", backtest.get("sinyal_sayisi", 0)) or 0)

    @staticmethod
    def _sonuc(durum: str, nedenler: list[str], izinli: list[str], uyari_sayisi: int = 0) -> dict[str, Any]:
        return {"kapi_durumu": durum, "nedenler": nedenler, "izinli_eylemler": izinli, "arac_uyari_sayisi": uyari_sayisi}
