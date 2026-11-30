// Ortak yardimcilar: guvenli eleman olusturma (innerHTML yok), sunucu istegi, etiket sozlukleri, bicimlendirme.

export function el(etiket, ozellikler, ...cocuklar) {
  const dugum = document.createElement(etiket);
  for (const [ad, deger] of Object.entries(ozellikler || {})) {
    if (deger === null || deger === undefined || deger === false) continue;
    if (ad === "sinif") dugum.className = deger;
    else if (ad === "metin") dugum.textContent = deger;
    else if (ad.startsWith("on")) dugum.addEventListener(ad.slice(2), deger);
    else dugum.setAttribute(ad, deger === true ? "" : deger);
  }
  for (const cocuk of cocuklar.flat(Infinity)) {
    if (cocuk === null || cocuk === undefined || cocuk === false) continue;
    dugum.append(cocuk.nodeType ? cocuk : document.createTextNode(String(cocuk)));
  }
  return dugum;
}

export class ApiHatasi extends Error {
  constructor(mesaj, kategori) {
    super(mesaj);
    this.kategori = kategori;
  }
}

export async function api(yol, govde) {
  let yanit;
  try {
    yanit = await fetch(yol, govde === undefined ? undefined
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde) });
  } catch (hata) {
    throw new ApiHatasi("The interface server cannot be reached. Make sure the terminal that started the interface is still open.", "baglanti");
  }
  let veri;
  try {
    veri = await yanit.json();
  } catch (hata) {
    throw new ApiHatasi("The server returned a response that could not be read.", "bicim");
  }
  if (!yanit.ok || veri.hata) throw new ApiHatasi(veri.mesaj || "The request failed.", veri.kategori || "beklenmeyen");
  return veri;
}

export const EYLEMLER = {
  HOLD: { renk: "mavi", anlam: "No finding that calls for a change" },
  WATCH: { renk: "mavi", anlam: "Worth watching; the evidence is not enough to call it a candidate" },
  INVESTIGATE: { renk: "sari", anlam: "Further investigation needed" },
  POTENTIAL_CATCH_UP_CANDIDATE: { renk: "yesil", anlam: "Lagging stock; catch-up candidate supported by the backtest" },
  TECHNICAL_REVERSAL_CANDIDATE: { renk: "yesil", anlam: "Technical reversal candidate supported by the backtest" },
  FUNDAMENTAL_IMPROVEMENT_CANDIDATE: { renk: "yesil", anlam: "Fundamental improvement candidate supported by the backtest" },
  REJECT_SIGNAL: { renk: "gri", anlam: "The claim or signal is not supported by the data" },
  ANALYSIS_UNSAFE: { renk: "kirmizi", anlam: "The analysis could not be completed safely; no result was given" },
};

export const DURUM_ADLARI = {
  START: "Start", SELECT_UNIVERSE: "Stock selection", LOAD_MARKET_DATA: "Price data",
  CHECK_DATA_QUALITY: "Data quality check", CALCULATE_TECHNICALS: "Technical indicators",
  RUN_SECTOR_RELATIVE_ANALYSIS: "Sector comparison", RUN_PATTERN_AND_REVERSAL_ANALYSIS: "Pattern and reversal analysis",
  LOAD_FUNDAMENTALS: "Financial statement data", LOAD_MACRO_CONTEXT: "Macro context", LOAD_NEWS_AND_SPEECH_CONTEXT: "News and speeches",
  BUILD_EVIDENCE: "Evidence package", PREVIEW_STRATEGIES: "Strategy preview", RUN_BACKTEST: "Backtest",
  RISK_GATE: "Risk gate", GENERATE_EXPLANATION: "Explanation and verification", HUMAN_REVIEW: "Human review",
  LOG_AND_CLOSE: "Record and close",
};

export function tarihSaat(iso) {
  if (!iso) return "—";
  const tarih = new Date(iso);
  if (Number.isNaN(tarih.getTime())) return String(iso);
  return tarih.toLocaleString("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function kisaTarih(iso) {
  if (!iso) return "";
  const tarih = new Date(iso);
  if (Number.isNaN(tarih.getTime())) return "";
  return tarih.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function sure(saniye) {
  if (saniye === null || saniye === undefined) return "—";
  return `${Number(saniye).toLocaleString("en-GB", { maximumFractionDigits: 1 })} s`;
}

export function sayi(deger) {
  return deger === null || deger === undefined ? "—" : Number(deger).toLocaleString("en-GB");
}

export function jsonMetni(deger) {
  return typeof deger === "string" ? deger : JSON.stringify(deger, null, 2);
}
