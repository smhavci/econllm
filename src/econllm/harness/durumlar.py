"""Durum makinesi tanimi (odev PDF'i bolum 23): durum sirasi, asamalar ve arac izinleri."""
from __future__ import annotations

from dataclasses import dataclass

DURUM_SIRASI = [
    "START", "SELECT_UNIVERSE", "LOAD_MARKET_DATA", "CHECK_DATA_QUALITY", "CALCULATE_TECHNICALS",
    "RUN_SECTOR_RELATIVE_ANALYSIS", "RUN_PATTERN_AND_REVERSAL_ANALYSIS", "LOAD_FUNDAMENTALS",
    "LOAD_MACRO_CONTEXT", "LOAD_NEWS_AND_SPEECH_CONTEXT", "BUILD_EVIDENCE", "PREVIEW_STRATEGIES",
    "RUN_BACKTEST", "RISK_GATE", "GENERATE_EXPLANATION", "HUMAN_REVIEW", "LOG_AND_CLOSE",
]

# Her arac tam olarak bir durumda cagrilabilir.
ARAC_DURUMU = {
    "get_stock_history": "LOAD_MARKET_DATA",
    "get_index_history": "LOAD_MARKET_DATA",
    "check_data_quality": "CHECK_DATA_QUALITY",
    "calculate_indicators": "CALCULATE_TECHNICALS",
    "find_support_resistance": "CALCULATE_TECHNICALS",
    "rank_sector_relative_strength": "RUN_SECTOR_RELATIVE_ANALYSIS",
    "test_weekday_pattern": "RUN_PATTERN_AND_REVERSAL_ANALYSIS",
    "detect_reversal_events": "RUN_PATTERN_AND_REVERSAL_ANALYSIS",
    "get_fundamental_metrics": "LOAD_FUNDAMENTALS",
    "calculate_fundamental_change": "LOAD_FUNDAMENTALS",
    "get_macro_context": "LOAD_MACRO_CONTEXT",
    "get_news_events": "LOAD_NEWS_AND_SPEECH_CONTEXT",
    "get_speech_features": "LOAD_NEWS_AND_SPEECH_CONTEXT",
    "build_evidence_bundle": "BUILD_EVIDENCE",
    "run_backtest": "RUN_BACKTEST",
}


ANALIZ_TAMAM = "ANALIZ_TAMAM"
GECMIS_TESTI_YOK = "GECMIS_TESTI_GEREKMIYOR"


@dataclass(frozen=True)
class Asama:
    """Modelin tek bir yanitla araclarini sectigi durum grubu."""

    ad: str
    durumlar: tuple[str, ...]
    zorunlu_araclar: tuple[str, ...]
    yonerge: str
    azami_tur: int = 1          # model bu asamada en cok kac kez arac secebilir
    devam_yonergesi: str = ""   # cok turlu asamada her turdan sonra sorulan soru
    bitis_sozu: str = ""        # modelin "bu asamada baska arac gerekmiyor" beyani

    @property
    def araclar(self) -> list[str]:
        return [arac for arac, durum in ARAC_DURUMU.items() if durum in self.durumlar and arac != "build_evidence_bundle"]


ASAMALAR = [
    Asama(
        ad="veri_ve_kalite",
        durumlar=("SELECT_UNIVERSE", "LOAD_MARKET_DATA", "CHECK_DATA_QUALITY"),
        zorunlu_araclar=("check_data_quality",),
        yonerge=(
            "[ASAMA 1 - VERI VE KALITE] Sorudaki hisseleri ve tarih araligini belirle. check_data_quality aracini "
            "bu hisseler ve donem icin cagir (ZORUNLU). Soru bilanco iceriyorsa needs_fundamentals=true ver."
        ),
    ),
    Asama(
        ad="analiz",
        durumlar=("CALCULATE_TECHNICALS", "RUN_SECTOR_RELATIVE_ANALYSIS", "RUN_PATTERN_AND_REVERSAL_ANALYSIS",
                  "LOAD_FUNDAMENTALS", "LOAD_MACRO_CONTEXT", "LOAD_NEWS_AND_SPEECH_CONTEXT"),
        zorunlu_araclar=(),
        yonerge=(
            "[ASAMA 2 - ANALIZ] Soruyu cevaplamak icin gereken hesap araclarini, dogru hisse ve dogru tarih "
            "araligiyla cagir. Gereksiz arac cagirma."
        ),
        azami_tur=3,
        devam_yonergesi=(
            "[ASAMA 2 - DEVAM] Yukaridaki sonuclara gore soruyu cevaplamak icin baska analiz araci gerekiyorsa cagir "
            "(or. geride kalan hissenin bilancosu ve makro baglam). Gerekmiyorsa yalnizca ANALIZ_TAMAM yaz."
        ),
        bitis_sozu=ANALIZ_TAMAM,
    ),
    Asama(
        ad="backtest",
        durumlar=("PREVIEW_STRATEGIES", "RUN_BACKTEST"),
        zorunlu_araclar=(),
        yonerge=(
            "[ASAMA 3 - GECMIS TESTI] Bir hisse icin aday etiketi (..._CANDIDATE) verilecekse ya da bir kuralin gecmiste "
            "calisip calismadigi soruluyorsa run_backtest aracini cagir. Gecmis testi gerekmiyorsa arac cagirmadan "
            "yalnizca GECMIS_TESTI_GEREKMIYOR yaz."
        ),
        bitis_sozu=GECMIS_TESTI_YOK,
    ),
]

ASAMA_SONRASI_DURUMLAR = ("BUILD_EVIDENCE", "RISK_GATE", "GENERATE_EXPLANATION", "HUMAN_REVIEW", "LOG_AND_CLOSE")


def durum_sirasi(durum: str) -> int:
    return DURUM_SIRASI.index(durum)
