"""KAP'tan (Kamuyu Aydinlatma Platformu) finansal rapor aciklama zamanlarini indirir."""
from __future__ import annotations

import re
import time

import pandas as pd
import requests

from econllm.hatalar import DisServisHatasi

SIRKETLER_URL = "https://www.kap.org.tr/tr/bist-sirketler"
SORGU_URL = "https://www.kap.org.tr/tr/api/disclosure/members/byCriteria"
BASLIKLAR = {
    "Accept": "*/*",
    "Content-Type": "application/json",
    "Origin": "https://www.kap.org.tr",
    "Referer": "https://www.kap.org.tr/tr/bildirim-sorgu",
    "User-Agent": "Mozilla/5.0 (egitim amacli arastirma betigi)",
}
OID_DESENI = re.compile(
    r'\\"mkkMemberOid\\":\\"([^\\"]+)\\",'
    r'\\"kapMemberTitle\\":\\"[^\\"]+\\",'
    r'\\"relatedMemberTitle\\":\\"[^\\"]*\\",'
    r'\\"stockCode\\":\\"([^\\"]+)\\"'
)
SUTUNLAR = ["kod", "yil", "ceyrek", "donem_turu", "yayin_zamani", "bildirim_no", "konu", "gec_bildirim"]


class KapIndirici:
    """Hisse bazinda 'Finansal Rapor' bildirimlerinin yayin zamanlarini getirir."""

    AZAMI_DENEME = 6
    SINIR_BEKLEME = 45

    def __init__(self, bekleme_saniye: float = 4.0) -> None:
        self._oturum = requests.Session()
        self._oturum.headers.update(BASLIKLAR)
        self._oid_haritasi: dict[str, str] | None = None
        self._bekleme = bekleme_saniye

    def _oid(self, kod: str) -> str:
        if self._oid_haritasi is None:
            try:
                yanit = self._oturum.get(SIRKETLER_URL, timeout=30)
                yanit.raise_for_status()
            except requests.RequestException as hata:
                raise DisServisHatasi(f"KAP sirket listesi alinamadi: {hata}") from hata
            harita: dict[str, str] = {}
            for oid, kodlar in OID_DESENI.findall(yanit.text):
                for tek in kodlar.split(","):
                    if tek.strip():
                        harita[tek.strip()] = oid
            if not harita:
                raise DisServisHatasi("KAP sirket listesinden uye kimlikleri okunamadi (sayfa bicimi degismis olabilir).")
            self._oid_haritasi = harita
        if kod not in self._oid_haritasi:
            raise DisServisHatasi(f"{kod} icin KAP uye kimligi bulunamadi.")
        return self._oid_haritasi[kod]

    def indir(self, kod: str, baslangic: pd.Timestamp, bitis: pd.Timestamp) -> pd.DataFrame:
        """[baslangic, bitis] araliginda yayimlanan finansal rapor bildirimleri (yil yil sorgulanir)."""
        oid = self._oid(kod)
        kayitlar: list[dict] = []
        # KAP bir yildan uzun araligi reddediyor (HTTP 500); pencereler birer yilliktir.
        ilk = baslangic
        while ilk <= bitis:
            son = min(bitis, ilk + pd.DateOffset(years=1) - pd.Timedelta(days=1))
            kayitlar.extend(self._sorgula(kod, oid, ilk, son))
            time.sleep(self._bekleme)
            ilk = son + pd.Timedelta(days=1)
        tablo = pd.DataFrame(kayitlar, columns=SUTUNLAR).drop_duplicates(subset=["bildirim_no"])
        if tablo.empty:
            return tablo
        tablo = tablo[tablo["yayin_zamani"] <= bitis + pd.Timedelta(days=1)]
        return tablo.sort_values("yayin_zamani").reset_index(drop=True)

    def bildirimler(self, kod: str, baslangic: pd.Timestamp, bitis: pd.Timestamp, sinif: str = "ODA") -> list[dict]:
        """Bir bildirim sinifindaki (ODA = ozel durum aciklamasi) tum bildirimlerin ust verisi; haber katmani icin."""
        oid = self._oid(kod)
        kayitlar: list[dict] = []
        ilk = baslangic
        while ilk <= bitis:
            son = min(bitis, ilk + pd.DateOffset(years=1) - pd.Timedelta(days=1))
            for oge in self._ham_sorgu(kod, oid, ilk, son, sinif):
                if not isinstance(oge, dict) or not oge.get("publishDate") or not oge.get("disclosureIndex"):
                    continue
                yayin = pd.to_datetime(str(oge["publishDate"]), format="%d.%m.%Y %H:%M:%S")
                if yayin > bitis + pd.Timedelta(days=1):
                    continue
                kayitlar.append({"hisse": kod, "yayin_zamani": yayin.strftime("%Y-%m-%d %H:%M"),
                                 "baslik": str(oge.get("subject") or "").strip(), "ozet": str(oge.get("summary") or "").strip(),
                                 "bildirim_no": int(oge["disclosureIndex"]), "sinif": str(oge.get("disclosureClass") or sinif)})
            time.sleep(self._bekleme)
            ilk = son + pd.Timedelta(days=1)
        return kayitlar

    def _sorgula(self, kod: str, oid: str, ilk: pd.Timestamp, son: pd.Timestamp) -> list[dict]:
        veri = self._ham_sorgu(kod, oid, ilk, son, "FR")
        sonuc: list[dict] = []
        for oge in veri:
            if not isinstance(oge, dict) or oge.get("disclosureCategory") != "FR":
                continue
            yil, ceyrek, yayin = oge.get("year"), oge.get("period"), oge.get("publishDate")
            if yil is None or ceyrek is None or not yayin:
                continue
            sonuc.append(
                {
                    "kod": kod,
                    "yil": int(yil),
                    "ceyrek": int(ceyrek),
                    "donem_turu": str(oge.get("ruleType") or ""),
                    "yayin_zamani": pd.to_datetime(str(yayin), format="%d.%m.%Y %H:%M:%S"),
                    "bildirim_no": int(oge.get("disclosureIndex") or 0),
                    "konu": str(oge.get("subject") or ""),
                    "gec_bildirim": bool(oge.get("isLate")),
                }
            )
        return sonuc

    def _ham_sorgu(self, kod: str, oid: str, ilk: pd.Timestamp, son: pd.Timestamp, sinif: str) -> list:
        govde = {
            "fromDate": ilk.strftime("%Y-%m-%d"), "toDate": son.strftime("%Y-%m-%d"), "memberType": "IGS",
            "mkkMemberOidList": [oid], "disclosureClass": sinif, "subjectList": [],
            "isLate": "", "mainSector": "", "sector": "", "subSector": "", "marketOid": "",
            "index": "", "bdkReview": "", "bdkMemberOidList": [], "year": "", "term": "",
            "ruleType": "", "period": "", "fromSrc": False, "srcCategory": "", "disclosureIndexList": [],
        }
        try:
            yanit = self._oturum.post(SORGU_URL, json=govde, timeout=40)
            for deneme in range(1, self.AZAMI_DENEME):
                if yanit.status_code != 429:
                    break
                print(f"    KAP istek siniri; {self.SINIR_BEKLEME} sn bekleniyor ({deneme}/{self.AZAMI_DENEME - 1})...")
                time.sleep(self.SINIR_BEKLEME)
                yanit = self._oturum.post(SORGU_URL, json=govde, timeout=40)
            yanit.raise_for_status()
            veri = yanit.json()
        except (requests.RequestException, ValueError) as hata:
            raise DisServisHatasi(f"{kod} icin KAP bildirim sorgusu basarisiz ({ilk.year}): {hata}") from hata
        if not isinstance(veri, list):
            raise DisServisHatasi(f"{kod} icin KAP beklenmeyen yanit dondurdu ({ilk.year}).")
        return veri
