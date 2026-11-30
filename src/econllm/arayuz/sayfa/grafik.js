// Arac ciktilarindan cizilen cubuk grafikler. Sayilar dogrudan Python araclarinin ciktisindan gelir; model metni kullanilmaz.
import { el } from "/ortak.js";

const AZAMI_GRAFIK = 4;
const gunAdi = (anahtar) => `${String(anahtar).replace("_gun", "")} days`;
const sayiMetni = (deger, birim) => `${Number(deger).toLocaleString("en-GB", { maximumFractionDigits: 2 })}${birim}`;

/** Konumu yuzdeyle verilen isaret. Sayfanin guvenlik politikasi satir ici style ozniteligine izin vermez; CSSOM kullanilir. */
function konumlu(sinif, sol, en) {
  const dugum = el("span", { sinif });
  dugum.style.left = `${sol}%`;
  if (en !== undefined) dugum.style.width = `${en}%`;
  return dugum;
}

/** Yatay cubuk grafik: sifir tabanli, istege bagli referans cizgisi. satirlar: [{ad, deger, not}] */
function cubukGrafik({ baslik, altBaslik, satirlar, birim = "%", referans = null, aralik = null }) {
  const gecerli = satirlar.filter((s) => typeof s.deger === "number" && Number.isFinite(s.deger));
  if (!gecerli.length) return null;
  const degerler = gecerli.map((s) => s.deger).concat(referans ? [referans.deger] : []);
  const alt = aralik ? aralik[0] : Math.min(0, ...degerler);
  const ust = aralik ? aralik[1] : Math.max(0, ...degerler);
  const genislik = ust - alt || 1;
  const konum = (deger) => ((deger - alt) / genislik) * 100;
  const sifir = konum(0);
  // Eksi deger varsa cubuklar sifirdan iki yone uzanir; sifir noktasi ayri bir cizgiyle gosterilir.
  const eksiVar = alt < 0;
  return el("figure", { sinif: "grafik" },
    el("figcaption", null, el("span", { sinif: "grafik_baslik", metin: baslik }), altBaslik ? el("span", { sinif: "grafik_alt", metin: altBaslik }) : null),
    el("div", { sinif: "grafik_govde", role: "list" }, gecerli.map((s) => {
      const uc = konum(s.deger);
      const sol = Math.min(sifir, uc);
      const en = Math.max(Math.abs(uc - sifir), 0.6);
      const ipucu = `${s.ad}: ${sayiMetni(s.deger, birim)}${s.not ? ` (${s.not})` : ""}`;
      return el("div", { sinif: "grafik_satir", role: "listitem", title: ipucu },
        el("span", { sinif: "grafik_ad", metin: s.ad }),
        el("span", { sinif: "grafik_iz" },
          konumlu(`grafik_cubuk${s.deger < 0 ? " eksi" : ""}`, sol, en),
          eksiVar ? konumlu("grafik_sifir", sifir) : null,
          referans ? konumlu("grafik_referans", konum(referans.deger)) : null),
        el("span", { sinif: "grafik_deger" }, sayiMetni(s.deger, birim), s.not ? el("span", { sinif: "grafik_not", metin: s.not }) : null));
    })),
    referans || eksiVar ? el("p", { sinif: "grafik_aciklama" },
      eksiVar ? el("span", { sinif: "grafik_aciklama_oge" }, el("span", { sinif: "grafik_sifir_ornek" }), `Solid line: 0${birim} (bars to the left are negative)`) : null,
      referans ? el("span", { sinif: "grafik_aciklama_oge" }, el("span", { sinif: "grafik_referans_ornek" }), `Dashed line: ${referans.ad.toLowerCase()} ${sayiMetni(referans.deger, birim)}`) : null) : null);
}

const YARI = { ad: "Half of the cases", deger: 50 };

const CIZICILER = {
  rank_sector_relative_strength: (c) => cubukGrafik({
    baslik: `${c.sektor}: return over the last ${c.pencere_gun} trading days`, altBaslik: `${c.pencere_baslangic} → ${c.pencere_bitis}`,
    satirlar: (c.siralama_en_zayiftan_en_gucluye || []).map((s) => ({ ad: s.hisse, deger: s.getiri_yuzde, not: `${s.medyana_fark_puan > 0 ? "+" : ""}${s.medyana_fark_puan} vs median` })),
    referans: { ad: "Sector median", deger: c.sektor_medyan_getiri_yuzde },
  }),
  detect_reversal_events: (c) => cubukGrafik({
    baslik: `${c.hisse} · ${c.olay_turu}: events that moved in the expected direction`,
    altBaslik: `${(c.tum_olaylar || {}).olay_sayisi} events · ${c.donem.baslangic} → ${c.donem.bitis}`,
    satirlar: Object.entries((c.tum_olaylar || {}).ufuklar || {}).map(([ad, u]) => ({ ad: `after ${gunAdi(ad)}`, deger: u.basari_orani_yuzde, not: `${u.basarili}/${u.tamamlanan_olay}` })),
    referans: YARI, aralik: [0, 100],
  }),
  run_backtest: (c) => (c.strateji === "sector_laggard_catch_up" ? cubukGrafik({
    baslik: `${c.odak_hisse}: past lags that closed (backtest)`, altBaslik: `${c.olay_sayisi} similar lags · ${c.test_donemi.baslangic} → ${c.test_donemi.bitis}`,
    satirlar: Object.entries(c.yakalama_sonuclari || {}).map(([ad, y]) => ({ ad: `within ${gunAdi(ad)}`, deger: y.isabet_orani_yuzde, not: `${y.farki_kapatan_olay}/${y.tamamlanan_olay}` })),
    referans: YARI, aralik: [0, 100],
  }) : null),
  test_weekday_pattern: (c) => {
    const isabet = (d) => (d ? (d.kosul_sonrasi_hedef || d).isabet_orani_yuzde : null);
    const donem = (d) => `${d.donem.baslangic} → ${d.donem.bitis}`;
    const satirlar = [{ ad: "In-sample", deger: isabet(c.orneklem_ici), not: donem(c.orneklem_ici) }];
    if (c.orneklem_disi) satirlar.push({ ad: "Out-of-sample", deger: isabet(c.orneklem_disi), not: donem(c.orneklem_disi) });
    return cubukGrafik({ baslik: `${c.hisse}: hit rate of the tested weekday pattern`, altBaslik: c.oruntu, satirlar, referans: YARI, aralik: [0, 100] });
  },
  get_fundamental_metrics: (c) => {
    const ceyrekler = c.ceyrekler || [];
    const marj = ceyrekler.some((q) => typeof q.favok_marji_yuzde === "number");
    return cubukGrafik({
      baslik: `${c.hisse}: ${marj ? "EBITDA margin" : "ROE"} by disclosed quarter`, altBaslik: "Quarters are matched to the KAP disclosure time",
      satirlar: ceyrekler.map((q) => ({ ad: q.donem, deger: marj ? q.favok_marji_yuzde : q.roe_yuzde })),
    });
  },
};

/** Basarili arac cagrilarindan cizilebilen grafikler (en cok AZAMI_GRAFIK). Bozuk cikti grafigi atlar, sayfayi durdurmaz. */
export function grafikler(cagrilar) {
  const sonuc = [];
  for (const cagri of cagrilar || []) {
    const cizici = CIZICILER[cagri.arac];
    if (!cizici || !cagri.gecerli || !cagri.cikti || cagri.cikti.hata) continue;
    try {
      const grafik = cizici(cagri.cikti);
      if (grafik) sonuc.push(grafik);
    } catch (hata) {
      console.warn(`Chart skipped for ${cagri.arac} (call #${cagri.no}):`, hata);
    }
    if (sonuc.length >= AZAMI_GRAFIK) break;
  }
  return sonuc;
}
