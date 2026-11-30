// Surec gorunumu: 17 durum dort asamada gruplanir; her durumun altinda o durumda cagrilan araclar gosterilir.
import { DURUM_ADLARI, el, jsonMetni, tarihSaat } from "/ortak.js";
import { ikon } from "/ikon.js";

const ASAMALAR = [
  { ad: "Data and quality", not: "The stocks and the period are determined; the data quality check is mandatory.",
    durumlar: ["START", "SELECT_UNIVERSE", "LOAD_MARKET_DATA", "CHECK_DATA_QUALITY"] },
  { ad: "Analysis", not: "Only in these steps does the model call the allowed calculation tools; Python does the calculation.",
    durumlar: ["CALCULATE_TECHNICALS", "RUN_SECTOR_RELATIVE_ANALYSIS", "RUN_PATTERN_AND_REVERSAL_ANALYSIS", "LOAD_FUNDAMENTALS",
      "LOAD_MACRO_CONTEXT", "LOAD_NEWS_AND_SPEECH_CONTEXT", "BUILD_EVIDENCE"] },
  { ad: "Backtest", not: "If a candidate label is to be given, the rule is tested on historical data.", durumlar: ["PREVIEW_STRATEGIES", "RUN_BACKTEST"] },
  { ad: "Decision and record", not: "Risk gate, answer verification, human review and trace.",
    durumlar: ["RISK_GATE", "GENERATE_EXPLANATION", "HUMAN_REVIEW", "LOG_AND_CLOSE"] },
];
const SONUC_SINIFI = { gerekmedi: "atlandi", engellendi: "engel", basarisiz: "engel" };
// Kayittaki sabit sonuc sozlerinin ekrandaki karsiligi (kayit degismez; serbest metinli notlar oldugu gibi gosterilir).
const SONUC_ADI = { tamam: "done", gerekmedi: "not needed", engellendi: "blocked", basarisiz: "failed", BEKLIYOR: "PENDING" };
const SINIF_IKONU ={ tamam: "tamam", engel: "carpi", atlandi: "eksi" };

function parametreOzeti(parametreler) {
  return Object.entries(parametreler || {}).map(([ad, deger]) => `${ad}=${typeof deger === "object" ? JSON.stringify(deger) : deger}`).join("  ");
}

function tarihAraligi(cagri) {
  const a = cagri.tarih_araligi || {};
  const parcalar = [];
  if (a.start || a.end) parcalar.push(`${a.start || "start of data"} → ${a.end || "cut-off date"}`);
  if (a.oos_start || a.oos_end) parcalar.push(`out-of-sample ${a.oos_start || "?"} → ${a.oos_end || "?"}`);
  return parcalar.join(" · ") || "no date parameter";
}

/** Tek arac cagrisi: kapaliyken tek satir ozet, acilinca parametreler ve cikti. Canli izlemede 'cikti' gelmez. */
export function aracCipi(cagri) {
  const cikti = cagri.cikti;
  const hata = cikti ? (cikti.hata ? cikti.mesaj : null) : cagri.hata;
  const durum = hata
    ? el("span", { sinif: "cip kirmizi", metin: cagri.gecerli === false ? "not allowed" : "error" })
    : el("span", { sinif: "cip yesil", metin: "ok" });
  return el("details", { sinif: "arac", "data-no": String(cagri.no) },
    el("summary", null, ikon("ok"),
      el("span", { sinif: "arac_ad", metin: cagri.arac }),
      el("span", { sinif: "arac_ozet", metin: parametreOzeti(cagri.parametreler) }),
      cagri.sure_ms !== undefined ? el("span", { sinif: "arac_sure", metin: `${cagri.sure_ms} ms` }) : null,
      durum),
    el("div", { sinif: "arac_govde" },
      hata ? el("p", { sinif: "arac_hata", metin: hata }) : null,
      el("dl", { sinif: "alanlar" },
        el("dt", { metin: "Call no." }), el("dd", { metin: `#${cagri.no}` }),
        el("dt", { metin: "Date range" }), el("dd", { sinif: "es_aralik", metin: tarihAraligi(cagri) }),
        cagri.zaman ? [el("dt", { metin: "Call time" }), el("dd", { metin: tarihSaat(cagri.zaman) })] : null),
      el("div", null, el("p", { sinif: "alt_baslik", metin: "Parameters" }), el("pre", { sinif: "kod", metin: jsonMetni(cagri.parametreler || {}) })),
      cikti ? el("div", null, el("p", { sinif: "alt_baslik", metin: "Tool output" }), el("pre", { sinif: "kod", metin: jsonMetni(cikti) })) : null));
}

/** durumlar: gerceklesen durum kayitlari; cagrilar: arac cagrilari; canli: analiz suruyor mu */
export function surecKartlari(durumlar, cagrilar, canli) {
  const gerceklesen = new Map(durumlar.map((d) => [d.durum, d]));
  let surenIsaretlendi = false;
  return ASAMALAR.map((asama, sira) => {
    const satirlar = asama.durumlar.map((ad) => {
      const kayit = gerceklesen.get(ad);
      const araclar = cagrilar.filter((c) => c.durum === ad);
      let sinif = "bekliyor";
      let notu = canli ? "" : "no record";
      if (kayit) {
        sinif = SONUC_SINIFI[kayit.sonuc] || "tamam";
        const sonuc = SONUC_ADI[kayit.sonuc] || kayit.sonuc;
        notu = kayit.not ? `${sonuc} · ${kayit.not}` : sonuc;
      } else if (canli && !surenIsaretlendi) {
        sinif = "suruyor";
        notu = "in progress";
        surenIsaretlendi = true;
      }
      return [
        el("li", { sinif: `adim ${sinif}` },
          el("span", { sinif: "adim_ikon" }, SINIF_IKONU[sinif] ? ikon(SINIF_IKONU[sinif]) : null),
          el("span", { sinif: "adim_ad" }, DURUM_ADLARI[ad] || ad, el("code", { metin: ad })),
          el("span", { sinif: "adim_not", metin: notu })),
        araclar.length ? el("li", { sinif: "adim_araclar" }, araclar.map(aracCipi)) : null,
      ];
    });
    return el("section", { sinif: "kart" },
      el("div", { sinif: "asama_bas" }, el("span", { sinif: "asama_no", metin: sira + 1 }), el("h3", { metin: asama.ad }), el("p", { metin: asama.not })),
      el("ul", { sinif: "adim_listesi" }, satirlar),
      el("div", { sinif: "kart_alt_bosluk" }));
  });
}
