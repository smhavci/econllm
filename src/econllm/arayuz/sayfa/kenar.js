// Kenar cubugu: gecmis kayitlari gruplar halinde listeler (acilir-kapanir), arama ile suzer.
import { EYLEMLER, el, kisaTarih, sure } from "/ortak.js";
import { ikon } from "/ikon.js";

const KAPALI_BASLAYAN = new Set(["sinama", "test"]);

export class Kenar {
  constructor({ hedef, arama, secildi }) {
    this.hedef = hedef;
    this.arama = arama;
    this.secildi = secildi;
    this.kayitlar = [];
    this.gruplar = [];
    this.okunamayan = [];
    this.seciliKimlik = null;
    this.acik = new Map();
    this.arama.addEventListener("input", () => this.ciz());
  }

  yukle(veri) {
    this.kayitlar = veri.kayitlar;
    this.gruplar = veri.gruplar;
    this.okunamayan = veri.okunamayan;
    this.ciz();
  }

  sec(kimlik) {
    this.seciliKimlik = kimlik;
    const secili = this.kayitlar.find((k) => k.kimlik === kimlik);
    if (secili) this.acik.set(secili.grup, true);
    this.ciz();
  }

  satir(k) {
    const renk = (EYLEMLER[k.eylem] || { renk: "gri" }).renk;
    const baslik = k.senaryo_no ? `${k.senaryo_no}. ${k.soru}` : k.soru;
    return el("li", null, el("button", {
      sinif: "satir", type: "button", "aria-current": String(k.kimlik === this.seciliKimlik), title: k.soru, onclick: () => this.secildi(k.kimlik),
    },
      el("span", { sinif: `nokta ${renk}` }),
      el("span", null,
        el("span", { sinif: "satir_soru", metin: baslik }),
        el("span", { sinif: "satir_alt" },
          el("span", { sinif: "es_aralik", metin: k.eylem || "no result" }),
          el("span", { metin: `· ${sure(k.sure_sn)}` }),
          el("span", { metin: `· ${kisaTarih(k.baslangic)}` })))));
  }

  ciz() {
    const aranan = this.arama.value.trim().toLocaleLowerCase("tr-TR");
    const uyan = (k) => !aranan || [k.soru, k.eylem, k.senaryo_adi, ...(k.hisseler || [])].join(" ").toLocaleLowerCase("tr-TR").includes(aranan);
    const bolumler = [];
    for (const grup of this.gruplar) {
      const kayitlar = this.kayitlar.filter((k) => k.grup === grup.anahtar && uyan(k));
      if (!kayitlar.length) continue;
      const acikMi = aranan ? true : (this.acik.has(grup.anahtar) ? this.acik.get(grup.anahtar) : !KAPALI_BASLAYAN.has(grup.anahtar));
      const kutu = el("details", { sinif: "grup", open: acikMi },
        el("summary", null, ikon("ok"), grup.ad, el("span", { sinif: "adet", metin: kayitlar.length })),
        el("ul", null, kayitlar.map((k) => this.satir(k))));
      kutu.addEventListener("toggle", () => { if (!this.arama.value.trim()) this.acik.set(grup.anahtar, kutu.open); });
      bolumler.push(kutu);
    }
    if (!bolumler.length) {
      bolumler.push(el("p", { sinif: "gecis_notu", metin: this.kayitlar.length ? "No records match the search." : "No records yet." }));
    }
    if (this.okunamayan.length) {
      bolumler.push(el("p", { sinif: "gecis_notu", metin: `Record files that could not be read (${this.okunamayan.length}): ${this.okunamayan.map((o) => o.kimlik).join(", ")}` }));
    }
    this.hedef.replaceChildren(...bolumler);
  }
}
