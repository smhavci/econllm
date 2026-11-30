"""build_evidence_bundle: bir analizin tam ve taahhut edilen kanit kumelerini kayittan getirir."""
from __future__ import annotations

from typing import Any

from econllm.araclar.ortak import Arac
from econllm.harness.iz import iz_oku


class BuildEvidenceBundle(Arac):
    ad = "build_evidence_bundle"
    aciklama = (
        "Kayitli bir analizin kanit paketini getirir: gozlenen tum kanitlar (tam kume) ve sonucu gerekcelendirmek icin "
        "kullanilan kanitlar (taahhut edilen kume). Canli analizde bu paket BUILD_EVIDENCE durumunda harness tarafindan derlenir."
    )
    sema = {
        "type": "object",
        "properties": {"analysis_id": {"type": "string", "description": "Analiz kimligi (iz kaydindaki 'analiz_kimligi')."}},
        "required": ["analysis_id"],
    }

    def calistir(self, analysis_id: str, **_: Any) -> dict[str, Any]:
        iz = iz_oku(str(analysis_id))
        paket = iz["kanit_paketi"]
        return {
            "arac": self.ad, "analiz_kimligi": iz["analiz_kimligi"], "soru": iz["kullanici_istemi"],
            "tam_kanit_sayisi": len(paket["tam"]), "taahhut_edilen_kanit_sayisi": len(paket["taahhut_edilen"]),
            "tam_kanit_kumesi": paket["tam"], "taahhut_edilen_kanit_kumesi": paket["taahhut_edilen"],
            "analitik_durum": (iz.get("nihai_yanit") or {}).get("eylem"),
            "risk_kapisi": (iz.get("risk_kapisi") or {}).get("kapi_durumu"),
        }
