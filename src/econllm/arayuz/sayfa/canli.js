// Canli izleme (yeni gorunum): calisan sorunun adimlarini ve arac cagrilarini saniyede bir yeniler.
import { api, el, sure } from "/ortak.js";
import { surecKartlari } from "/adimlar.js";

const YENILEME_MS = 1000;
const ADIM_SAYISI = 17;
// Kontrol sisteminin asamalari ve o asama surerken gosterilen metin (durumlar asama bitince kayda gecer).
const ASAMA_METINLERI = [
  [["START", "SELECT_UNIVERSE", "LOAD_MARKET_DATA", "CHECK_DATA_QUALITY"], "Selecting the stocks and checking data quality"],
  [["CALCULATE_TECHNICALS", "RUN_SECTOR_RELATIVE_ANALYSIS", "RUN_PATTERN_AND_REVERSAL_ANALYSIS", "LOAD_FUNDAMENTALS", "LOAD_MACRO_CONTEXT",
    "LOAD_NEWS_AND_SPEECH_CONTEXT", "BUILD_EVIDENCE"], "The model is choosing analysis tools; Python is running them"],
  [["PREVIEW_STRATEGIES", "RUN_BACKTEST"], "Testing the finding on historical data (backtest)"],
];

export class CanliIzleyici {
  constructor({ hedef, bitti, hata }) {
    this.hedef = hedef;
    this.bitti = bitti;
    this.hata = hata;
    this.zamanlayici = null;
    this.isKimligi = null;
    this.acikAraclar = new Set();
  }

  get calisiyor() {
    return this.isKimligi !== null;
  }

  basla(isKimligi) {
    this.durdur();
    this.isKimligi = isKimligi;
    this.dugumler = null;
    this.acikAraclar.clear();
    this.yenile();
  }

  durdur() {
    if (this.zamanlayici) clearTimeout(this.zamanlayici);
    this.zamanlayici = null;
    this.isKimligi = null;
  }

  async yenile() {
    const izlenen = this.isKimligi;
    let durum;
    try {
      durum = await api(`/api/is?kimlik=${encodeURIComponent(izlenen)}`);
    } catch (sorun) {
      if (this.isKimligi !== izlenen) return;
      this.durdur();
      this.hata(sorun.message);
      return;
    }
    if (this.isKimligi !== izlenen) return;
    if (durum.durum === "bitti") {
      this.durdur();
      this.bitti(durum.kayit_kimligi);
      return;
    }
    if (durum.durum === "hata") {
      this.durdur();
      this.hata(`The question could not be completed [${durum.hata.kategori}]: ${durum.hata.mesaj}`);
      return;
    }
    this.ciz(durum);
    this.zamanlayici = setTimeout(() => this.yenile(), YENILEME_MS);
  }

  /** O anda gercekten yapilan is: kayitli durumlardan ve son arac cagrisindan turetilir, uydurma adim gosterilmez. */
  durumMetni(durum) {
    const biten = new Set(durum.durumlar.map((d) => d.durum));
    if (!biten.size) return "Preparing the model and the tool server";
    // Aciklama asamasi bittikten sonra surec hala calisiyorsa onaylanan metin Ingilizceye cevriliyordur.
    if (biten.has("GENERATE_EXPLANATION")) return "Translating the verified explanation into English";
    if (durum.aciklama_denemesi > 0) return `The explanation did not pass verification; the model is rewriting it (attempt ${durum.aciklama_denemesi + 1})`;
    if (biten.has("RISK_GATE")) return "Writing the explanation from the evidence; every number will be checked";
    const asama = ASAMA_METINLERI.find(([durumlar]) => durumlar.some((ad) => !biten.has(ad)));
    return asama ? asama[1] : "Applying the risk gate";
  }

  sonArac(durum) {
    const son = durum.arac_cagrilari[durum.arac_cagrilari.length - 1];
    if (!son) return "No tool has been called yet";
    const p = son.parametreler || {};
    const hedef = p.ticker || (p.tickers || []).join(", ") || p.sector || "";
    return `${son.hata ? "Rejected call" : "Last tool"}: ${son.arac}${hedef ? ` · ${hedef}` : ""}`;
  }

  /** Baslik bir kez kurulur ve yalniz metinleri guncellenir; boylece yukleme animasyonu her saniye bastan baslamaz. */
  iskelet(durum) {
    const d = {
      metin: el("span", { sinif: "parilti" }), alt: el("span", { sinif: "canli_alt" }), sure: el("span", { sinif: "canli_sure" }),
      model: el("span", { sinif: "cip" }), arac: el("span", { sinif: "cip" }), adim: el("span", { sinif: "cip" }),
      cubuk: el("span", { sinif: "ilerleme_dolu" }), panel: el("div", { sinif: "panel" }),
    };
    this.hedef.replaceChildren(
      el("header", { sinif: "kayit_bas" },
        el("div", { sinif: "ekmek" }, el("span", { metin: "Live question" })),
        el("h1", { sinif: "kayit_soru", metin: durum.soru }),
        el("div", { sinif: "sonuc canli" },
          el("span", { sinif: "kareler", "aria-hidden": "true" }, el("i"), el("i"), el("i"), el("i")),
          el("span", { sinif: "canli_bas", role: "status", "aria-live": "polite" }, el("span", { sinif: "canli_satir" }, d.metin, d.sure), d.alt),
          el("span", { sinif: "sonuc_ozet" }, d.adim, d.model, d.arac),
          el("span", { sinif: "ilerleme" }, d.cubuk))),
      d.panel);
    return d;
  }

  ciz(durum) {
    if (!this.dugumler || !this.dugumler.panel.isConnected) this.dugumler = this.iskelet(durum);
    const d = this.dugumler;
    // Adim listesi her yenilemede yeniden cizilir; kullanicinin actigi arac kutulari acik kalsin diye numaralari saklanir.
    for (const kutu of d.panel.querySelectorAll("details.arac")) {
      if (kutu.open) this.acikAraclar.add(kutu.dataset.no);
      else this.acikAraclar.delete(kutu.dataset.no);
    }
    const biten = Math.min(durum.durumlar.length, ADIM_SAYISI);
    d.metin.textContent = this.durumMetni(durum);
    d.alt.textContent = this.sonArac(durum);
    d.sure.textContent = sure(Math.floor(durum.gecen_sn));
    d.adim.textContent = `step ${biten} of ${ADIM_SAYISI}`;
    d.model.textContent = `model calls: ${durum.model_cagrisi_sayisi}`;
    d.arac.textContent = `tool calls: ${durum.arac_cagrilari.length}`;
    d.cubuk.style.width = `${(biten / ADIM_SAYISI) * 100}%`;
    d.panel.replaceChildren(...surecKartlari(durum.durumlar, durum.arac_cagrilari, true));
    for (const kutu of d.panel.querySelectorAll("details.arac")) kutu.open = this.acikAraclar.has(kutu.dataset.no);
  }
}
