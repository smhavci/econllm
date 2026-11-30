// Kucuk cizgi ikonlar (24x24). SVG dugumleri kodla olusturulur; disaridan dosya yuklenmez.
const SVG = "http://www.w3.org/2000/svg";
const YOLLAR = {
  tamam: "M5 12.5l4.5 4.5L19 7.5",
  eksi: "M6 12h12",
  carpi: "M6 6l12 12M18 6L6 18",
  ok: "M9 6l6 6-6 6",
  arti: "M12 5v14M5 12h14",
  ara: "M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14zM20 20l-3.6-3.6",
  gonder: "M12 19V5M6 11l6-6 6 6",
  tema: "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM12 3v18M12 7.5h7.6M12 12h9M12 16.5h7.6",
};

export function ikon(ad) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "ikon");
  svg.setAttribute("aria-hidden", "true");
  const yol = document.createElementNS(SVG, "path");
  yol.setAttribute("d", YOLLAR[ad] || "");
  svg.append(yol);
  return svg;
}
