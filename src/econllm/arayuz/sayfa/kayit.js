// Kayit gorunumu: baslik + sonuc seridi ve dort sekme (Cevap, Surec, Denetim, Iz kaydi).
import { EYLEMLER, el, jsonMetni, sayi, sure, tarihSaat } from "/ortak.js";
import { surecKartlari } from "/adimlar.js";
import { grafikler } from "/grafik.js";
import { sureDokumu } from "/zaman.js";

const SEKMELER = [["cevap", "Answer"], ["surec", "Process and tools"], ["denetim", "Verification"], ["iz", "Trace"]];
const KAYNAK_ACIKLAMASI = {
  harness_guvenli_durum: "This text was not written by the model. In all three attempts the model failed to produce an explanation that could be verified against the tool outputs; "
    + "the control system did not show the model's text and closed the result as ANALYSIS_UNSAFE.",
  harness_kapsam: "This text was not written by the model. The model kept trying to call tools for a stock that is not mentioned in the question; the control system "
    + "blocked the calls and closed the result as ANALYSIS_UNSAFE.",
  harness_hata: "This text was not written by the model. The analysis could not be completed because of an error; the control system closed the result as ANALYSIS_UNSAFE.",
};
let etkinSekme = "cevap";

export function sekmeSec(anahtar) {
  if (SEKMELER.some(([ad]) => ad === anahtar)) etkinSekme = anahtar;
}

export function etkinSekmeAdi() {
  return etkinSekme;
}

const toplam = (dizi, alan) => dizi.reduce((birikim, oge) => birikim + (Number(oge[alan]) || 0), 0);
const gecenSure = (z) => (z && z.baslangic && z.bitis ? (new Date(z.bitis) - new Date(z.baslangic)) / 1000 : null);
const yuvarla = (saniye) => Math.round(saniye * 10) / 10;
// Ceviri, cevap dogrulandiktan sonra calisan ayri bir adimdir; suresi kayittaki 'ceviri' model cagrilarindan gelir.
const ceviriSuresi = (iz) => toplam((iz.llm_cagrilari || []).filter((c) => c.asama === "ceviri"), "sure_sn");
const sonradanCeviri = (iz) => { const c = (iz.nihai_yanit || {}).ceviri || {}; return c.sonradan ? c.sure_sn : 0; };
// Cevabin (analiz + dogrulanmis aciklama) hazir olmasina kadar gecen sure: toplam sure eksi ceviri suresi.
const yanitSuresi = (iz) => (gecenSure(iz.zaman) === null ? null : yuvarla(gecenSure(iz.zaman) - ceviriSuresi(iz)));

function kart(baslik, adet, ...cocuklar) {
  return el("section", { sinif: "kart" },
    el("div", { sinif: "kart_bas" }, el("h3", { metin: baslik }), adet !== null && adet !== undefined ? el("span", { sinif: "adet", metin: adet }) : null),
    cocuklar);
}

function eylemCipi(eylem) {
  const renk = (EYLEMLER[eylem] || { renk: "gri" }).renk;
  return el("span", { sinif: `cip es ${renk}`, metin: eylem });
}

function baslik(kayit) {
  const iz = kayit.iz;
  const yanit = iz.nihai_yanit || {};
  const bilgi = EYLEMLER[yanit.eylem] || { renk: "gri", anlam: "" };
  const ihlal = (iz.kural_ihlalleri || []).length;
  return el("header", { sinif: "kayit_bas" },
    el("div", { sinif: "ekmek" },
      el("span", { metin: iz.senaryo_no ? `${kayit.grup_adi} / Scenario ${iz.senaryo_no} — ${iz.senaryo_adi}` : kayit.grup_adi }),
      el("span", { metin: tarihSaat((iz.zaman || {}).baslangic) })),
    el("h1", { sinif: "kayit_soru", metin: iz.kullanici_istemi }),
    el("div", { sinif: "sonuc" },
      el("span", { sinif: "sonuc_etiket" }, el("span", { sinif: `nokta ${bilgi.renk}` }), yanit.eylem || "NO RESULT"),
      el("span", { sinif: "sonuc_anlam", metin: bilgi.anlam }),
      el("span", { sinif: "sonuc_ozet" },
        el("span", { sinif: "cip", title: "Time until the verified answer was ready (analysis and explanation)", metin: `answer in ${sure(yanitSuresi(iz))}` }),
        ceviriSuresi(iz) ? el("span", { sinif: "cip", title: "Extra time for the English translation, after the answer was ready", metin: `+ ${sure(yuvarla(ceviriSuresi(iz)))} translation` }) : null,
        el("span", { sinif: "cip", metin: `tool calls: ${(iz.arac_cagrilari || []).length}` }),
        el("span", { sinif: `cip${ihlal ? " kirmizi" : ""}`, metin: ihlal ? `rule violations: ${ihlal}` : "no rule violations" }))),
    sureDokumu(iz));
}

function aciklamaMetni(metin, kanitlar) {
  const ifadeler = new Map(kanitlar.map((k) => [k.id, k.ifade]));
  return el("p", { sinif: "aciklama" }, String(metin || "").split(/\(?\b(E\d+)\b\)?/).map((parca) =>
    /^E\d+$/.test(parca) ? el("span", { sinif: "kanit_ref", title: ifadeler.get(parca) || "Not in the evidence package", metin: parca }) : parca));
}

function kanitSatirlari(kanitlar) {
  return el("ul", { sinif: "satirlar" }, kanitlar.map((k) => el("li", null,
    el("span", { sinif: "kanit_no", metin: k.id }),
    el("div", null, el("div", { sinif: "kanit_ifade", metin: k.ifade }), el("div", { sinif: "kanit_kaynak", metin: k.arac })))));
}

/** Ceviri ile onaylanmis Turkce metin arasindaki karsilastirmanin sonucu: uyusuyorsa kisa not, fark varsa sari uyari. */
function ceviriNotu(ceviri) {
  const farklar = ceviri.farklar || [];
  // Ceviri adimindan once kaydedilmis analizde ceviri sonradan, kayitli Turkce metinden uretilmistir; kayit degismemistir.
  const sonradan = ceviri.sonradan ? " This record was made before the translation step existed; the translation was generated later from the stored Turkish text, and the record itself is unchanged." : "";
  if (ceviri.gecti) {
    return el("p", { sinif: "ceviri_not", metin: `Checked: every number and evidence reference in the translation matches the Turkish text.${sonradan}` });
  }
  return el("div", { sinif: "bant sari kart_ici" },
    el("strong", { metin: "Translation notice. " }),
    "The translation differs from the verified Turkish text in the points below; rely on the Turkish column for these values.",
    el("ul", null, farklar.map((f) => el("li", { metin: f.mesaj }))));
}

function cevapPaneli(iz) {
  const yanit = iz.nihai_yanit || {};
  const paket = iz.kanit_paketi || { tam: [], taahhut_edilen: [] };
  const ceviri = yanit.ceviri || {};
  const cizimler = grafikler(iz.arac_cagrilari);
  const asilUyarilar = yanit.uyarilar || [];
  const ceviriUyarilari = ceviri.aciklama ? ceviri.uyarilar || [] : [];
  // Ceviri varsa her uyari iki dilde gosterilir; ceviride karsiligi olmayan uyari yalniz asil haliyle kalir.
  const uyarilar = asilUyarilar.map((u, sira) => (ceviriUyarilari[sira] ? `${ceviriUyarilari[sira]} — (TR) ${u}` : u));
  return [
    KAYNAK_ACIKLAMASI[yanit.kaynak] ? el("div", { sinif: "bant", metin: KAYNAK_ACIKLAMASI[yanit.kaynak] }) : null,
    ceviri.aciklama ? kart("Explanation", null,
      el("p", { sinif: "kart_not", metin: "The model writes its explanation in Turkish; that text passed all checks and is the authoritative answer. The English column is a machine translation by the same local model." }),
      el("div", { sinif: "iki_dil" },
        el("div", { sinif: "dil_sutunu" }, el("p", { sinif: "alt_baslik", metin: "English translation" }), aciklamaMetni(ceviri.aciklama, paket.tam)),
        el("div", { sinif: "dil_sutunu" }, el("p", { sinif: "alt_baslik", metin: "Turkish original (verified)" }), aciklamaMetni(yanit.aciklama, paket.tam))),
      ceviriNotu(ceviri))
      : kart("Explanation", null, el("div", { sinif: "kart_ic" }, aciklamaMetni(yanit.aciklama, paket.tam)),
        ceviri.dil ? el("div", { sinif: "bant sari kart_ici", metin: `No English translation is available for this answer: ${ceviri.neden || "the translation was not produced"}` }) : null),
    cizimler.length ? kart("Computed results", null,
      el("p", { sinif: "kart_not", metin: "Charts drawn directly from the outputs of the Python tools called in this analysis. The model does not produce these numbers; it only selects the tools and explains the results." }),
      el("div", { sinif: "grafikler" }, cizimler)) : null,
    kart("Supporting evidence", paket.taahhut_edilen.length,
      el("p", { sinif: "kart_not", metin: "These sentences are not written by the model; the control system generates them from the tool outputs. Every number in the explanation is looked up in these outputs." }),
      paket.taahhut_edilen.length ? kanitSatirlari(paket.taahhut_edilen) : el("p", { sinif: "kart_ic soluk", metin: "The answer was not based on any evidence." }),
      paket.tam.length > paket.taahhut_edilen.length
        ? el("details", { sinif: "acilir" }, el("summary", { metin: `Show the full evidence package (${paket.tam.length})` }), kanitSatirlari(paket.tam)) : null),
    uyarilar.length ? kart("Warnings", uyarilar.length,
      el("ul", { sinif: "uyarilar kart_ic_dar" }, uyarilar.map((u) => el("li", null, el("span", { sinif: "nokta sari" }), el("span", { metin: u }))))) : null,
    el("p", { sinif: "feragat", metin: "For educational and research purposes only; based on historical evidence, not investment advice, and no guarantee of future returns." }),
  ];
}

function denetimPaneli(iz) {
  const kapi = iz.risk_kapisi || {};
  const inceleme = iz.insan_incelemesi || {};
  const denemeler = iz.dogrulama || [];
  const ihlaller = iz.kural_ihlalleri || [];
  const cikarilan = (iz.yargi_denetimi || {}).cikarilan_cumleler || [];
  return [
    kart("Answer verification", null,
      el("p", { sinif: "kart_not", metin: "The model's explanation is verified before it is shown: are the numbers present in the tool outputs, is the label allowed, does it contain advice. At most three attempts are made." }),
      denemeler.length ? el("div", { sinif: "tablo_sarmal" }, el("table", { sinif: "tablo" },
        el("thead", null, el("tr", null, el("th", { metin: "Attempt" }), el("th", { metin: "Result" }), el("th", { sinif: "sayi", metin: "Numbers checked" }), el("th", { metin: "Issues found" }))),
        el("tbody", null, denemeler.map((d) => el("tr", null,
          el("td", { metin: `${d.deneme}` }),
          el("td", null, el("span", { sinif: `cip ${d.gecti ? "yesil" : "kirmizi"}`, metin: d.gecti ? "passed" : "rejected" })),
          el("td", { sinif: "sayi", metin: sayi(d.denetlenen_sayi_adedi) }),
          el("td", null, (d.ihlaller || []).length ? d.ihlaller.map((i) => el("div", { metin: `${i.tur}: ${i.mesaj}` })) : "—"))))))
        : el("p", { sinif: "kart_ic soluk", metin: "The model did not reach the explanation stage; there was no text to verify." })),
    cikarilan.length ? kart("Sentences not shown", cikarilan.length,
      el("p", { sinif: "kart_not", metin: "Judgement sentences without numbers are also compared with the tool output. A contradicting sentence is removed from the model's explanation; the remaining text is left unchanged." }),
      el("ul", { sinif: "uyarilar" }, cikarilan.map((c) => el("li", null, el("span", { sinif: "nokta kirmizi" }),
        el("span", null, el("div", { metin: `“${c.cumle}”` }), el("div", { sinif: "soluk", metin: c.gerekce })))))) : null,
    kart("Rule violations", ihlaller.length,
      ihlaller.length ? el("ul", { sinif: "uyarilar" }, ihlaller.map((i) => el("li", null, el("span", { sinif: "nokta kirmizi" }), el("span", { metin: `${tarihSaat(i.zaman)} — ${i.mesaj}` }))))
        : el("p", { sinif: "kart_ic soluk", metin: "No rule violations were recorded in this analysis." })),
    kart("Risk gate", null, el("div", { sinif: "kart_ic" }, el("dl", { sinif: "alanlar" },
      el("dt", { metin: "Status" }), el("dd", { sinif: "es_aralik", metin: kapi.kapi_durumu || "not evaluated" }),
      el("dt", { metin: "Reasons" }), el("dd", null, (kapi.nedenler || []).length ? kapi.nedenler.map((n) => el("div", { metin: n })) : "—"),
      el("dt", { metin: "Allowed labels" }), el("dd", null, el("div", { sinif: "cip_kumesi" }, (kapi.izinli_eylemler || []).map(eylemCipi)))))),
    kart("Human review", null, el("div", { sinif: "kart_ic" }, el("dl", { sinif: "alanlar" },
      el("dt", { metin: "Decision" }), el("dd", { metin: inceleme.karar || "—" }),
      el("dt", { metin: "Rationale" }), el("dd", { metin: inceleme.gerekce || "—" })))),
  ];
}

function tembelAcilir(baslikMetni, uret) {
  const kutu = el("details", null, el("summary", { metin: baslikMetni }));
  kutu.addEventListener("toggle", () => {
    if (kutu.open && kutu.children.length === 1) kutu.append(el("pre", { sinif: "kod", metin: uret() }));
  });
  return kutu;
}

function olcu(ad, deger) {
  return el("div", { sinif: "olcu" }, el("dt", { metin: ad }), el("dd", { metin: deger }));
}

function izPaneli(kayit) {
  const iz = kayit.iz;
  const model = iz.model || {};
  const veri = iz.veri_surumu || {};
  const cagrilar = iz.llm_cagrilari || [];
  const belgeler = (iz.rag || {}).getirilen_belgeler || [];
  return [
    el("section", { sinif: "kart" }, el("dl", { sinif: "olculer" },
      olcu("Temperature", String(iz.sicaklik)), olcu("Seed", String(iz.seed)),
      olcu("Answer time", sure(yanitSuresi(iz))),
      ceviriSuresi(iz) ? olcu("Translation time", sure(yuvarla(ceviriSuresi(iz)))) : null,
      ceviriSuresi(iz) ? olcu("Total time", sure(gecenSure(iz.zaman))) : null,
      // Kayittan sonra uretilen ceviri analizin suresine dahil degildir; ayri ve oyle adlandirilarak gosterilir.
      sonradanCeviri(iz) ? olcu("Translation (added later)", sure(sonradanCeviri(iz))) : null,
      olcu("Input tokens", sayi(toplam(cagrilar, "istem_token"))), olcu("Output tokens", sayi(toplam(cagrilar, "cikti_token"))))),
    kart("Model and version", null, el("div", { sinif: "kart_ic" }, el("dl", { sinif: "alanlar" },
      el("dt", { metin: "Model" }), el("dd", { metin: model.ad || "—" }),
      el("dt", { metin: "Base model" }), el("dd", { metin: `${model.temel_model || "—"} · ${model.nicemleme || "—"}` }),
      el("dt", { metin: "Base model file" }), el("dd", { sinif: "es_aralik", metin: model.temel_gguf || "—" }),
      el("dt", { metin: "LoRA adapter" }), el("dd", { sinif: "es_aralik", metin: model.lora_gguf ? `${model.lora_gguf} · scale ${model.lora_olcegi}` : "not used" }),
      el("dt", { metin: "Adapter SHA-256" }), el("dd", { sinif: "es_aralik", metin: model.adaptor_sha256 || "—" }),
      el("dt", { metin: "Runtime" }), el("dd", { metin: model.calistirici || "—" }),
      el("dt", { metin: "Tool access" }), el("dd", { metin: iz.arac_erisimi || "—" }),
      el("dt", { metin: "All model settings" }), el("dd", { sinif: "es_aralik", metin: JSON.stringify(iz.model_secenekleri || {}) })))),
    kart("Timestamps and data", null, el("div", { sinif: "kart_ic" }, el("dl", { sinif: "alanlar" },
      el("dt", { metin: "Start" }), el("dd", { metin: tarihSaat((iz.zaman || {}).baslangic) }),
      el("dt", { metin: "End" }), el("dd", { metin: tarihSaat((iz.zaman || {}).bitis) }),
      el("dt", { metin: "Analysis ID" }), el("dd", { sinif: "es_aralik", metin: iz.analiz_kimligi }),
      el("dt", { metin: "Data cut-off date" }), el("dd", { metin: veri.kesim_tarihi || "—" }),
      el("dt", { metin: "Dataset digest (SHA-256)" }), el("dd", { sinif: "es_aralik", metin: veri.manifest_sha256 || "—" }),
      el("dt", { metin: "Record file" }), el("dd", null, el("span", { sinif: "es_aralik", metin: `traces/${kayit.kimlik}` }), " · ",
        el("a", { href: `/api/kayit?kimlik=${encodeURIComponent(kayit.kimlik)}`, target: "_blank", rel: "noopener", metin: "raw JSON" }))))),
    kart("System and user prompt", null, el("div", { sinif: "kart_ic panel" },
      el("div", null, el("p", { sinif: "alt_baslik", metin: "User prompt" }), el("pre", { sinif: "kod", metin: iz.kullanici_istemi })),
      el("div", null, el("p", { sinif: "alt_baslik", metin: `System prompt · ${sayi((iz.sistem_istemi || "").length)} characters` }), el("pre", { sinif: "kod", metin: iz.sistem_istemi || "" })))),
    kart("Model calls", cagrilar.length,
      el("p", { sinif: "kart_not", metin: "Time and tokens spent on each call. Raw output is the unmodified text produced by the model." }),
      el("div", { sinif: "tablo_sarmal" }, el("table", { sinif: "tablo" },
        el("thead", null, el("tr", null, el("th", { metin: "#" }), el("th", { metin: "Stage" }), el("th", { metin: "Time" }), el("th", { sinif: "sayi", metin: "Duration" }),
          el("th", { sinif: "sayi", metin: "Input tokens" }), el("th", { sinif: "sayi", metin: "Output tokens" }), el("th", { metin: "Details" }))),
        el("tbody", null, cagrilar.map((c, sira) => el("tr", null,
          el("td", { metin: sira + 1 }), el("td", { metin: c.asama }), el("td", { metin: tarihSaat(c.zaman) }),
          el("td", { sinif: "sayi", metin: sure(c.sure_sn) }), el("td", { sinif: "sayi", metin: sayi(c.istem_token) }), el("td", { sinif: "sayi", metin: sayi(c.cikti_token) }),
          el("td", null,
            tembelAcilir("Raw output", () => jsonMetni({ metin: c.ham_cikti, arac_cagrilari: c.arac_cagrilari, bozuk_arac_cagrisi: c.bozuk_arac_cagrisi })),
            tembelAcilir("Messages sent to the model", () => jsonMetni(c.istem_mesajlari)))))),
        el("tfoot", null, el("tr", null, el("td", { colspan: "3", metin: `Calls: ${cagrilar.length}` }),
          el("td", { sinif: "sayi", metin: sure(toplam(cagrilar, "sure_sn")) }), el("td", { sinif: "sayi", metin: sayi(toplam(cagrilar, "istem_token")) }),
          el("td", { sinif: "sayi", metin: sayi(toplam(cagrilar, "cikti_token")) }), el("td")))))),
    kart("Documents retrieved from the knowledge base", belgeler.length,
      belgeler.length ? el("ul", { sinif: "satirlar" }, belgeler.map((b) => el("li", null, el("span", { sinif: "kanit_no", metin: b.id }),
        el("div", null, el("div", { sinif: "kanit_ifade", metin: b.baslik }), el("div", { sinif: "kanit_kaynak", metin: b.kaynak && b.kaynak.ad ? b.kaynak.ad : jsonMetni(b.kaynak) })))))
        : el("p", { sinif: "kart_ic soluk", metin: "The knowledge base was not used in this analysis." })),
    kart("Final answer (text shown to the user)", null, el("div", { sinif: "kart_ic" }, el("pre", { sinif: "kod", metin: (iz.nihai_yanit || {}).metin || "" }))),
  ];
}

export function kayitCiz(hedef, kayit, sekmeDegisti) {
  const iz = kayit.iz;
  const paneller = {
    cevap: () => cevapPaneli(iz), surec: () => surecKartlari(iz.durumlar || [], iz.arac_cagrilari || [], false),
    denetim: () => denetimPaneli(iz), iz: () => izPaneli(kayit),
  };
  const panel = el("div", { sinif: "panel", role: "tabpanel" });
  const sekmeler = el("div", { sinif: "bolmeli", role: "tablist" });
  const goster = (anahtar) => {
    etkinSekme = anahtar;
    for (const dugme of sekmeler.children) dugme.setAttribute("aria-selected", String(dugme.dataset.anahtar === anahtar));
    panel.replaceChildren(...paneller[anahtar]().flat(Infinity).filter(Boolean));
    if (sekmeDegisti) sekmeDegisti(anahtar);
  };
  for (const [anahtar, ad] of SEKMELER) {
    sekmeler.append(el("button", { type: "button", role: "tab", "data-anahtar": anahtar, onclick: () => goster(anahtar), metin: ad }));
  }
  hedef.replaceChildren(baslik(kayit), el("div", null, sekmeler), panel);
  goster(etkinSekme);
}
