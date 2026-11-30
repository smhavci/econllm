// Giris noktasi (yeni gorunum): ortam ve gecmisi yukler; "yeni soru", "kayit" ve "canli" gorunumleri arasinda gecer.
import { api, el } from "/ortak.js";
import { ikon } from "/ikon.js";
import { Kenar } from "/kenar.js";
import { etkinSekmeAdi, kayitCiz, sekmeSec } from "/kayit.js";
import { CanliIzleyici } from "/canli.js";

const TEMA_ANAHTARI = "econllm_tema";
const icerik = document.getElementById("icerik");
const bildirim = document.getElementById("bildirim");
let ortam = null;
let secimSirasi = 0;
let taslak = "";

function bildir(mesaj) {
  bildirim.textContent = mesaj || "";
  bildirim.hidden = !mesaj;
}

function temaKur() {
  const kok = document.documentElement;
  try {
    const kayitli = localStorage.getItem(TEMA_ANAHTARI);
    if (kayitli === "acik" || kayitli === "koyu") kok.dataset.tema = kayitli;
  } catch (hata) { /* tarayici depolamayi kapatmis olabilir; gorunum sistem ayarini izler */ }
  const dugme = document.getElementById("temaDugmesi");
  dugme.append(ikon("tema"));
  dugme.addEventListener("click", () => {
    const koyuMu = kok.dataset.tema ? kok.dataset.tema === "koyu" : matchMedia("(prefers-color-scheme: dark)").matches;
    kok.dataset.tema = koyuMu ? "acik" : "koyu";
    try { localStorage.setItem(TEMA_ANAHTARI, kok.dataset.tema); } catch (hata) { /* secim yalniz bu oturumda gecerli kalir */ }
  });
}

function ortamYaz() {
  document.getElementById("ortamBilgisi").replaceChildren(
    el("strong", { title: ortam.model_sunucusu_acik ? "Local model server is running" : "Local model server is stopped; it starts automatically with the first question" },
      el("span", { sinif: `nokta ${ortam.model_sunucusu_acik ? "yesil" : "kirmizi"}` }), `${ortam.model} · local model`),
    el("span", { metin: `temperature ${ortam.sicaklik} · seed ${ortam.seed} · offline` }));
}

function adresOku() {
  const degerler = new URLSearchParams(location.hash.slice(1));
  return { kayit: degerler.get("kayit"), sekme: degerler.get("sekme") };
}

function adresYaz(kimlik) {
  const degerler = kimlik ? new URLSearchParams({ kayit: kimlik, sekme: etkinSekmeAdi() }).toString() : "";
  history.replaceState(null, "", degerler ? `#${degerler}` : location.pathname);
}

const kenar = new Kenar({ hedef: document.getElementById("gecmis"), arama: document.getElementById("arama"), secildi: (kimlik) => kayitSec(kimlik) });

const izleyici = new CanliIzleyici({
  hedef: icerik,
  bitti: async (kayitKimligi) => {
    taslak = "";
    try {
      ortam = await api("/api/ortam");
      ortamYaz();
      kenar.yukle(await api("/api/kayitlar"));
      await kayitSec(kayitKimligi);
    } catch (hata) {
      bildir(hata.message);
    }
  },
  hata: (mesaj) => {
    yeniSoruGoster();
    bildir(mesaj);
  },
});

async function soruGonder(alan, dugme) {
  const soru = alan.value.trim();
  if (!soru) {
    bildir("Please type a question first.");
    alan.focus();
    return;
  }
  bildir("");
  dugme.disabled = true;
  try {
    const yanit = await api("/api/soru", { soru });
    secimSirasi += 1;
    kenar.sec(null);
    adresYaz(null);
    izleyici.basla(yanit.is_kimligi);
  } catch (hata) {
    dugme.disabled = false;
    bildir(hata.message);
  }
}

function yeniSoruGoster() {
  if (izleyici.calisiyor) return;
  secimSirasi += 1;
  bildir("");
  kenar.sec(null);
  adresYaz(null);
  const alan = el("textarea", { rows: "3", maxlength: "1500", "aria-label": "Question",
    placeholder: "Type a question that names a stock, a sector and a date range. Example: Which stock in the automotive sector lagged the sector median the most over the last 20 trading days?" });
  alan.value = taslak;
  const dugme = el("button", { sinif: "dugme ana", type: "submit" }, "Run question", ikon("gonder"));
  const form = el("form", { sinif: "soru_cubugu" }, alan,
    el("div", { sinif: "soru_alt" },
      el("div", { sinif: "cipler" },
        el("span", { sinif: "cip", metin: `Model: ${ortam.model}` }),
        el("span", { sinif: "cip", metin: `Data: ${ortam.veri_baslangic} – ${ortam.kesim_tarihi}` }),
        el("span", { sinif: "cip", metin: `${ortam.hisse_sayisi} stocks` })),
      dugme));
  form.addEventListener("submit", (olay) => { olay.preventDefault(); soruGonder(alan, dugme); });
  alan.addEventListener("input", () => { taslak = alan.value; });
  alan.addEventListener("keydown", (olay) => {
    if (olay.key === "Enter" && (olay.metaKey || olay.ctrlKey)) form.requestSubmit();
  });
  const kutu = (baslik, metin) => el("div", { sinif: "kapsam_kutu" }, el("strong", { metin: baslik }), el("span", { metin }));
  icerik.replaceChildren(el("div", { sinif: "karsilama" },
    el("h1", { metin: "Ask a new question" }),
    el("p", { metin: "The question runs on this computer with the delivered model and control system. You can watch the steps live; the answer may take 1–2 minutes." }),
    form,
    el("div", { sinif: "kapsam" },
      kutu("The model interprets", "It chooses which tool to call and writes the explanation."),
      kutu("Python calculates", "Every number comes from the output of the calculation tools."),
      kutu("The control system verifies", "An answer containing a number that is not in the tool output is not shown."))));
  alan.focus();
}

async function kayitSec(kimlik) {
  if (izleyici.calisiyor) {
    bildir("A question is running. You can open records from the history once it finishes.");
    return;
  }
  const sira = ++secimSirasi;
  bildir("");
  kenar.sec(kimlik);
  try {
    const kayit = await api(`/api/kayit?kimlik=${encodeURIComponent(kimlik)}`);
    if (sira !== secimSirasi) return;
    kayitCiz(icerik, kayit, () => adresYaz(kimlik));
    window.scrollTo({ top: 0 });
  } catch (hata) {
    if (sira === secimSirasi) bildir(hata.message);
  }
}

async function baslat() {
  temaKur();
  document.getElementById("aramaIkonu").append(ikon("ara"));
  const yeniDugme = document.getElementById("yeniSoruDugmesi");
  yeniDugme.append(ikon("arti"), "New question");
  yeniDugme.addEventListener("click", yeniSoruGoster);
  try {
    ortam = await api("/api/ortam");
    ortamYaz();
    kenar.yukle(await api("/api/kayitlar"));
    const adres = adresOku();
    sekmeSec(adres.sekme);
    const istenen = kenar.kayitlar.find((k) => k.kimlik === adres.kayit) || kenar.kayitlar[0];
    if (ortam.calisan_is) izleyici.basla(ortam.calisan_is);
    else if (istenen && adres.kayit !== "yeni") await kayitSec(istenen.kimlik);
    else yeniSoruGoster();
  } catch (hata) {
    bildir(hata.message);
  }
}

baslat();
