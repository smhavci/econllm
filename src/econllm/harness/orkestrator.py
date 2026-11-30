"""Durumlu ajan cercevesinin ana akisi: durumlari sirayla yurutur, modeli ve araclari denetler."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from econllm.araclar.kutu import AracKutusu
from econllm.harness.ceviri import AciklamaCevirmeni, ingilizce_mi
from econllm.harness.dogrulayici import YanitDogrulayici, json_coz
from econllm.harness.yargi_denetimi import YargiDenetcisi
from econllm.harness.durumlar import ARAC_DURUMU, ASAMALAR, Asama, durum_sirasi
from econllm.harness.iz import EpizodikBellek, IzKaydi, analiz_kimligi, simdi
from econllm.harness.kanit import KanitDerleyici
from econllm.harness.risk_kapisi import RiskKapisi
from econllm.harness.soru_denetimi import SoruDenetcisi
from econllm.hatalar import EconHata
from econllm.model.istemci import YerelModel
from econllm.model.istemler import duzeltme_istemi, nihai_istem, nihai_sema, sistem_istemi
from econllm.rag.arama import BilgiTabani

AZAMI_YANIT_DENEMESI = 3
TARIH_PARAMETRELERI = ("start", "end", "oos_start", "oos_end")
Inceleyen = Callable[[dict[str, Any]], dict[str, Any]]


def inceleme_bekliyor(_: dict[str, Any]) -> dict[str, Any]:
    """Etkilesimsiz calismada insan incelemesi 'bekliyor' olarak kaydedilir; karar sonradan girilir."""
    return {"karar": "BEKLIYOR", "gerekce": None, "inceleyen": None}


class Orkestrator:
    """Tek bir soruyu START'tan LOG_AND_CLOSE'a kadar yurutur."""

    def __init__(self, model: YerelModel | None = None, kutu: AracKutusu | None = None,
                 inceleyen: Inceleyen = inceleme_bekliyor, bellek: EpizodikBellek | None = None,
                 iz_dizini: Path | None = None, gozlemci: Callable[[dict[str, Any]], None] | None = None,
                 ceviri_acik: bool = False) -> None:
        self.iz_dizini = iz_dizini
        # Ceviri yalniz kullaniciya gosterim yapan yollarda (arayuz, soru_sor, senaryo kayitlari) acilir. Olcum, egitim
        # verisi ve deney betiklerinde kapalidir: sureleri, cagri sayilarini ve betikli modelleri etkilememesi icin.
        self.ceviri_acik = ceviri_acik
        # Gozlemci, analiz baslarken canli iz sozlugunu alir (or. arayuzun ilerlemeyi gostermesi icin); akisi degistirmez.
        self.gozlemci = gozlemci
        self.model = model or YerelModel()
        self.kutu = kutu or AracKutusu()
        self.inceleyen = inceleyen
        self.bellek = bellek
        self.derleyici = KanitDerleyici()
        self.bilgi_tabani = BilgiTabani()
        self.kapi = RiskKapisi()
        self.dogrulayici = YanitDogrulayici(self.kutu.depo.kesim)
        self.yargi_denetcisi = YargiDenetcisi()
        self.cevirmen = AciklamaCevirmeni(self.model)

    def calistir(self, soru: str) -> dict[str, Any]:
        sistem = sistem_istemi(self.kutu.depo.evren)
        iz = IzKaydi(analiz_kimligi(soru), soru, sistem, self.model.kimlik(), self.model.ayarlar.secenekler())
        iz.veri["arac_erisimi"] = getattr(self.kutu, "ERISIM", "dogrudan (surec ici AracKutusu)")
        if self.gozlemci is not None:
            self.gozlemci(iz.veri)
        iz.durum("START", "tamam")
        mesajlar: list[dict[str, Any]] = [{"role": "system", "content": sistem}]
        ihlaller: list[str] = []
        denetci = SoruDenetcisi(self.kutu.depo.evren, soru)
        # Soruda adi gecen ek gostergeler (or. MACD) kanit cumlelerine eklenir; hangileri oldugu ize yazilir (yeniden oynatma icin).
        ekler = self.derleyici.soru_ekleri(soru)
        iz.veri["kanit_paketi"]["soruya_bagli_ekler"] = ekler
        iz.veri["kanit_paketi"]["duzeltilen_retler_gizli"] = True
        kapsam_disi = False
        try:
            for sira, asama in enumerate(ASAMALAR):
                yonerge = asama.yonerge if sira else f"{soru}\n\n{asama.yonerge}"
                mesajlar.append({"role": "user", "content": yonerge})
                self._asama(asama, mesajlar, iz, ihlaller, denetci, ekler)
                if asama.ad == "veri_ve_kalite" and denetci.reddedilen_hisseler and not self._kalite_calisti(iz):
                    # Model soruda olmayan hisselerde israr etti: kalite kontrolu hic calismadi, analize girilmez.
                    kapsam_disi = True
                    for engellenen in ASAMALAR[sira + 1:]:
                        for durum in engellenen.durumlar:
                            iz.durum(durum, "engellendi", not_="soruda gecmeyen hisse icin arac cagrisi")
                    break
                if asama.ad == "veri_ve_kalite" and self._sert_engel(iz):
                    # Kalite kapisi sert engel verdi: analiz ve gecmis testi durumlarina girilmez.
                    for engellenen in ASAMALAR[sira + 1:]:
                        for durum in engellenen.durumlar:
                            iz.durum(durum, "engellendi", not_="check_data_quality HARD_BLOCK")
                    break
                if asama.ad == "analiz":
                    iz.veri["kanit_paketi"]["tam"] = self.derleyici.derle(iz.veri["arac_cagrilari"], ekler, True)
                    iz.durum("BUILD_EVIDENCE", "tamam", not_=f"{len(iz.veri['kanit_paketi']['tam'])} kanit derlendi")
            kanitlar = self.derleyici.derle(iz.veri["arac_cagrilari"], ekler, True)
            iz.veri["kanit_paketi"]["tam"] = kanitlar
            kapi = self.kapi.degerlendir(iz.veri["arac_cagrilari"], ihlaller)
            iz.veri["risk_kapisi"] = kapi
            if kapsam_disi:
                kapi["nedenler"].append(f"Soruda gecmeyen hisse icin arac cagrisi: {sorted(denetci.reddedilen_hisseler)}.")
            iz.durum("RISK_GATE", kapi["kapi_durumu"], not_="; ".join(kapi["nedenler"]) or None)
            if kapsam_disi:
                # Dayanilacak kanit yok ve neden kesin: aciklamayi model degil kontrol sistemi yazar.
                iz.durum("GENERATE_EXPLANATION", "gerekmedi", not_="Kapanis aciklamasini kontrol sistemi yazdi")
                yanit = {"eylem": "ANALYSIS_UNSAFE", "kullanilan_kanitlar": [], "kaynak": "harness_kapsam",
                         "aciklama": denetci.kapsam_mesaji(),
                         "uyarilar": ["Soruda geçmeyen hisse için araç çağrısı engellendi; analiz yapılmadı."]}
            else:
                yanit = self._aciklama(soru, sistem, kanitlar, kapi, iz)
        except EconHata as hata:
            # Hata yutulmaz: sinifi ve mesaji kayda ve kullaniciya iletilir, analiz guvensiz olarak kapatilir.
            iz.ihlal(f"Analiz hata ile kesildi [{hata.kategori}]: {hata.mesaj}")
            yanit = {"eylem": "ANALYSIS_UNSAFE", "kullanilan_kanitlar": [], "uyarilar": [hata.mesaj], "kaynak": "harness_hata",
                     "aciklama": f"Analiz tamamlanamadi: {hata.mesaj}"}
            kanitlar = iz.veri["kanit_paketi"]["tam"]
        # Aciklama Turkce yazilir; arayuz Ingilizce oldugu icin her yanitin Ingilizce cevirisi de uretilir (analizden sonra).
        if self.ceviri_acik:
            yanit = {**yanit, "ceviri": {**self._cevir(yanit, iz), "soru_dili": "en" if ingilizce_mi(soru) else "tr"}}
        secilen = set(yanit.get("kullanilan_kanitlar", []))
        iz.veri["kanit_paketi"]["taahhut_edilen"] = [k for k in kanitlar if k["id"] in secilen]
        iz.veri["nihai_yanit"] = {**yanit, "metin": self.rapor(yanit, iz.veri), "zaman": simdi()}
        iz.veri["insan_incelemesi"] = {**self.inceleyen(iz.veri), "zaman": simdi()}
        iz.durum("HUMAN_REVIEW", iz.veri["insan_incelemesi"]["karar"])
        iz.durum("LOG_AND_CLOSE", "tamam")
        iz.veri["iz_dosyasi"] = str(iz.yaz(self.iz_dizini))
        if self.bellek is not None:
            self.bellek.kaydet(iz.veri)
        return iz.veri

    def _cevir(self, yanit: dict[str, Any], iz: IzKaydi) -> dict[str, Any]:
        """Ingilizce soruda onaylanmis aciklamanin cevirisi.

        Ceviri analizin parcasi degildir; kaynakla farki ya da basarisizligi bir kural ihlali sayilmaz. Sonuc (farklar ya
        da neden) nihai yanitin 'ceviri' alaninda saklanir ve arayuzde uyari olarak gosterilir.
        """
        try:
            return self.cevirmen.cevir(yanit, iz)
        except EconHata as hata:
            return {"dil": "en", "gecti": False, "farklar": [], "neden": f"The translation call failed [{hata.kategori}]: {hata.mesaj}"}

    @staticmethod
    def _sert_engel(iz: IzKaydi) -> bool:
        return any(c["arac"] == "check_data_quality" and c["cikti"].get("kapi_sonucu") == "HARD_BLOCK"
                   for c in iz.veri["arac_cagrilari"])

    @staticmethod
    def _soru_reddi_sayisi(iz: IzKaydi) -> int:
        return sum((c["cikti"].get("ayrinti") or {}).get("kaynak") == "soru_denetimi" for c in iz.veri["arac_cagrilari"])

    @staticmethod
    def _kalite_calisti(iz: IzKaydi) -> bool:
        return any(c["arac"] == "check_data_quality" and c["gecerli"] and not c["cikti"].get("hata")
                   for c in iz.veri["arac_cagrilari"])

    # ---- Asama 1-3: modelin arac secimi ve denetimli calistirma ----

    def _asama(self, asama: Asama, mesajlar: list[dict[str, Any]], iz: IzKaydi, ihlaller: list[str],
               denetci: SoruDenetcisi, ekler: list[str]) -> None:
        tanimlar = self.kutu.tanimlar(asama.araclar)
        duzeltme_hakki = 1
        # Soru denetiminin reddi ayri bir hak kullanir: model once soruya uymayan cagriyi, sonra arac hatasini duzeltebilsin.
        soru_reddi_hakki = 1
        tur = 0
        for _ in range(asama.azami_tur + 1):
            tur += 1
            yanit = self.model.sor(mesajlar, tanimlar)
            iz.llm(asama.ad, list(mesajlar), asama.araclar, yanit)
            onceki_ret = self._soru_reddi_sayisi(iz)
            hatali = self._calistir(asama, yanit, mesajlar, iz, denetci, ekler)
            soru_reddi = self._soru_reddi_sayisi(iz) > onceki_ret
            basarili = {c["arac"] for c in iz.veri["arac_cagrilari"]
                        if c["asama"] == asama.ad and c["gecerli"] and not c["cikti"].get("hata")}
            eksik = [a for a in asama.zorunlu_araclar if a not in basarili]
            bos_analiz = asama.ad == "analiz" and not basarili
            if eksik or bos_analiz or hatali:
                sorun = (f"zorunlu arac basariyla cagrilmadi: {eksik}" if eksik else
                         "hicbir analiz araci basariyla cagrilmadi" if bos_analiz else f"hatali arac cagrisi: {hatali}")
                ihlaller.append(f"{asama.ad} asamasi {tur}. turda: {sorun}.")
                iz.ihlal(ihlaller[-1])
                if soru_reddi and soru_reddi_hakki:
                    soru_reddi_hakki -= 1
                elif duzeltme_hakki:
                    duzeltme_hakki -= 1
                else:
                    break
                mesajlar.append({"role": "user", "content": f"Onceki yanitinda sorun var ({sorun}). Dogru arac cagrisini yeniden yap."})
                continue
            if not yanit.arac_cagrilari or tur >= asama.azami_tur:
                break
            mesajlar.append({"role": "user", "content": asama.devam_yonergesi})
        cagrilan_durumlar = {c["durum"] for c in iz.veri["arac_cagrilari"] if c["gecerli"]}
        for durum in asama.durumlar:
            araclar = [a for a in asama.araclar if ARAC_DURUMU[a] == durum]
            sonuc = "tamam" if durum in cagrilan_durumlar or durum in ("SELECT_UNIVERSE", "PREVIEW_STRATEGIES") else "gerekmedi"
            iz.durum(durum, sonuc, araclar)

    def _calistir(self, asama: Asama, yanit: Any, mesajlar: list[dict[str, Any]], iz: IzKaydi,
                  denetci: SoruDenetcisi, ekler: list[str]) -> list[str]:
        """Modelin istedigi cagrilari durum sirasina koyar, izinleri denetler, calistirir. Hatali cagri adlarini dondurur."""
        cagrilar = sorted(yanit.arac_cagrilari, key=lambda c: durum_sirasi(ARAC_DURUMU.get(c["ad"], "START")))
        mesajlar.append({"role": "assistant", "content": yanit.icerik if not cagrilar else "",
                         "tool_calls": [{"function": {"name": c["ad"], "arguments": c["parametreler"]}} for c in cagrilar]})
        if not cagrilar and asama.bitis_sozu and asama.bitis_sozu not in yanit.icerik:
            iz.ihlal(f"{asama.ad} asamasinda model ne arac cagirdi ne de '{asama.bitis_sozu}' beyani verdi.")
        hatali: list[str] = ["bicimi_bozuk_arac_cagrisi"] * yanit.bozuk_cagri
        if yanit.bozuk_cagri:
            iz.ihlal(f"{asama.ad} asamasinda {yanit.bozuk_cagri} arac cagrisi gecersiz JSON oldugu icin cozulemedi.")
        # Ayni cagri (ad + parametre) bir analizde yalniz bir kez calisir; tekrarlar atlanir.
        gorulen = {json.dumps({"ad": c["arac"], "parametreler": c["parametreler"]}, sort_keys=True, ensure_ascii=False)
                   for c in iz.veri["arac_cagrilari"]}
        # Yalniz ileri: onceki turlarda gecilen bir durumun aracina geri donulemez.
        gecilen = max((durum_sirasi(c["durum"]) for c in iz.veri["arac_cagrilari"] if c["gecerli"] and c["durum"]), default=0)
        for cagri in cagrilar:
            imza = json.dumps(cagri, sort_keys=True, ensure_ascii=False)
            if imza in gorulen:
                continue
            gorulen.add(imza)
            baslangic = time.time()
            izinli = cagri["ad"] in asama.araclar and durum_sirasi(ARAC_DURUMU[cagri["ad"]]) >= gecilen
            tutarsizlik = denetci.cagri_sorunu(cagri["parametreler"], cagri["ad"]) if izinli else None
            if tutarsizlik:
                # Cagri duruma gore izinli ama soruyla tutarsiz: calistirilmaz, nedeni modele bildirilir.
                cikti = {"arac": cagri["ad"], "hata": True, "kategori": "dogrulama", "mesaj": tutarsizlik,
                         "ayrinti": {"kaynak": "soru_denetimi"}}
            elif izinli:
                # Hisse icermeyen makro soruda kalite kontrolu yalniz donem icin calisir; calisan parametreler ize yazilir.
                cagri = {**cagri, "parametreler": denetci.calistirilacak_parametreler(cagri["ad"], cagri["parametreler"])}
                cikti = self.kutu.cagir(cagri["ad"], cagri["parametreler"])
            elif cagri["ad"] in asama.araclar:
                cikti = {"arac": cagri["ad"], "hata": True, "kategori": "yetki", "ayrinti": {},
                         "mesaj": f"'{cagri['ad']}' aracinin durumu ({ARAC_DURUMU[cagri['ad']]}) gecildi; durum sirasi yalniz ileri gider."}
            else:
                cikti = {"arac": cagri["ad"], "hata": True, "kategori": "yetki",
                         "mesaj": f"'{cagri['ad']}' bu asamada cagrilamaz. Izinli araclar: {asama.araclar}.", "ayrinti": {}}
            if cikti.get("hata"):
                hatali.append(cagri["ad"])
            iz.arac({
                "no": len(iz.veri["arac_cagrilari"]) + 1, "asama": asama.ad, "durum": ARAC_DURUMU.get(cagri["ad"]),
                "arac": cagri["ad"], "parametreler": cagri["parametreler"],
                "tarih_araligi": {k: cagri["parametreler"].get(k) for k in TARIH_PARAMETRELERI if cagri["parametreler"].get(k)},
                "zaman": simdi(), "sure_ms": round((time.time() - baslangic) * 1000, 1),
                "gecerli": izinli, "cikti": cikti,
            })
            mesajlar.append({"role": "tool", "tool_name": cagri["ad"], "content": self.derleyici.model_ozeti(cagri["ad"], cikti, ekler)})
        return hatali

    # ---- GENERATE_EXPLANATION: kanita dayali, denetlenen aciklama ----

    def _aciklama(self, soru: str, sistem: str, kanitlar: list[dict[str, Any]], kapi: dict[str, Any], iz: IzKaydi) -> dict[str, Any]:
        sema = nihai_sema(kapi["izinli_eylemler"], [k["id"] for k in kanitlar] or ["E0"])
        # RAG: soruya ve kullanilan araclara gore bilgi tabanindan tanim/yontem notlari getirilir.
        kullanilan = sorted({c["arac"] for c in iz.veri["arac_cagrilari"]} |
                            {str(c["parametreler"].get("event_type", "")) for c in iz.veri["arac_cagrilari"]})
        belgeler = self.bilgi_tabani.ara(f"{soru} {' '.join(kullanilan)}")
        iz.veri["rag"] = {"sorgu_araclari": kullanilan,
                          "getirilen_belgeler": [{"id": b["id"], "baslik": b["baslik"], "skor": b["skor"], "kaynak": b["kaynak"]} for b in belgeler]}
        mesajlar = [{"role": "system", "content": sistem},
                    {"role": "user", "content": nihai_istem(soru, self.derleyici.metin(kanitlar), kapi, BilgiTabani.metin(belgeler))}]
        bilgi_metinleri = [b["icerik"] for b in belgeler]
        son_ihlaller: list[dict[str, Any]] = []
        for deneme in range(1, AZAMI_YANIT_DENEMESI + 1):
            ham = self.model.sor(mesajlar, sema=sema)
            iz.llm("aciklama", list(mesajlar), [], ham)
            yanit = json_coz(ham.icerik)
            if yanit is None:
                son_ihlaller = [{"tur": "bicim", "ayrinti": None, "mesaj": "Yanit gecerli JSON degil."}]
            else:
                yanit.setdefault("kullanilan_kanitlar", [])
                yanit.setdefault("uyarilar", [])
                denetim = self.dogrulayici.denetle(yanit, soru, iz.veri["arac_cagrilari"], kanitlar, kapi["izinli_eylemler"],
                                                   bilgi_metinleri)
                iz.veri["dogrulama"].append({"deneme": deneme, "zaman": simdi(), **denetim})
                if denetim["gecti"]:
                    iz.durum("GENERATE_EXPLANATION", "tamam", not_=f"{deneme}. denemede denetimden gecti")
                    return {**self._yargilari_ayikla(yanit, iz), "kaynak": "model"}
                son_ihlaller = denetim["ihlaller"]
            iz.ihlal(f"aciklama {deneme}. deneme denetimden gecmedi: {[i['tur'] for i in son_ihlaller]}")
            mesajlar += [{"role": "assistant", "content": ham.icerik}, {"role": "user", "content": duzeltme_istemi(son_ihlaller)}]
        # Model denetimden gecen bir aciklama uretemedi: uydurma yanit sunulmaz, guvenli durum bildirilir.
        iz.durum("GENERATE_EXPLANATION", "basarisiz", not_="Model denetimden gecen aciklama uretemedi")
        return {
            "eylem": "ANALYSIS_UNSAFE", "kullanilan_kanitlar": [], "kaynak": "harness_guvenli_durum",
            "aciklama": "Model, araç çıktılarıyla doğrulanabilen bir açıklama üretemedi; bu nedenle sonuç ANALYSIS_UNSAFE olarak "
                        "kapatıldı. Araçların ürettiği kanıtlar aşağıda aynen listelenmiştir.",
            "uyarilar": [i["mesaj"] for i in son_ihlaller],
        }

    def _yargilari_ayikla(self, yanit: dict[str, Any], iz: IzKaydi) -> dict[str, Any]:
        """Sayi denetiminden gecen aciklamada arac ciktisiyla celisen yargi cumlesi varsa cikarir ve ize yazar."""
        temiz, cikarilan = self.yargi_denetcisi.ayikla(str(yanit.get("aciklama", "")), iz.veri["arac_cagrilari"], yanit.get("eylem"))
        iz.veri["yargi_denetimi"] = {"cikarilan_cumleler": cikarilan}
        if not cikarilan:
            return yanit
        uyari = (f"Modelin açıklamasındaki {len(cikarilan)} cümle araç çıktılarıyla ya da seçilen etiketle çeliştiği için gösterilmedi "
                 "(ayrıntı denetim kaydında).")
        return {**yanit, "aciklama": temiz, "uyarilar": [*yanit.get("uyarilar", []), uyari]}

    @staticmethod
    def rapor(yanit: dict[str, Any], iz: dict[str, Any]) -> str:
        """Kullaniciya gosterilen metin: modelin aciklamasi + arac ciktilarindan aynen alinan kanit listesi."""
        secilen = set(yanit.get("kullanilan_kanitlar", []))
        tam = iz["kanit_paketi"]["tam"]
        gosterilen = [k for k in tam if k["id"] in secilen] or tam
        satirlar = [f"ANALİTİK DURUM: {yanit['eylem']}", ""]
        ceviri = yanit.get("ceviri") or {}
        if ceviri.get("aciklama"):
            denetim = ("numbers and evidence references match the Turkish text below" if ceviri.get("gecti") else
                       "DIFFERENCES from the Turkish text below: " + "; ".join(f["mesaj"] for f in ceviri.get("farklar", [])))
            satirlar += [f"EXPLANATION (English translation by the same local model; {denetim}):", ceviri["aciklama"], ""]
        satirlar += ["AÇIKLAMA:", yanit["aciklama"], "", "DAYANILAN KANITLAR (araç çıktıları):"]
        satirlar += [f"  {k['id']} [{k['arac']}]: {k['ifade']}" for k in gosterilen]
        if yanit.get("uyarilar"):
            satirlar += ["", "UYARILAR:"] + [f"  - {u}" for u in yanit["uyarilar"]]
        kapi = iz.get("risk_kapisi") or {}
        satirlar += ["", f"RİSK KAPISI: {kapi.get('kapi_durumu', 'degerlendirilemedi')}",
                     "Bu çıktı eğitim ve araştırma amaçlıdır; tarihsel kanıta dayanır, yatırım tavsiyesi değildir ve gelecek getiriyi garanti etmez."]
        return "\n".join(satirlar)
