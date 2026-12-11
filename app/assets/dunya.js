// Dünya piyasası: football-data.co.uk'un ücretsiz yayınladığı yaklaşan maç oranları (Betfair Exchange + büro
// ortalaması) ile Nesine oranlarının karşılaştırılması. Dosyalar haftada ~2 kez güncellenir.
"use strict";

// Önce GitHub kopyası ('veri' dalı, her 3 saatte bir Actions günceller), olmazsa sitenin kendisi
const DUNYA_AYNA = "https://raw.githubusercontent.com/glorks111/iddaa/veri/";
const DUNYA_SITE = "https://www.football-data.co.uk/";
const DUNYA_DOSYA = ["fixtures.csv", "new_league_fixtures.csv"];
const DUNYA_DEGER_ESIK = 0.03; // Nesine oranı dünyanın adil oranından en az %3 yüksekse işaretlenir

function csvOku(metin) {
  const satirlar = metin.replace(/^﻿/, "").split(/\r?\n/).filter((s) => s.trim());
  if (!satirlar.length) return [];
  const bas = satirlar[0].split(",").map((s) => s.trim());
  return satirlar.slice(1).map((s) => {
    const p = s.split(",");
    const r = {};
    bas.forEach((b, i) => { if (b) r[b] = (p[i] || "").trim(); });
    return r;
  });
}

function _say(x) { const v = parseFloat(x); return v > 1.0001 ? v : null; }

// üç (ya da iki) oranı kâr payından arındırılmış olasılığa çevirir
function _adilP(o) {
  if (!o || o.some((x) => !x)) return null;
  const t = o.reduce((a, x) => a + 1 / x, 0);
  return o.map((x) => 1 / x / t);
}

function _ilk(r, gruplar) {
  for (const g of gruplar) {
    const o = g.map((k) => _say(r[k]));
    if (o.every((x) => x)) return { o, kaynak: g[0].replace(/(H|>2\.5)$/, "") };
  }
  return null;
}

// fixtures.csv + new_league_fixtures.csv -> [{tarih:"12.12.2026", ev, dep, lig, ms:{p, kaynak}, au:{p, kaynak}}]
function dunyaMaclari(metinler) {
  const out = [];
  for (const m of metinler) {
    if (!m) continue;
    for (const r of csvOku(m)) {
      const ev = r.HomeTeam || r.Home, dep = r.AwayTeam || r.Away;
      if (!ev || !dep || !r.Date) continue;
      const [g, a, y] = r.Date.split("/");
      if (!y) continue;
      const tarih = `${g.padStart(2, "0")}.${a.padStart(2, "0")}.${y.length === 2 ? "20" + y : y}`;
      // Betfair borsası en keskin fiyat ama az işlem gören maçlarda fiyatı bozuk olabilir: büro ortalamasından
      // belirgin saparsa (herhangi bir sonuçta 5 puandan fazla) ortalama kullanılır.
      const sec = (keskin, ort) => {
        const k = _ilk(r, keskin), a = _ilk(r, [ort]);
        const pk = k && _adilP(k.o), pa = a && _adilP(a.o);
        if (pk && pa && pk.every((x, i) => Math.abs(x - pa[i]) <= 0.05)) return { p: pk, kaynak: k.kaynak };
        if (pa) return { p: pa, kaynak: "Avg" };
        return pk ? { p: pk, kaynak: k.kaynak } : null;
      };
      const ms = sec([["BFEH", "BFED", "BFEA"], ["PSH", "PSD", "PSA"]], ["AvgH", "AvgD", "AvgA"]);
      const au = sec([["BFE>2.5", "BFE<2.5"], ["P>2.5", "P<2.5"]], ["Avg>2.5", "Avg<2.5"]);
      if (!ms) continue;
      out.push({
        tarih, ev, dep, lig: r.Div || [r.Country, r.League].filter(Boolean).join(" "), anahtar: `${r.Date}|${ev.trim()}|${dep.trim()}`,
        ms, au,
        ort: _ilk(r, [["AvgH", "AvgD", "AvgA"]]), enYuksek: _ilk(r, [["MaxH", "MaxD", "MaxA"]]),
      });
    }
  }
  return out;
}

// ---------------------------------------------------------------- takım adı eşleştirme
const _GEREKSIZ = new Set(["fc", "sk", "cf", "afc", "ac", "as", "sc", "fk", "cd", "club", "de", "the", "if", "bk", "ik", "sv",
  "vfb", "vfl", "tsg", "fsv", "ssc", "us", "rc", "ud", "sd", "rcd", "cs", "ca", "ss", "kv", "krc", "jk", "ff", "aik",
  "real", "sporting", "atletico", "united", "city", "town", "athletic", "calcio", "1", "u21", "u23", "ii", "b"]);
const _ESDEGER = { "marsilya": "marseille", "bukres": "bucuresti", "varsova": "warszawa", "prag": "praha",
  "lizbon": "lisbon", "kopenhag": "kobenhavn", "munih": "munchen", "koln": "koln", "napoli": "napoli", "roma": "roma",
  "man": "manchester", "utd": "united", "st": "saint", "nott'm": "nottingham", "wolves": "wolverhampton",
  "gladbach": "monchengladbach", "m'gladbach": "monchengladbach", "inter": "internazionale", "psg": "paris" };

function _sade(ad) {
  return ad.toLocaleLowerCase("tr").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/ı/g, "i").replace(/ß/g, "ss").replace(/ø/g, "o").replace(/æ/g, "ae").replace(/ł/g, "l")
    .replace(/[^a-z0-9' ]/g, " ").split(/\s+/).filter(Boolean)
    .map((t) => _ESDEGER[t] || t);
}

function _ikililer(s) { const b = new Map(); for (let i = 0; i < s.length - 1; i++) { const k = s.slice(i, i + 2); b.set(k, (b.get(k) || 0) + 1); } return b; }

function _dice(a, b) {
  if (!a || !b) return 0;
  if (a === b) return 1;
  const A = _ikililer(a), B = _ikililer(b);
  let ort = 0, na = 0, nb = 0;
  for (const v of A.values()) na += v;
  for (const v of B.values()) nb += v;
  for (const [k, v] of A) ort += Math.min(v, B.get(k) || 0);
  return na + nb ? 2 * ort / (na + nb) : 0;
}

// iki takım adının benzerliği (0-1)
function takimBenzer(x, y) {
  const a = _sade(x), b = _sade(y);
  const ga = a.filter((t) => !_GEREKSIZ.has(t) && t.length > 1), gb = b.filter((t) => !_GEREKSIZ.has(t) && t.length > 1);
  const A = ga.length ? ga : a, B = gb.length ? gb : b;
  const tam = _dice(A.join(""), B.join(""));
  // en iyi kelime eşleşmesi (kısaltmalar: "B. Dortmund" ~ "Dortmund"; "Leverkusen" ~ "Bayer Leverkusen")
  let kelime = 0;
  for (const s of A) for (const t of B) {
    if (s.length >= 5 && t.length >= 5 && (s.startsWith(t) || t.startsWith(s))) kelime = Math.max(kelime, 0.9);
    else if (s.length >= 4 && t.length >= 4) kelime = Math.max(kelime, _dice(s, t));
  }
  // baş harf kısaltması: "L. Varşova" ~ "Legia", "P. Thistle" ~ "Partick"
  let bas = 0;
  if ((a[0] && a[0].length === 1 && b[0] && b[0][0] === a[0]) || (b[0] && b[0].length === 1 && a[0] && a[0][0] === b[0])) bas = 0.5;
  return Math.max(tam, kelime * 0.95, bas);
}

function _gunFark(t1, t2) {
  const d = (t) => { const [g, a, y] = t.split("."); return Date.UTC(+y, +a - 1, +g); };
  return Math.abs(d(t1) - d(t2)) / 86400000;
}

// iki maçın 1-X-2 olasılıklarının en büyük farkı (aynı maçsa küçük olur)
function _oranFark(mac, d) {
  const pn = _adilP(mac.ms);
  if (!pn || !d.ms || !d.ms.p) return 1;
  return Math.max(...pn.map((x, i) => Math.abs(x - d.ms.p[i])));
}

// Nesine maçı -> dünya maçı (ya da null). Tarih ±1 gün (saat dilimi). Kabul: iki takım da benziyor, ya da biri çok
// benziyor ve oranlar da birbirine çok yakın (Türkçe adlar: "Marsilya", "L. Varşova"). Kadın/genç takımları ve
// oranları çok farklı olanlar (yanlış eşleşme) reddedilir.
function dunyaEslestir(mac, dunya) {
  if (/\((K|U\d+)\)|\bU\d{2}\b|kadın/i.test(mac.ev + " " + mac.dep)) return null;
  let en = null, enPuan = 0;
  for (const d of dunya) {
    const gf = _gunFark(mac.gun, d.tarih);
    if (gf > 1) continue;
    const e = takimBenzer(mac.ev, d.ev), a = takimBenzer(mac.dep, d.dep);
    const of = _oranFark(mac, d);
    if (of > 0.15) continue;
    const ikisi = e >= 0.55 && a >= 0.55 && e + a >= 1.3;
    const biri = Math.max(e, a) >= 0.85 && Math.min(e, a) >= 0.3 && of <= 0.06;
    if (!ikisi && !biri) continue;
    const puan = e + a - 0.1 * gf - of;
    if (puan > enPuan) { enPuan = puan; en = d; }
  }
  return en;
}

// ---------------------------------------------------------------- tüm pazarlar (Kambi maç detayı)
// Nesine pazar kodu (MST) -> ad, sonuç adları (Nesine N sırası), olasılık toplamı. Sunucu (tools/kambi_detay.py)
// Kambi pazarlarını aynı anahtarla ("MST|SOV") ve aynı sırayla adil olasılığa çevirir.
const PAZAR_TANIM = {
  1: { ad: "MS", s: ["1", "X", "2"] }, 88: { ad: "İY", s: ["1", "X", "2"] }, 36: { ad: "2Y", s: ["1", "X", "2"] },
  92: { ad: "ÇŞ", s: ["1-X", "1-2", "X-2"], t: 2 }, 77: { ad: "İY ÇŞ", s: ["1-X", "1-2", "X-2"], t: 2 },
  89: { ad: "KG", s: ["Var", "Yok"] }, 720: { ad: "İY KG", s: ["Var", "Yok"] }, 821: { ad: "2Y KG", s: ["Var", "Yok"] },
  101: { ad: "{0}", s: ["Alt", "Üst"] }, 60: { ad: "İY {0}", s: ["Alt", "Üst"] },
  603: { ad: "Ev {0}", s: ["Alt", "Üst"] }, 604: { ad: "Dep {0}", s: ["Alt", "Üst"] },
  722: { ad: "Ev İY {0}", s: ["Alt", "Üst"] }, 723: { ad: "Dep İY {0}", s: ["Alt", "Üst"] },
  90: { ad: "İY/MS", s: ["1/1", "1/X", "1/2", "X/1", "X/X", "X/2", "2/1", "2/X", "2/2"] },
  100: { ad: "H({0})", s: ["1", "X", "2"] },
};
const PAZAR_SIRA = [1, 88, 36, 92, 77, 89, 720, 821, 101, 60, 603, 604, 722, 723, 90, 100];

// Nesine olayı (bülten EA öğesi) -> {"MST|SOV": [oran...]} (yalnız tanımlı pazarlar; kapalı oran null)
function nesinePazarlari(e) {
  const out = {};
  for (const m of e.MA || []) {
    const t = PAZAR_TANIM[m.MST];
    if (!t) continue;
    const k = `${m.MST}|${m.SOV ? String(m.SOV) : "0"}`;
    if (out[k]) continue;
    const o = t.s.map((_, i) => { const x = (m.OCA || []).find((y) => y.N === i + 1); return x && x.O > 1.0001 ? x.O : null; });
    if (o.some((x) => x)) out[k] = o;
  }
  return out;
}

function pazarAdi(k) {
  const [mst, sov] = k.split("|");
  const t = PAZAR_TANIM[mst];
  if (!t) return k;
  const s = +sov;
  return t.ad.replace("{0}", +mst === 100 ? (s > 0 ? "+" : "") + s : sov);
}

// Nesine oranları ile dünya karşılaştırması: [{ad, pazar, nesine, adil, p, pn, deger, kambi}]
// deger = nesine*p - 1 (Nesine oranı dünyanın adil oranından ne kadar yüksek); pn = Nesine'nin kendi adil olasılığı
function dunyaKarsilastir(mac, d) {
  const out = [];
  const ekle = (ad, pazar, nes, p, pn, kambi) => {
    if (nes && p) out.push({ ad, pazar, nesine: nes, p, pn, adil: 1 / p, deger: nes * p - 1, kambi });
  };
  const msKambi = d.ms && d.ms.kaynak === "Kambi";
  const pnMs = _adilP(mac.ms);
  ["1", "X", "2"].forEach((k, i) => ekle(k, "MS", mac.ms[i], d.ms.p && d.ms.p[i], pnMs && pnMs[i], msKambi));
  if (d.au && d.au.p) {
    const pnAu = _adilP([mac.ust, mac.alt]);
    ekle("2.5 Üst", "2.5", mac.ust, d.au.p[0], pnAu && pnAu[0], d.au.kaynak === "Kambi");
    ekle("2.5 Alt", "2.5", mac.alt, d.au.p[1], pnAu && pnAu[1], d.au.kaynak === "Kambi");
  }
  if (d.pz && mac.oz) {
    const anahtar = Object.keys(d.pz).filter((k) => mac.oz[k] && k !== "1|0" && !(k === "101|2.5" && d.au && d.au.p))
      .sort((a, b) => PAZAR_SIRA.indexOf(+a.split("|")[0]) - PAZAR_SIRA.indexOf(+b.split("|")[0]) || parseFloat(a.split("|")[1]) - parseFloat(b.split("|")[1]));
    for (const k of anahtar) {
      const t = PAZAR_TANIM[k.split("|")[0]], o = mac.oz[k], p = d.pz[k];
      if (!t || o.length !== p.length) continue;
      const pn = o.every((x) => x) ? _adilP(o).map((x) => x * (t.t || 1)) : null;
      const pad = pazarAdi(k);
      t.s.forEach((s, i) => ekle(`${pad} ${s}`, pad, o[i], p[i], pn && pn[i], true));
    }
  }
  return out;
}

if (typeof module !== "undefined") module.exports = { csvOku, dunyaMaclari, takimBenzer, dunyaEslestir, dunyaKarsilastir, nesinePazarlari, pazarAdi };

// Kambi (Unibet vb.) sade listesi (sunucudaki avrupa.json) -> dunyaMaclari biçimi
function avrupaMaclari(j) {
  return ((j && j.maclar) || []).map((x) => ({ tarih: x.tarih, ev: x.ev, dep: x.dep, lig: x.lig, anahtar: x.anahtar,
    ms: { p: x.ms, kaynak: "Kambi" }, au: x.au ? { p: x.au, kaynak: "Kambi" } : null, pz: x.pz || null }));
}
if (typeof module !== "undefined") module.exports.avrupaMaclari = avrupaMaclari;
