// Sure dokumu: bir analizin toplam suresinin hangi isler arasinda bolundugunu kayittaki olculerden cizer.
import { el, sure } from "/ortak.js";

// Model cagrilarinin asamalari (iz kaydindaki adlar) ve ekrandaki karsiliklari; sira analizin akis sirasidir.
const ASAMALAR = [
  ["veri_ve_kalite", "Model: pick data and quality check"],
  ["analiz", "Model: pick analysis tools"],
  ["backtest", "Model: pick backtest"],
  ["aciklama", "Model: write the explanation"],
  ["ceviri", "Model: translate to English"],
];
const CEVIRI_ADI = "Model: translate to English";
const ASGARI_PAY = 0.4; // yuzde; cok kisa isler de gorunsun

function dilimler(iz) {
  const sonuc = [];
  for (const [anahtar, ad] of ASAMALAR) {
    const cagrilar = (iz.llm_cagrilari || []).filter((c) => c.asama === anahtar);
    if (cagrilar.length) sonuc.push({ ad, saniye: cagrilar.reduce((t, c) => t + (Number(c.sure_sn) || 0), 0), adet: cagrilar.length, tur: "model" });
  }
  const araclar = iz.arac_cagrilari || [];
  const aracSuresi = araclar.reduce((t, c) => t + (Number(c.sure_ms) || 0), 0) / 1000;
  if (araclar.length) sonuc.splice(Math.min(3, sonuc.length), 0, { ad: "Python tools", saniye: aracSuresi, adet: araclar.length, tur: "arac" });
  return sonuc;
}

/** Toplam sure seridi ve aciklamasi. Olcu yoksa (eski ya da yarim kayit) hicbir sey cizmez. */
export function sureDokumu(iz) {
  const parcalar = dilimler(iz);
  const toplam = parcalar.reduce((t, p) => t + p.saniye, 0);
  if (!parcalar.length || toplam <= 0) return null;
  let modelSirasi = 0;
  const serit = el("div", { sinif: "sure_serit", role: "img", "aria-label": parcalar.map((p) => `${p.ad}: ${sure(p.saniye)}`).join("; ") });
  const aciklama = el("ul", { sinif: "sure_aciklama" });
  for (const p of parcalar) {
    const sinif = p.tur === "arac" ? "arac" : p.ad === CEVIRI_ADI ? "ceviri" : `m${Math.min(++modelSirasi, 5)}`;
    const dilim = el("span", { sinif: `sure_dilim ${sinif}`, title: `${p.ad}: ${sure(p.saniye)} (${p.adet} call${p.adet === 1 ? "" : "s"})` });
    dilim.style.flexGrow = String(Math.max((p.saniye / toplam) * 100, ASGARI_PAY));
    serit.append(dilim);
    aciklama.append(el("li", null, el("span", { sinif: `sure_ornek ${sinif}` }), el("span", { metin: p.ad }),
      el("span", { sinif: "sure_deger", metin: p.saniye < 1 ? `${Math.round(p.saniye * 1000)} ms` : sure(Math.round(p.saniye * 10) / 10) })));
  }
  const modelSuresi = parcalar.filter((p) => p.tur === "model").reduce((t, p) => t + p.saniye, 0);
  const ceviri = (parcalar.find((p) => p.ad === CEVIRI_ADI) || { saniye: 0 }).saniye;
  const yuvarla = (saniye) => Math.round(saniye * 10) / 10;
  return el("section", { sinif: "sure_dokumu" },
    el("p", { sinif: "sure_baslik", metin: `Where the time went: the model needed ${sure(yuvarla(modelSuresi - ceviri))} for the analysis and the answer`
      + `${ceviri ? `, plus ${sure(yuvarla(ceviri))} for the English translation afterwards` : ""}; all Python calculations together took ${Math.round((toplam - modelSuresi) * 1000)} ms` }),
    serit, aciklama);
}
