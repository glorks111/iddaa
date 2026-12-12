"use strict";
const $ = (id) => document.getElementById(id);
const KOK = location.origin + "/";
const URL_NESINE = "https://cdnbulten.nesine.com/api/bulten/getprebultenfull";
const URL_IDDAA = "https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0";
const URL_CONFIG = "https://sportsbookv2.iddaa.com/sportsbook/get_market_config";
const GECMIS_ANAHTAR = "gecmis_v2";
const MAKS_GECMIS = 40;
const DERIN_PAZAR = 40;  // bu kadar pazarı olan maçlarda çapraz analiz derin olur

const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const yuzde = (p) => (p == null ? "-" : "%" + Math.round(p * 100));
const oran = (o) => (o == null ? "-" : Number(o).toFixed(2));
const ciz = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 30)));
function zamanYazi(t) {
  const d = new Date(t), p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
function bayrak(cc) {
  if (!cc || !/^[A-Z]{2}$/.test(cc)) return "🏳️";
  return String.fromCodePoint(...[...cc].map((c) => 0x1f1a5 + c.charCodeAt(0)));
}
function betikYukle(src) {
  return new Promise((coz, red) => {
    const s = document.createElement("script");
    s.src = src; s.onload = coz; s.onerror = () => red(new Error(src + " yüklenemedi"));
    document.head.appendChild(s);
  });
}

// ================================================================ veri
const Bulten = { metin: null, zaman: 0, veri: null, json: null, config: null, iddaa: null, iddaaZaman: 0 };

async function indir(url, zorunlu, ad) {
  try {
    const r = await fetch(url + (url.includes("?") ? "&" : "?") + "_=" + Date.now(), { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const t = await r.text();
    if (!t || t.length < 20) throw new Error("boş yanıt");
    return t;
  } catch (e) {
    if (zorunlu) throw new Error(ad + " alınamadı (" + e.message + "). İnternet bağlantını kontrol et.");
    return null;
  }
}

async function bultenAl(tazeSn) {
  if (Bulten.metin && Date.now() - Bulten.zaman < tazeSn * 1000) return Bulten.metin;
  const t = await indir(URL_NESINE, true, "Nesine bülteni");
  Bulten.metin = t;
  Bulten.zaman = Date.now();
  try { Bulten.json = JSON.parse(t); Bulten.veri = maclariCikar(Bulten.json); } catch (e) { Bulten.json = null; Bulten.veri = null; }
  return t;
}

function maclariCikar(j) {
  const sg = j.sg || {};
  const ligler = {};
  for (const l of sg.LA || []) ligler[l.LID] = l;
  const simdi = Date.now();
  const maclar = [];
  for (const e of sg.EA || []) {
    if (e.TYPE !== 1 || !e.MA || !e.MA.length) continue;
    if (e.ESD && e.ESD < simdi) continue;
    let ms = null, au = null, kg = null, mbs = null, iyms = null;
    for (const m of e.MA) {
      if (m.MST === 1 && !ms) { ms = m.OCA; mbs = m.MBS; }
      else if (m.MST === 101 && m.SOV === 2.5) au = m.OCA;
      else if (m.MST === 89 && !kg) kg = m.OCA;
      else if (m.MST === 90 && !iyms) iyms = m.OCA;
    }
    const o = (arr, n) => { const x = (arr || []).find((k) => k.N === n); return x ? x.O : null; };
    const lig = ligler[e.LC] || {};
    maclar.push({
      no: e.C, ev: e.HN, dep: e.AN, gun: e.D, gunAd: e.DAY, saat: e.T, esd: e.ESD || 0,
      lig: lig.N || "Diğer", cc: lig.CC, so: lig.SO || 99999, pazar: e.MA.length, mbs,
      ms: [o(ms, 1), o(ms, 2), o(ms, 3)], alt: o(au, 1), ust: o(au, 2), kgVar: o(kg, 1), kgYok: o(kg, 2),
      iy12: o(iyms, 3), iy21: o(iyms, 7), oz: nesinePazarlari(e),
    });
  }
  maclar.sort((a, b) => a.esd - b.esd || a.so - b.so);
  try { oranKaydet(maclar); } catch (e) { console.log("oran takibi: " + e.message); }
  return maclar;
}

// ================================================================ oran hareketi takibi
// Nesine bülteni açılış oranı vermez: uygulama her maçın oranlarını İLK GÖRDÜĞÜ anda telefona kaydeder ve
// sonraki her bülten yüklemesinde güncel oranla karşılaştırır. Sert düşüş = o sonuca para girmiş / bilgi gelmiş.
const TAKIP_ANAHTAR = "oranTakip_v1";
const TAKIP_ADLAR = ["MS 1", "MS X", "MS 2", "2.5 Alt", "2.5 Üst", "KG Var", "KG Yok", "İY/MS 1/2", "İY/MS 2/1"];
const DUSUS_ESIK = 0.08;          // %8 ve üstü düşüş işaretlenir
const DUSUS_SERT = 0.15;          // %15 ve üstü "sert"
const Takip = { veri: null };

function takipOku() {
  if (Takip.veri) return Takip.veri;
  try { Takip.veri = JSON.parse(localStorage.getItem(TAKIP_ANAHTAR)) || {}; } catch (e) { Takip.veri = {}; }
  return Takip.veri;
}

function oranlar7(m) { return [m.ms[0], m.ms[1], m.ms[2], m.alt, m.ust, m.kgVar, m.kgYok, m.iy12, m.iy21]; }

function oranKaydet(maclar) {
  const t = takipOku(), simdi = Date.now(), var_ = {};
  for (const m of maclar) {
    const o = oranlar7(m);
    if (!o.some((x) => x)) continue;
    var_[m.no] = 1;
    const k = t[m.no];
    if (!k) { t[m.no] = { t0: simdi, a: o, s: o, ts: simdi, esd: m.esd }; continue; }
    // ilk kayıtta olmayan pazar sonradan açıldıysa açılış değeri olarak onu al
    k.a = o.map((x, i) => k.a[i] || x);
    k.s = o; k.ts = simdi; k.esd = m.esd;
  }
  for (const no in t) if ((t[no].esd || 0) < simdi - 6 * 3600000 && !var_[no]) delete t[no];
  try { localStorage.setItem(TAKIP_ANAHTAR, JSON.stringify(t)); } catch (e) { /* yer yoksa geç */ }
}

// sunucunun (GitHub, 2 saatte bir) gördüğü ilk oranlar: uygulama açılmamış olsa da açılış bilinir
function sunucuAcilis(no) {
  const r = Radar.veri && Radar.veri.nesine && Radar.veri.nesine[no];
  if (!r) return null;
  const o = r.ilk.o, ms = o.ms || [], au = o.au || [], kg = o.kg || [], iy = o.iyms || [];
  return { t0: r.ilk.z * 1000, a: [ms[0], ms[1], ms[2], au[0], au[1], kg[0], kg[1], iy[2], iy[6]] };
}

// maçın en büyük oran düşüşü: {ad, ilk, simdi, dusus, saat} ya da null
// Nesine'de ilk görülen oranlar (telefon kaydı ya da daha eskiyse sunucu kaydı): oran kombinasyonları için
function acilisOranlari(no) {
  const yerel = takipOku()[no], sun = sunucuAcilis(no);
  const k = sun && (!yerel || sun.t0 < yerel.t0) ? sun : yerel;
  // en az 6 saat önceki kayıt: yeni görülen maçın "açılışı" şimdiki oranı olur, anlamsız
  if (!k || !k.a || Date.now() - k.t0 < 6 * 3600000) return null;
  return { ms: [k.a[0], k.a[1], k.a[2]], au: [k.a[3], k.a[4]], t0: k.t0 };
}

function hareket(no) {
  const yerel = takipOku()[no], sun = sunucuAcilis(no);
  if (!yerel) return null;
  let k = yerel;
  if (sun && sun.t0 < yerel.t0) k = { t0: sun.t0, a: sun.a.map((x, i) => x || yerel.a[i]), s: yerel.s, ts: yerel.ts };
  const liste = [];
  k.a.forEach((a, i) => {
    const s = k.s[i];
    if (a && s && a > 1) liste.push({ ad: TAKIP_ADLAR[i], ilk: a, simdi: s, dusus: 1 - s / a });
  });
  liste.sort((x, y) => y.dusus - x.dusus);
  return { liste, en: liste[0] && liste[0].dusus >= DUSUS_ESIK ? liste[0] : null, saat: (k.ts - k.t0) / 3600000, t0: k.t0 };
}

// ================================================================ dünya piyasası (football-data.co.uk, ücretsiz)
const DUNYA_ANAHTAR = "dunya_v2";
const Dunya = { maclar: null, avrupa: [], zaman: 0, es: {}, hata: null, yukleniyor: false };

async function dunyaYukle(zorla) {
  if (Dunya.yukleniyor) return;
  try {
    const k = JSON.parse(localStorage.getItem(DUNYA_ANAHTAR) || "null");
    if (k && !k.alindi) k.alindi = k.zaman;
    if (!zorla && k && Date.now() - k.alindi < 2 * 3600000) { Dunya.maclar = k.maclar; Dunya.avrupa = k.avrupa || []; Dunya.zaman = k.zaman; return; }
  } catch (e) { /* yeniden indir */ }
  Dunya.yukleniyor = true; Dunya.hata = null;
  try {
    let kaynak = DUNYA_AYNA;
    let metinler = await Promise.all(DUNYA_DOSYA.map((f) => indir(DUNYA_AYNA + f, false)));
    let zaman = 0;
    if (metinler.some(Boolean)) {
      const z = await indir(DUNYA_AYNA + "zaman.txt", false);
      zaman = z ? Date.parse(z.trim()) || 0 : 0;
    } else {
      kaynak = DUNYA_SITE;
      metinler = await Promise.all(DUNYA_DOSYA.map((f) => indir(DUNYA_SITE + f, false)));
    }
    const maclar = metinler.some(Boolean) ? dunyaMaclari(metinler) : [];
    // Avrupa büroları (Kambi): yalnız GitHub kopyasında (bugün + yarın, ~60 ülke)
    const av = await indir(DUNYA_AYNA + "avrupa.json", false);
    let avrupa = [];
    try { avrupa = av ? avrupaMaclari(JSON.parse(av)) : []; } catch (e) { avrupa = []; }
    Dunya.avrupa = avrupa;
    if (!maclar.length && !avrupa.length) {
      Dunya.hata = "Dünya oranları indirilemedi (GitHub ve football-data.co.uk). İnternet bağlantını kontrol edip ↻ Yenile'ye bas.";
      return;
    }
    Dunya.maclar = maclar;
    Dunya.zaman = zaman || Date.now();
    console.log("dünya oranları: " + maclar.length + " maç, kaynak " + kaynak);
    try { localStorage.setItem(DUNYA_ANAHTAR, JSON.stringify({ alindi: Date.now(), zaman: Dunya.zaman, maclar, avrupa })); } catch (e) { /* yer yok */ }
  } finally {
    Dunya.yukleniyor = false;
  }
}

function dunyaEsle() {
  Dunya.es = {};
  if (!Dunya.maclar || !Bulten.veri) return;
  for (const m of Bulten.veri) {
    // önce Betfair borsası / büro ortalaması (daha keskin), yoksa Avrupa bürosu (Kambi)
    // diğer pazarlar (İY, ÇŞ, KG, baremler, İY/MS, handikap) Kambi maç detayından gelir
    const f = dunyaEslestir(m, Dunya.maclar), k = dunyaEslestir(m, Dunya.avrupa || []);
    const d = f ? (k && k.pz ? Object.assign({}, f, { pz: k.pz }) : f) : k;
    if (d) Dunya.es[m.no] = { d, k: dunyaKarsilastir(m, d) };
  }
}

function enIyiFark(no) {
  const e = Dunya.es[no];
  return e ? e.k.slice().sort((a, b) => b.deger - a.deger)[0] || null : null;
}

// Kambi tek büro (marj yüksek, fiyatı yumuşak): değer eşiği %5 ve yalnız ihtimali %20+ sonuçlar. Uzak ihtimallerde
// (İY/MS 1/2, handikap uçları) kâr payını orantılı silmek ihtimali şişirir; ölçümde sahte "değer"lerin hepsi oradaydı.
function _handikap(x) { return /^H\(/.test(x.pazar); }
function degerMi(x) { return x.kambi ? x.deger >= 0.05 && x.p >= 0.2 && !_handikap(x) : x.deger >= DUNYA_DEGER_ESIK; }

function enIyiDeger(no) {
  const e = Dunya.es[no];
  return e ? e.k.filter(degerMi).sort((a, b) => b.deger - a.deger)[0] || null : null;
}

function enDeger(no) { return enIyiDeger(no); }

// Türk–Avrupa ayrışması: Nesine'nin kendi adil olasılığı Avrupa'dan belirgin yüksek (o sonuca para giriyor olabilir)
function ayrismaEsik(x) { return x.kambi ? 0.07 : 0.05; }
function ayrismalar(no) {
  const e = Dunya.es[no];
  if (!e) return [];
  return e.k.filter((x) => x.pn != null && x.pn - x.p >= ayrismaEsik(x) && !(x.kambi && _handikap(x)))
    .map((x) => Object.assign({ f: x.pn - x.p }, x)).sort((a, b) => b.f - a.f);
}

function degerRozet(no) {
  const x = enDeger(no);
  return x ? `<div class="dusus-rozet deger">💎 ${esc(x.ad)}: ${oran(x.nesine)} · dünya ${oran(x.adil)} · +%${Math.round(x.deger * 100)}</div>` : "";
}

function dunyaBolum(no) {
  const e = Dunya.es[no];
  if (!e) {
    return Dunya.maclar ? `<div class="tahmin dunya"><div class="tahmin-ust"><span class="tahmin-ad">🌍 Dünya piyasası</span></div>
      <div class="ek" style="margin-top:0">Bu maç Avrupa oran kaynaklarında bulunamadı (Avrupa bürosu verisi yalnız bugün ve yarının maçlarını kapsar).</div></div>` : "";
  }
  const kay = e.d.ms.kaynak === "BFE" ? "Betfair borsası" : e.d.ms.kaynak === "PS" ? "Pinnacle" : e.d.ms.kaynak === "Kambi" ? "Avrupa bürosu (Unibet/Kambi)" : "dünya bürolarının ortalaması";
  const satir = (x) => `<div class="dunya-satir ${degerMi(x) ? "iyi" : ayr.some((y) => y.ad === x.ad) ? "ayr" : x.deger <= -0.1 ? "kotu" : ""}">
    <span>${esc(x.ad)}</span><b>${oran(x.nesine)}</b><i>${oran(x.adil)}</i><small>${yuzde(x.p)}</small>
    <em>${x.deger >= 0 ? "+" : "−"}%${Math.abs(Math.round(x.deger * 100))}</em></div>`;
  const ana = e.k.filter((x) => x.pazar === "MS" || x.pazar === "2.5");
  const diger = e.k.filter((x) => !ana.includes(x));
  const iyi = e.k.filter(degerMi);
  const ayr = ayrismalar(no);
  const one = diger.filter((x) => degerMi(x) || ayr.some((y) => y.ad === x.ad));
  const pazarSay = new Set(diger.map((x) => x.pazar)).size;
  const kambiVar = e.k.some((x) => x.kambi);
  return `<div class="tahmin dunya"><div class="tahmin-ust"><span class="tahmin-ad">🌍 Dünya piyasası</span><span class="yuzde">${esc(kay)}</span></div>
    <div class="dunya-satir bas"><span>Sonuç</span><b>Nesine</b><i>Dünya adil</i><small>ihtimal</small><em>fark</em></div>
    ${ana.map(satir).join("")}
    ${one.length ? `<div class="ek" style="margin:6px 0 2px">Öne çıkan diğer pazarlar:</div>${one.map(satir).join("")}` : ""}
    ${diger.length ? `<details class="dunya-tum"><summary>Tüm pazarlar (${pazarSay} pazar, ${diger.length} sonuç)</summary>${diger.map(satir).join("")}</details>` : ""}
    ${iyi.length ? `<div class="ipucu">💎 <b>${iyi.map((x) => esc(x.ad)).join(", ")}</b>: Nesine dünya piyasasının adil oranından daha yüksek veriyor. Gerçek fırsat budur; ama oranlar ${zamanYazi(Dunya.zaman)} tarihli, o zamandan beri değişmiş olabilir.</div>`
      : '<div class="ek">Nesine bu maçta dünya piyasasından cömert değil (kâr payı yüzünden normal durum bu).</div>'}
    ${ayr.length ? `<div class="ek"><b style="color:#e8a33d">Turuncu</b> satır: Nesine o sonuca Avrupa'dan belirgin yüksek ihtimal veriyor (Türkiye'de o sonuca para giriyor olabilir).</div>` : ""}
    <div class="ek soluk">Eşleşen maç: ${esc(e.d.ev)} - ${esc(e.d.dep)} (${esc(e.d.tarih)}). ${e.d.ms.kaynak === "Kambi" ? "Kaynak: Kambi oran servisi (Unibet vb.), sunucu 2 saatte bir alır." : "MS/2.5 kaynağı: football-data.co.uk ücretsiz dosyası (canlı değildir)." + (kambiVar ? " Diğer pazarlar: Kambi (Unibet), 2 saatte bir." : "")}</div></div>`;
}

// ================================================================ oran eşleştirme motoru (eski "Oran analizi")
// Sunucu (.github/workflows/oran.yml) günde 3 kez bültendeki her maçı eşleştirme motoruyla analiz eder:
// YZ (oranı en benzer 400 eski maçın ağırlıklı sonucu) + eski excel yöntemi (15 oran seçimi x 4 tolerans,
// eşleşen maçlarda kaç kez geldi) + fırsat puanı. Sonuç veri/oran/ozet.json; rapor bu analizle birleştirilir.
const ORAN_ANAHTAR = "oran_esle_v1";
const OranE = { veri: null, hata: null, _idx: {} };

async function oranEYukle(zorla) {
  try {
    const k = JSON.parse(localStorage.getItem(ORAN_ANAHTAR) || "null");
    if (!zorla && k && Date.now() - k.alindi < 3 * 3600e3) { OranE.veri = k.veri; OranE._idx = {}; return; }
  } catch (e) { /* yeniden indir */ }
  const t = await indir(DUNYA_AYNA + "oran/ozet.json", false);
  if (!t) { OranE.hata = "eşleştirme verisi alınamadı"; return; }
  try { OranE.veri = JSON.parse(t); OranE._idx = {}; OranE.hata = null; } catch (e) { OranE.hata = "eşleştirme verisi bozuk"; return; }
  try { localStorage.setItem(ORAN_ANAHTAR, JSON.stringify({ alindi: Date.now(), veri: OranE.veri })); } catch (e) { /* yer yoksa her açılışta indirir */ }
}

function oranMac(no) { return OranE.veri && OranE.veri.maclar ? OranE.veri.maclar[String(no)] || null : null; }

// Eşleştirme motorunun sonuç adı -> iddaa analizinin adı ("MS|0", "AU|2.5 Üst", "IYMS|0/1", "SK|1-0" ...)
function oranAnahtar(ad) {
  const x = (v) => v.replace(/X/g, "0");
  let m;
  if ((m = ad.match(/^MS ([1X2])$/))) return "MS|" + x(m[1]);
  if ((m = ad.match(/^İY\/MS ([1X2]\/[1X2])$/))) return "IYMS|" + x(m[1]);
  if ((m = ad.match(/^İY ([1X2])$/))) return "IY|" + x(m[1]);
  if ((m = ad.match(/^İY (\d\.5 (Alt|Üst))$/))) return "IYAU|" + m[1];
  if ((m = ad.match(/^(\d\.5 (Alt|Üst))$/))) return "AU|" + m[1];
  if ((m = ad.match(/^Skor (\d-\d|Diğer)$/))) return "SK|" + m[1];
  if (/^KG (Var|Yok)$/.test(ad)) return "KG|" + ad;
  return "DIGER|" + ad;
}
function oranIndeks(no) {
  if (OranE._idx[no]) return OranE._idx[no];
  const om = oranMac(no);
  if (!om) return null;
  const ix = {};
  for (const [grup, liste] of Object.entries(om.g || {})) {
    for (const [ad, yz, esl, tutan, n, nes] of liste) {
      ix[oranAnahtar(ad)] = { grup, ad, p: yz != null ? yz / 100 : null, e: esl != null ? esl / 100 : null, t: tutan, n, oran: nes };
    }
  }
  return (OranE._idx[no] = ix);
}
// iddaa'nın kaynak tablosundaki satır -> eşleştirme motorunun en olası sonucu (aynı ad biçiminde)
const KAYNAK_ORAN = { "Maç sonucu": ["MS|", ""], "2.5 Alt/Üst": ["AU|2.5", "AU|"], "Karşılıklı gol": ["KG|", "KG|"], "İY / MS": ["IYMS|", "IYMS|"], "Skor": ["SK|", "SK|"] };
function oranKaynak(no, pazar) {
  const ix = oranIndeks(no), t = KAYNAK_ORAN[pazar];
  if (!ix || !t) return null;
  let en = null;
  for (const [k, v] of Object.entries(ix)) {
    if (!k.startsWith(t[0]) || v.p == null || k === "SK|Diğer") continue;
    if (!en || v.p > en.v.p) en = { k, v };
  }
  if (!en) return null;
  const kisa = en.k.slice(en.k.indexOf("|") + 1);
  return { ad: kisa, p: en.v.p, e: en.v.e, t: en.v.t, n: en.v.n };
}
// Bir iddaa seçiminin eşleştirme motorundaki karşılığı (banko / beş tahmin için)
function oranSecim(no, tur, ad) {
  const ix = oranIndeks(no);
  if (!ix || !ad) return null;
  if (tur === "Çifte Şans") {
    const [a, b] = ad.split("-");
    const x = ix["MS|" + a], y = ix["MS|" + b];
    return x && y && x.p != null && y.p != null ? { p: x.p + y.p } : null;
  }
  const k = tur === "MS" ? "MS|" + ad : tur === "KG" ? "KG|" + ad : tur === "Alt/Üst" ? "AU|" + ad : tur === "İY/MS" ? "IYMS|" + ad : null;
  return k && ix[k] && ix[k].p != null ? ix[k] : null;
}
function oranSecimSatir(no, tur, ad) {
  const x = oranSecim(no, tur, ad);
  if (!x) return "";
  const ayni = x.p >= 0.5;
  return `<div class="gecmis-satir">🎯 Eşleştirme motoru: <b>${yuzde(x.p)}</b>${x.n ? ` · oranı eşleşen ${x.n} eski maçta ${x.t} kez (${yuzde(x.e)})` : ""}${ayni ? "" : " · <b style=\"color:#e8a33d\">bu seçimi desteklemiyor</b>"}</div>`;
}
// iddaa modelinin (ortak) bir sonuç için olasılığı: fırsat kartlarında iki motoru yan yana koymak için
function iddaaP(o, ad) {
  const k = oranAnahtar(ad), d = k.slice(k.indexOf("|") + 1);
  if (k.startsWith("MS|") && o.ms) return o.ms.olasilik[d];
  if (k.startsWith("KG|") && o.kg) return d === "KG Var" ? o.kg.p_var : 1 - o.kg.p_var;
  if (k.startsWith("AU|") && o.au) {
    const [c, yon] = d.split(" "), z = (o.au.cizgiler || []).find((x) => String(x.cizgi) === c);
    return z ? (yon === "Üst" ? z.ust : 1 - z.ust) : null;
  }
  if (k.startsWith("IYMS|") && o.iyms && o.iyms.olasilik) return o.iyms.olasilik[d] != null ? o.iyms.olasilik[d] : o.iyms.olasilik[d.replace(/0/g, "X")];
  return null;
}
function enFirsat(no) {
  const om = oranMac(no);
  return om && om.f && om.f.length ? om.f[0] : null;
}

function oranBolum(no, o) {
  const om = oranMac(no), V = OranE.veri;
  if (!om) {
    return `<div class="tahmin oran-esle"><div class="tahmin-ust"><span class="tahmin-ad">🎯 Oran eşleştirme motoru</span></div>
      <div class="ek" style="margin-top:0">${V ? "Bu maç sunucunun son eşleştirme taramasında yok (tarama günde 3 kez yapılır; maç bültene sonradan girmiş olabilir)." : OranE.hata ? "Eşleştirme verisi alınamadı." : "Eşleştirme verisi yükleniyor…"}</div></div>`;
  }
  const h = [];
  h.push(`<div class="tahmin oran-esle"><div class="tahmin-ust"><span class="tahmin-ad">🎯 Oran eşleştirme motoru</span><span class="yuzde">${om.k} kombinasyon</span></div>
    <div class="ek" style="margin-top:0">Eski excel yöntemi: bu maçın oranlarına (${esc(om.q === "Nesine" ? "Nesine" : "Avrupa ortalaması")}) eşit/çok yakın oranlı sonuçlanmış maçlarda ne geldi. YZ = oranı en benzer 400 eski maçın ağırlıklı sonucu. Yukarıdaki dört kaynak tablosunda 5. kaynak olarak oy verir.</div>`);
  if (om.f && om.f.length) {
    h.push(`<div class="fark-bas">💰 Fırsatlar (eşleşmede %80+ gelmiş, oran 1,50+)</div>`);
    for (const f of om.f) {
      const ip = iddaaP(o, f.sonuc);
      const iki = ip != null ? (ip >= 0.5 ? `<span class="iyi">iddaa modeli de %${Math.round(ip * 100)}</span>` : `<b style="color:#e8a33d">iddaa modeli %${Math.round(ip * 100)} (desteklemiyor)</b>`) : "";
      h.push(`<div class="anomali deger"><div class="a-ana">${esc(f.sonuc)} <span class="oran-rozet">${oran(f.oran)}</span> <span class="yuzde">birleşik %${f.ihtimal}</span></div>
        <div class="a-alt">Eski maçlar ${f.tutan}/${f.n} (%${f.eslesme}) · YZ ${f.yz != null ? "%" + f.yz : "—"} · Avrupa ${f.avrupa_ihtimal != null ? "%" + f.avrupa_ihtimal : "yok"}${iki ? " · " + iki : ""}</div>
        <div class="acikla">Kombinasyon: ${esc(f.kombinasyon)} · fırsat puanı ${f.puan}${f.supheli && f.supheli.length ? " · ⚠️ " + f.supheli.map(esc).join(", ") : ""}</div></div>`);
    }
  }
  if (om.y && om.y.length) {
    h.push(`<div class="fark-bas">📊 Eski maçlarda %80+ gelen sonuçlar</div>`);
    h.push(om.y.map((y) => `<div class="fark-satir"><div><small>${esc(y.grup)} · ${esc(y.kombinasyon)} ±%${y.tolerans}</small><b>${esc(y.sonuc)}</b>${y.nesine_oran ? `<span class="oran-rozet">${oran(y.nesine_oran)}</span>` : ""}</div>
      <div class="fark-sag"><b class="p-yuksek">%${y.yuzde}</b><span>${y.tutan}/${y.n} maç · Nesine ${y.ima != null ? "%" + y.ima : "—"} veriyor</span></div></div>`).join(""));
  } else if (!(om.f && om.f.length)) {
    h.push(`<div class="ek">Bu maçta eski maçlarda %80+ gelen sonuç ya da fırsat yok.</div>`);
  }
  const gt = V && V.geritest;
  if (gt && gt.dilim) {
    h.push(`<div class="ek soluk">Geri test (${gt.test_mac} maç, ${esc(gt.baslangic || "")} sonrası, motor sadece öncesini görerek): ${gt.dilim.map((d) => `${esc(d.d)} denilenler gerçekte <b>%${Math.round(d.g * 100)}</b> tuttu (${d.n})`).join(" · ")}. Yani eşleşme yüzdesi gerçek ihtimalden yüksek çıkıyor; birleşik ihtimal bunu düzeltir.</div>`);
  }
  if (om.e && om.e.length) {
    h.push(`<details class="dunya-tum"><summary>Oranı en çok benzeyen ${om.e.length} eski maç</summary>
      <table class="oran-esl"><tr><th>Tarih</th><th>Maç</th><th>1 / X / 2</th><th>İY</th><th>MS</th></tr>
      ${om.e.map((x) => `<tr><td>${esc(x[0])}</td><td>${esc(x[1])}</td><td>${esc(x[2])}</td><td>${esc(x[4])}</td><td><b>${esc(x[5])}</b></td></tr>`).join("")}</table></details>`);
  }
  if (V && V.excel) h.push(`<div class="ek soluk">Tüm maçlar tek tabloda: <a href="${DUNYA_AYNA}oran/${encodeURIComponent(V.excel)}">Excel indir</a> · tarama ${zamanYazi(Date.parse(V.zaman))}</div>`);
  h.push("</div>");
  return h.join("");
}

// ================================================================ şüphe radarı
const RADAR_ANAHTAR = "radar_v1";
const Radar = { veri: null, zaman: 0 };

async function radarYukle(zorla) {
  try {
    const k = JSON.parse(localStorage.getItem(RADAR_ANAHTAR) || "null");
    if (!zorla && k && Date.now() - k.alindi < 3600000) { Radar.veri = k.veri; return; }
  } catch (e) { /* yeniden indir */ }
  const t = await indir(DUNYA_AYNA + "radar.json", false);
  if (!t) return;
  try { Radar.veri = JSON.parse(t); } catch (e) { return; }
  try { localStorage.setItem(RADAR_ANAHTAR, JSON.stringify({ alindi: Date.now(), veri: Radar.veri })); } catch (e) { /* yer yok */ }
}

function _adil3(o) {
  if (!o || o.some((x) => !x)) return null;
  const t = o.reduce((a, x) => a + 1 / x, 0);
  return o.map((x) => 1 / x / t);
}

// Avrupa'nın aynı maçtaki ilk ve son olasılıkları (sunucu görüntülerinden)
function dunyaGecmis(d) {
  const r = Radar.veri && Radar.veri.dunya;
  if (!r || !d) return null;
  return r[d.anahtar || `${d.tarih.replace(/\./g, "/")}|${d.ev}|${d.dep}`] || null;
}

const SUPHE_ORTA = 30, SUPHE_YUKSEK = 60;

// Şüphe puanı (0-100) ve sinyaller. Kanıt değildir: "para garip hareket ediyor" demektir.
function supheAnaliz(no) {
  const m = (Bulten.veri || []).find((x) => String(x.no) === String(no));
  if (!m) return null;
  const sin = [];
  const ekle = (puan, baslik, metin) => sin.push({ puan: Math.round(puan), baslik, metin });
  const adlar = ["1", "X", "2"];
  const e = Dunya.es[m.no];
  // 1) Türk–Avrupa ayrışması: Nesine bir sonuca Avrupa'dan belirgin yüksek ihtimal veriyor (oranı daha düşük).
  // Tüm pazarlara bakılır (MS, İY, ÇŞ, KG, baremler, İY/MS, handikap); en büyüğü puanlanır, çok pazarda varsa ek puan.
  // Kambi tek büro (Unibet, marj ~%11): yanlış alarm olmasın diye eşiği 7 puan (borsa/ortalama: 5).
  const ayr = ayrismalar(m.no);
  if (ayr.length) {
    const x = ayr[0], esik = ayrismaEsik(x);
    ekle(Math.min(40, (x.f - esik + 0.05) * 400), `Türk–Avrupa ayrışması: ${x.ad}`,
      `Nesine ${x.ad} sonucuna %${Math.round(x.pn * 100)} ihtimal veriyor, Avrupa %${Math.round(x.p * 100)}. Türkiye'de bu sonuca para giriyor olabilir.`);
    const pazarlar = [...new Set(ayr.map((y) => y.pazar))];
    if (pazarlar.length >= 3) ekle(10, `${pazarlar.length} pazarda ayrışma`,
      `Nesine ${ayr.slice(0, 4).map((y) => y.ad).join(", ")} sonuçlarında da Avrupa'dan yüksek ihtimal veriyor.`);
  }
  // 2) Tek piyasada düşüş: Nesine'de düştü, Avrupa'da kıpırdamadı
  const h = hareket(m.no);
  const dg = e ? dunyaGecmis(e.d) : null;
  const dus = {};
  if (h) for (const x of h.liste) dus[x.ad] = x.dusus;
  adlar.forEach((a, i) => {
    const d = dus["MS " + a] || 0;
    if (d < 0.10) return;
    const pw0 = dg && dg.ilk.o.ms ? dg.ilk.o.ms[i] : null, pw1 = dg && dg.son.o.ms ? dg.son.o.ms[i] : null;
    if (pw0 != null && pw1 != null && dg.son.z > dg.ilk.z) {
      const dp = pw1 - pw0;
      if (dp < 0.02) ekle(Math.min(40, d * 200), `Sadece Türkiye'de düştü: ${a}`,
        `Nesine'de ${a} oranı %${Math.round(d * 100)} düştü, Avrupa'da bu sonucun ihtimali ${dp >= 0 ? "neredeyse değişmedi" : "tersine azaldı"} (%${Math.round(pw0 * 100)} → %${Math.round(pw1 * 100)}). Türkiye'ye özel para ya da bilgi.`);
      else ekle(5, `Her yerde düştü: ${a}`, `Nesine'de %${Math.round(d * 100)} düştü, Avrupa'da da ihtimal arttı (%${Math.round(pw0 * 100)} → %${Math.round(pw1 * 100)}): muhtemelen herkesin bildiği bir haber (sakatlık, kadro).`);
    } else {
      ekle(Math.min(20, d * 100), `Nesine'de düştü: ${a}`, `Nesine'de ${a} oranı %${Math.round(d * 100)} düştü. Avrupa'nın hareketi bilinmiyor (maç dünya dosyasında yok ya da henüz tek görüntü var).`);
    }
  });
  // 3) Ters İY/MS: şike vakalarında sık oynanan 1/2 ve 2/1
  for (const ad of ["İY/MS 1/2", "İY/MS 2/1"]) {
    const d = dus[ad] || 0;
    if (d >= 0.15) ekle(Math.min(35, d * 150), `Ters İY/MS düştü: ${ad.slice(6)}`,
      `${ad} oranı %${Math.round(d * 100)} düştü. "İlk yarı geride, maç sonu önde" bahisleri Türkiye'deki şike soruşturmalarında en sık geçen bahislerdendir.`);
  }
  // 4) Birden çok pazarda aynı anda düşüş
  const pazar = new Set();
  if (h) for (const x of h.liste) if (x.dusus >= DUSUS_ESIK) pazar.add(x.ad.split(" ")[0] === "MS" ? "MS" : x.ad.startsWith("İY") ? "İY" : x.ad.includes("KG") ? "KG" : "AU");
  if (pazar.size >= 2 && sin.length) ekle(10, "Birden çok pazar", `Aynı maçta ${pazar.size} farklı pazarda %${Math.round(DUSUS_ESIK * 100)}+ düşüş var.`);
  if (sin.length) {
    if (m.pazar < 40) ekle(10, "Alt lig / az pazarlı maç", `Bu maçta yalnız ${m.pazar} pazar var; az izlenen maçlarda oranla oynamak kolaydır.`);
    const kalan = (m.esd - Date.now()) / 3600000;
    if (kalan > 0 && kalan < 6 && h && h.en) ekle(10, "Maça az kaldı", `Maça ${Math.max(1, Math.round(kalan))} saat kala hareket var.`);
  }
  const puan = Math.min(100, sin.reduce((a, x) => a + x.puan, 0));
  return { puan, sinyaller: sin.sort((a, b) => b.puan - a.puan), seviye: puan >= SUPHE_YUKSEK ? "yuksek" : puan >= SUPHE_ORTA ? "orta" : puan > 0 ? "dusuk" : "yok" };
}

function supheRozet(no) {
  const a = supheAnaliz(no);
  if (!a || a.puan < SUPHE_ORTA) return "";
  return `<div class="dusus-rozet suphe ${a.seviye}">🕵️ Şüphe ${a.puan} · ${esc(a.sinyaller[0].baslik)}</div>`;
}

function supheBolum(no) {
  const a = supheAnaliz(no);
  if (!a) return "";
  const ad = { yuksek: "Yüksek", orta: "Orta", dusuk: "Düşük", yok: "Yok" }[a.seviye];
  return `<div class="tahmin suphe-kart ${a.seviye}"><div class="tahmin-ust"><span class="tahmin-ad">🕵️ Şüphe radarı</span><span class="suphe-puan ${a.seviye}">${a.puan} · ${ad}</span></div>
    ${a.sinyaller.length ? a.sinyaller.map((x) => `<div class="suphe-satir"><div><b>${esc(x.baslik)}</b><em>+${x.puan}</em></div><span>${esc(x.metin)}</span></div>`).join("")
      : '<div class="ek" style="margin-top:0">Bu maçta şüpheli oran hareketi yok: Nesine ile Avrupa uyumlu, ani düşüş yok.</div>'}
    <div class="ek soluk">Radar "şike var" demez; "para garip hareket ediyor" der. Çoğu işaret masumdur (sakatlık, kadro, kalabalık oyuncu eğilimi). Şikeli olduğu bilinen maça bahis oynamak suçtur. Radarın isabeti, sunucuda biriken verilerle birkaç hafta sonra ölçülecek.</div></div>`;
}

function dususRozet(no) {
  const h = hareket(no);
  if (!h || !h.en) return "";
  const x = h.en;
  const kisa = x.ad.startsWith("MS ") ? x.ad.slice(3) : x.ad.replace("2.5 ", "").replace("KG Var", "KG V").replace("KG Yok", "KG Y");
  return `<div class="dusus-rozet ${x.dusus >= DUSUS_SERT ? "sert" : ""}">${x.dusus >= DUSUS_SERT ? "🚨" : "📉"} ${esc(kisa)}: ${oran(x.ilk)}→${oran(x.simdi)} −%${Math.round(x.dusus * 100)}</div>`;
}

function hareketBolum(no) {
  const h = hareket(no);
  if (!h) return "";
  const sure = h.saat < 1 ? "1 saatten az süredir" : `${Math.round(h.saat)} saattir`;
  const degisen = h.liste.filter((x) => Math.abs(x.dusus) >= 0.02);
  const satir = (x) => `<div class="hareket-satir ${x.dusus >= DUSUS_SERT ? "sert" : x.dusus >= DUSUS_ESIK ? "dusen" : x.dusus <= -0.02 ? "yukselen" : ""}">
    <span>${esc(x.ad)}</span><b>${oran(x.ilk)} → ${oran(x.simdi)}</b><em>${x.dusus > 0 ? "−" : "+"}%${Math.abs(Math.round(x.dusus * 100))}</em></div>`;
  return `<div class="tahmin hareket"><div class="tahmin-ust"><span class="tahmin-ad">📉 Oran hareketi</span><span class="yuzde">${sure} izleniyor</span></div>
    ${degisen.length ? degisen.map(satir).join("") : '<div class="ek" style="margin-top:0">İlk görüldüğünden beri ana oranlarda kayda değer değişiklik yok.</div>'}
    ${h.en ? `<div class="ek"><b>${esc(h.en.ad)}</b> oranı %${Math.round(h.en.dusus * 100)} düştü: bu sonuca para girmiş ya da yeni bilgi (sakatlık, kadro) gelmiş olabilir. Şike kanıtı değildir.</div>` : ""}
    <div class="ek soluk">Uygulama oranları maçı ilk gördüğü anda kaydeder; uygulamayı ne kadar sık açarsan takip o kadar uzun olur. Test (48 bin maç): oranı %20+ düşen maçlarda sonuç kapanış oranının beklediği kadar geldi; yani düşüşten <b>sonra</b> oynamak avantaj sağlamadı, düşen oran zaten doğru fiyattır.</div></div>`;
}


// ================================================================ analiz motoru
// Önce arka plan iş parçacığı (Web Worker) denenir: arayüz hiç donmaz. Olmazsa ana iş parçacığında, yalnızca
// analiz istenince kurulur (uygulamanın açılışı yine beklemez).
const Motor = {
  isci: null, mod: "isci", kurSoz: null, bekleyen: {}, sayac: 0, dinleyici: null, anaPy: null, hazir: false,
  baslat() {
    if (this.mod !== "isci") return Promise.reject(new Error("isci yok"));
    if (this.kurSoz) return this.kurSoz;
    this.kurSoz = new Promise((coz, red) => {
      let w;
      try { w = new Worker(KOK + "motor-isci.js"); } catch (e) { red(e); return; }
      const zaman = setTimeout(() => red(new Error("motor zaman aşımı")), 240000);
      w.onerror = (e) => {
        clearTimeout(zaman);
        red(new Error("isci: " + (e.message || "yüklenemedi")));
        for (const k in this.bekleyen) { this.bekleyen[k].red(new Error("Analiz motoru durdu (bellek yetmemiş olabilir).")); delete this.bekleyen[k]; }
      };
      w.onmessage = (e) => {
        const m = e.data;
        if (m.tip === "hazir") { clearTimeout(zaman); this.isci = w; this.hazir = true; coz(); }
        else if (m.tip === "asama") { this.dinleyici && this.dinleyici(m.asama); }
        else if (m.id != null && this.bekleyen[m.id]) {
          const b = this.bekleyen[m.id]; delete this.bekleyen[m.id];
          m.tip === "sonuc" ? b.coz(m.sonuc) : b.red(new Error(m.yazi));
        } else if (m.tip === "hata") { clearTimeout(zaman); red(new Error(m.yazi)); }
      };
      w.postMessage({ tip: "baslat", kok: KOK });
    });
    this.kurSoz.catch((e) => {
      console.log("Arka plan motoru kullanılamadı, ana iş parçacığına geçiliyor: " + e.message);
      this.mod = "ana"; this.kurSoz = null;
    });
    return this.kurSoz;
  },
  async analiz(link, veriler) {
    if (this.mod === "isci") { try { await this.baslat(); } catch (e) { /* yedeğe geç */ } }
    if (this.mod === "isci" && this.isci) {
      const id = ++this.sayac;
      return new Promise((coz, red) => {
        this.bekleyen[id] = { coz, red };
        this.isci.postMessage({ tip: "analiz", id, kok: KOK, link, veriler });
      });
    }
    if (!this.anaPy) {
      if (!window.loadPyodide) await betikYukle(KOK + "pyodide/pyodide.js");
      await ciz();
      this.anaPy = await motorKur(KOK, (a) => this.dinleyici && this.dinleyici(a));
      this.hazir = true;
    }
    this.dinleyici && this.dinleyici("tarama");
    await ciz();
    return motorCalistir(this.anaPy, link, veriler);
  },
};

// ================================================================ maç listesi
// bültendeki BÜTÜN maçlar listelenir (pazar sayısına göre filtre yok)
const Liste = { gun: null, ara: "", mod: null };

function macKart(m, ekRozet) {
  const derin = m.pazar >= DERIN_PAZAR;
  const ms = m.ms.map((o, i) => `<span><small>${["1", "X", "2"][i]}</small>${o ? oran(o) : "-"}</span>`).join("");
  const alt = [];
  if (m.alt && m.ust) alt.push(`A ${oran(m.alt)} Ü ${oran(m.ust)}`);
  if (m.kgVar) alt.push(`KG ${oran(m.kgVar)}`);
  return `<div class="mac" data-no="${m.no}">
    <span class="derin${derin ? "" : " az"}">${m.pazar} PAZAR</span>
    <div class="saat"><b>${esc(m.saat)}</b><small>MBS ${esc(m.mbs || "-")}</small></div>
    <div class="takimlar"><div>${esc(m.ev)}</div><div>${esc(m.dep)}</div><small>${esc(alt.join(" · ") || m.pazar + " pazar")}</small>${supheRozet(m.no)}${dususRozet(m.no)}${ekRozet || degerRozet(m.no)}</div>
    <div class="oranlar">${ms}</div>
  </div>`;
}

function gunEtiket(g, gunAd) {
  const p = (n) => String(n).padStart(2, "0");
  const fmt = (d) => `${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()}`;
  if (g === fmt(new Date())) return "Bugün";
  if (g === fmt(new Date(Date.now() + 86400000))) return "Yarın";
  return gunAd || g.slice(0, 5);
}

function listeCiz() {
  const maclar = Bulten.veri;
  if (!maclar) return;
  const gunler = [];
  const gunAd = {};
  for (const m of maclar) if (!gunler.includes(m.gun)) { gunler.push(m.gun); gunAd[m.gun] = m.gunAd; }
  if (!Liste.gun || !gunler.includes(Liste.gun)) Liste.gun = gunler[0];
  $("gunler").innerHTML = gunler.map((g) => {
    const sayi = maclar.filter((m) => m.gun === g).length;
    return `<button class="gun ${g === Liste.gun ? "secili" : ""}" data-gun="${g}"><b>${esc(gunEtiket(g, gunAd[g]))}</b><small>${g.slice(0, 5)} · ${sayi} maç</small></button>`;
  }).join("");
  const ara = Liste.ara.toLocaleLowerCase("tr");
  let secili = maclar.filter((m) => (ara || Liste.mod ? true : m.gun === Liste.gun) &&
    (!ara || (m.ev + " " + m.dep + " " + m.lig).toLocaleLowerCase("tr").includes(ara)));
  const dusenSayi = maclar.filter((m) => { const h = hareket(m.no); return h && h.en; }).length;
  const degerSayi = maclar.filter((m) => enDeger(m.no)).length;
  const supheSayi = maclar.filter((m) => { const x = supheAnaliz(m.no); return x && x.puan >= SUPHE_ORTA; }).length;
  const dugme = (id, mod, yazi) => { $(id).textContent = Liste.mod === mod ? "✕ Tümü" : yazi; $(id).classList.toggle("acik", Liste.mod === mod); };
  dugme("supheBtn", "suphe", `🕵️ Şüpheli (${supheSayi})`);
  dugme("dusenBtn", "dusen", `📉 Düşenler (${dusenSayi})`);
  const firsatSayi = OranE.veri ? maclar.filter((m) => enFirsat(m.no)).length : null;
  dugme("firsatBtn", "firsat", `🎯 Fırsat (${firsatSayi != null ? firsatSayi : OranE.hata ? "!" : "…"})`);
  dugme("degerBtn", "deger", `💎 Cömert (${Dunya.maclar ? degerSayi : Dunya.hata ? "!" : "…"})`);
  if (Liste.mod === "suphe") {
    const liste = secili.map((m) => ({ m, a: supheAnaliz(m.no) })).filter((x) => x.a && x.a.puan >= SUPHE_ORTA).sort((x, y) => y.a.puan - x.a.puan);
    $("maclar").innerHTML = liste.length ? `<div class="lig"><div class="lig-baslik">🕵️ Şüpheli oran hareketi · puana göre</div>${liste.map((x) => macKart(x.m)).join("")}</div>`
      : `<p class="bilgi">Şu an şüphe puanı ${SUPHE_ORTA}+ olan maç yok. Radar Nesine'deki düşüşleri ve Avrupa ile ayrışmayı izler; sunucu her 2 saatte oranları kaydeder, gün içinde tekrar bak.</p>`;
    $("bultenDurum").textContent = `Şüphe radarı · ${Radar.veri ? "sunucu verisi " + zamanYazi(Radar.veri.olusturma * 1000) : "sunucu verisi yok, yalnız telefon kaydı"}`;
    return;
  }
  if (Liste.mod === "firsat") {
    const liste = secili.filter((m) => enFirsat(m.no)).sort((a, b) => enFirsat(b.no).puan - enFirsat(a.no).puan);
    $("maclar").innerHTML = liste.length ? `<div class="lig"><div class="lig-baslik">🎯 Eşleştirme motorunun fırsatları · puana göre</div>${liste.map((m) => {
      const f = enFirsat(m.no);
      return macKart(m, `<div class="dusus-rozet">🎯 ${esc(f.sonuc)} @${oran(f.oran)} · eski maçlar ${f.tutan}/${f.n} · birleşik %${f.ihtimal}</div>`);
    }).join("")}</div>`
      : `<p class="bilgi">${OranE.veri ? "Şu an eski maçlarda %80+ gelmiş, 1,50+ oranlı sonuç yok." : (OranE.hata || "Eşleştirme verisi yükleniyor…")}</p>`;
    $("bultenDurum").textContent = `Oran eşleştirme · ${OranE.veri ? "tarama " + zamanYazi(Date.parse(OranE.veri.zaman)) + " · " + Object.keys(OranE.veri.maclar).length + " maç" : "yükleniyor"}`;
    return;
  }
  if (Liste.mod === "deger") {
    secili = secili.filter((m) => enDeger(m.no)).sort((a, b) => enDeger(b.no).deger - enDeger(a.no).deger);
    let yakin = "";
    if (!secili.length && Dunya.maclar) {
      const ilk5 = maclar.filter((m) => enIyiFark(m.no)).sort((a, b) => enIyiFark(b.no).deger - enIyiFark(a.no).deger).slice(0, 5);
      yakin = ilk5.length ? `<div class="lig"><div class="lig-baslik">Fırsat yok · Nesine'nin dünyaya en yakın olduğu 5 maç</div>${ilk5.map((m) => {
        const x = enIyiFark(m.no);
        return macKart(m, `<div class="dusus-rozet">${esc(x.ad)}: ${oran(x.nesine)} · dünya adil ${oran(x.adil)} · ${x.deger >= 0 ? "+" : "−"}%${Math.abs(Math.round(x.deger * 100))}</div>`);
      }).join("")}</div>` : "";
    }
    $("maclar").innerHTML = secili.length ? `<div class="lig"><div class="lig-baslik">💎 Nesine'nin dünya piyasasından yüksek oran verdiği maçlar</div>${secili.map((m) => macKart(m)).join("")}</div>`
      : `<p class="bilgi">${Dunya.maclar ? "Şu an Nesine'nin dünya piyasasından %3+ cömert olduğu maç yok. Bu normal: Nesine maç sonucunda ortalama %20 civarı kâr payı alıyor (dünya bürolarında %3-6), fırsat nadir çıkar. Oranı düşen maçlarda ya da Nesine oranı geç güncellediğinde çıkar; listeyi ara ara kontrol et." : (Dunya.hata || "Dünya oranları yükleniyor…")}</p>${yakin}`;
    $("bultenDurum").textContent = `Dünya piyasası · ${Object.keys(Dunya.es).length} maç eşleşti · ${Dunya.zaman ? "oranlar " + zamanYazi(Dunya.zaman) : Dunya.hata ? "indirilemedi" : "yükleniyor"}`;
    return;
  }
  if (Liste.mod === "dusen") {
    secili = secili.filter((m) => { const h = hareket(m.no); return h && h.en; })
      .sort((a, b) => hareket(b.no).en.dusus - hareket(a.no).en.dusus);
    $("maclar").innerHTML = secili.length ? `<div class="lig"><div class="lig-baslik">📉 Oranı en çok düşenler · ilk görüldüğü andan bu yana</div>${secili.map((m) => macKart(m)).join("")}</div>`
      : `<p class="bilgi">Henüz oranı %${Math.round(DUSUS_ESIK * 100)}+ düşen maç yok. Uygulama oranları ilk açılışta kaydeder; birkaç saat sonra tekrar bak.</p>`;
    $("bultenDurum").textContent = `Oran takibi · ${Object.keys(takipOku()).length} maç izleniyor`;
    return;
  }
  // lig gruplarına ayır (ilk maçın saatine göre sıralı)
  const gruplar = [];
  const indeks = {};
  for (const m of secili) {
    const k = m.lig + "|" + (ara ? m.gun : "");
    if (!(k in indeks)) { indeks[k] = gruplar.length; gruplar.push({ lig: m.lig, cc: m.cc, gun: ara ? m.gun : "", maclar: [] }); }
    gruplar[indeks[k]].maclar.push(m);
  }
  $("maclar").innerHTML = gruplar.length ? gruplar.map((g) => `<div class="lig">
      <div class="lig-baslik">${bayrak(g.cc)} ${esc(g.lig)}${g.gun ? " · " + esc(g.gun.slice(0, 5)) : ""}</div>
      ${g.maclar.map((m) => macKart(m)).join("")}</div>`).join("")
    : `<p class="bilgi">${ara ? "Aramaya uyan maç yok." : "Bu gün için maç yok."}</p>`;
  $("bultenDurum").textContent = `Nesine bülteni · ${maclar.length} futbol maçının hepsi · güncelleme ${zamanYazi(Bulten.zaman).slice(6)} · maça dokun, analiz başlasın`;
}

async function listeYukle(zorla) {
  if (!Bulten.veri) $("maclar").innerHTML = '<div class="iskelet"></div>'.repeat(7);
  $("bultenDurum").textContent = "Maçlar Nesine'den alınıyor…";
  try {
    await bultenAl(zorla ? 0 : 60);
    dunyaEsle();
    listeCiz();
    if (!OranE.veri || zorla) oranEYukle(zorla).then(() => listeCiz()).catch((e) => console.log("oran: " + e.message));
    if (!Radar.veri || zorla) radarYukle(zorla).then(() => listeCiz()).catch((e) => console.log("radar: " + e.message));
    if (!Dunya.maclar || zorla) dunyaYukle(zorla).then(() => { dunyaEsle(); listeCiz(); })
      .catch((e) => { Dunya.hata = "Dünya oranları alınamadı: " + e.message; listeCiz(); });
  } catch (e) {
    $("bultenDurum").textContent = e.message;
    if (!Bulten.veri) $("maclar").innerHTML = `<p class="bilgi">Maç listesi alınamadı. İnternet bağlantını kontrol edip ↻ Yenile'ye bas.</p>`;
  }
}

// veri.mac_no ile aynı kural: linkten / düz sayıdan maç numarası
function macNo(link) {
  const s = String(link).trim();
  if (/^\d+$/.test(s)) return +s;
  const m = s.match(/\/mac-detay\/\d+\/(\d+)/);
  if (m) return +m[1];
  const n = s.match(/(?<!\d)\d{6,8}(?!\d)/g);
  return n ? +n[n.length - 1] : null;
}

// Motor 10+ MB bülteni baştan okumasın: yalnızca bu maçı içeren küçük bir kopya gönderilir
function kirp(no, nesineMetin, iddaaMetin) {
  let nesine = '{"sg":{"EA":[]}}', iddaa = null;
  try {
    const j = nesineMetin && Bulten.metin === nesineMetin && Bulten.json ? Bulten.json : nesineMetin ? JSON.parse(nesineMetin) : null;
    const e = j && ((j.sg || {}).EA || []).find((x) => x.C === no);
    if (e) nesine = JSON.stringify({ sg: { EA: [e] } });
  } catch (_) {}
  try {
    if (iddaaMetin) {
      const j = Bulten.iddaa && Bulten.iddaa.metin === iddaaMetin ? Bulten.iddaa.json : JSON.parse(iddaaMetin);
      Bulten.iddaa = { metin: iddaaMetin, json: j };
      const e = ((j.data || {}).events || []).find((x) => x.i === no);
      iddaa = JSON.stringify({ data: { events: e ? [e] : [] } });
    }
  } catch (_) {}
  return { nesine, iddaa };
}

async function iddaaAl(tazeSn) {
  if (Bulten.iddaa && Date.now() - Bulten.iddaaZaman < tazeSn * 1000) return Bulten.iddaa.metin;
  const t = await indir(URL_IDDAA, false);
  if (t) Bulten.iddaaZaman = Date.now();
  return t;
}

// ================================================================ günlük hak / reklam / Premium (yalnızca Android uygulamasında)
const HakDurum = { veri: null, bekleyen: null };
function hakVar() { return !!window.Hak; }
function hakOku() {
  if (!hakVar()) return null;
  try { HakDurum.veri = JSON.parse(window.Hak.durum()); } catch (e) {}
  return HakDurum.veri;
}
function tost(metin) {
  const t = $("tost");
  t.textContent = metin;
  t.classList.remove("gizli");
  clearTimeout(tost.z);
  tost.z = setTimeout(() => t.classList.add("gizli"), 3500);
}
function donemYazi(d) {
  return { P1W: "hafta", P1M: "ay", P3M: "3 ay", P6M: "6 ay", P1Y: "yıl" }[d] || "ay";
}
function hakCiz() {
  const d = HakDurum.veri;
  if (!d) return;
  const sinirsiz = d.premium || d.sinirsiz;
  const kalan = Math.max(0, d.ucretsiz - d.kullanilan);
  const cip = $("hakCip");
  if (d.reklamAktif === false && !d.premium) { cip.classList.add("gizli"); return; }  // reklam kapalı: sınır yok
  cip.classList.remove("gizli");
  cip.className = "hak-cip" + (sinirsiz ? " premium" : kalan === 0 ? " reklam" : "");
  $("hakIkon").textContent = sinirsiz ? "👑" : kalan ? "🎟️" : "📺";
  $("hakSayi").textContent = sinirsiz ? "Premium" : kalan ? `${kalan} ücretsiz` : "Reklamlı";
  // bugünkü ücretsiz haklar: kullanılan / kalan, ardından reklamlı analizler
  let h = "";
  for (let i = 0; i < d.ucretsiz; i++) h += i < d.kullanilan ? `<span class="dolu">✓</span>` : `<span class="bos">⚽</span>`;
  h += `<span class="rek">📺 ∞</span>`;
  $("hakNoktalar").innerHTML = sinirsiz ? "" : h;
  $("hakAciklama").textContent = sinirsiz
    ? "Premium aktif: sınırsız analiz, reklam yok."
    : kalan
      ? `Bugün ${kalan} reklamsız analiz hakkın var. Sonrasında her analizden önce kısa bir reklam izlenir. Reklam istemiyorsan Premium'a geç.`
      : `Bugünkü ${d.ucretsiz} reklamsız hakkını kullandın. Her yeni analiz için kısa bir reklam izlenir. Reklam istemiyorsan Premium'a geç.`;
  const ab = d.abonelik;
  $("premiumFiyat").textContent = ab ? `${ab.fiyat} / ${donemYazi(ab.donem)}` + (ab.deneme ? " · ücretsiz deneme" : "") : "Aylık abonelik";
  $("premiumAl").classList.toggle("gizli", !!d.premium);
  $("premiumYonet").classList.toggle("gizli", !d.premium);
  $("premiumAl").textContent = ab && ab.deneme ? "Ücretsiz dene, sonra " + ab.fiyat : "Premium'a geç";
  const m = $("hakMesaj");
  if (!d.premium && !ab && d.magaza !== "baglaniyor") { m.textContent = d.mesaj || "Abonelik şu an alınamıyor."; m.classList.remove("gizli"); }
  else m.classList.add("gizli");
}
function hakAc(baslik, reklamIcin) {
  hakOku();
  $("hakBaslik").textContent = baslik || "Analiz hakların";
  $("reklamKutu").classList.toggle("gizli", !reklamIcin);
  hakCiz();
  $("hakPencere").classList.remove("gizli");
}
window.hakDegisti = function (json, mesaj) {
  try { HakDurum.veri = JSON.parse(json); } catch (e) {}
  hakCiz();
  if (!$("ekranGecmis").classList.contains("gizli")) gecmisCiz();
  if (mesaj) tost(mesaj);
};
window.reklamSonucu = function (no, verildi, mesaj) {
  $("reklamIzle").disabled = false;
  const b = HakDurum.bekleyen;
  if (mesaj) tost(mesaj);
  if (!verildi || !b || String(b.no) !== String(no)) return;
  HakDurum.bekleyen = null;
  $("hakPencere").classList.add("gizli");
  analizEt(b.link, b.etiket);
};

// ================================================================ analiz akışı
let calisiyor = false;
function adim(ad) {
  const sira = ["oran", "motor", "tarama"];
  const i = sira.indexOf(ad);
  document.querySelectorAll("#adimlar li").forEach((li) => {
    const j = sira.indexOf(li.dataset.adim);
    li.className = j < i ? "bitti" : j === i ? "aktif" : "";
  });
}

async function analizEt(link, etiket) {
  if (calisiyor) return;
  const hakNo = macNo(link);
  if (hakVar() && hakNo) {
    const karar = window.Hak.izin(String(hakNo));
    if (karar === "reklam") {
      HakDurum.bekleyen = { no: hakNo, link, etiket };
      hakAc("Bu analiz için kısa bir reklam", true);
      return;
    }
  }
  calisiyor = true;
  $("analizMac").textContent = etiket || "Maç analizi";
  $("analizHata").classList.add("gizli");
  $("analizKapat").classList.add("gizli");
  $("analizPerde").classList.remove("gizli");
  adim("oran");
  const basla = Date.now();
  const sure = () => { $("analizSure").textContent = ((Date.now() - basla) / 1000).toFixed(0) + " sn · " + (Motor.mod === "isci" ? "arka plan motoru" : "ana motor") + (Motor.hazir ? " · hazır" : " · ısınıyor"); };
  sure();
  const sayac = setInterval(sure, 500);
  Motor.dinleyici = (a) => { if (a === "tarama") adim("tarama"); else adim("motor"); };
  try {
    // oranlar her analizde siteden yeniden çekilir (en fazla 20 sn eski)
    const [nesine, iddaa, config] = await Promise.all([
      bultenAl(20).catch(() => null),
      iddaaAl(20),
      Bulten.config ? Promise.resolve(Bulten.config) : indir(URL_CONFIG, false),
    ]);
    if (config) Bulten.config = config;
    if (!nesine && !iddaa) throw new Error("Oranlar alınamadı (Nesine ve iddaa.com yanıt vermedi). İnternet bağlantını kontrol et.");
    adim(Motor.hazir ? "tarama" : "motor");
    await ciz();
    const no = macNo(link);
    const k = no ? kirp(no, nesine, iddaa) : { nesine: nesine || '{"sg":{"EA":[]}}', iddaa };
    const veriler = { nesine: k.nesine, iddaa: k.iddaa, config };
    if (no) { const ac = acilisOranlari(no); if (ac) veriler.acilis = JSON.stringify(ac); }
    if (no) {  // takım formu, puan durumu, rekabet geçmişi (Nesine istatistik); alınamazsa analiz yine yapılır
      const tur = ["CornerAndCards", "LeagueTable", "CompetitionHistory"];
      const st = await Promise.all(tur.map((t) => indir(`https://apistats.nesine.com/api/v3/HeadToHead/${no}/${t}`, false)));
      tur.forEach((t, i) => { if (st[i]) veriler["takim_" + t] = st[i]; });
    }
    const ham = await Motor.analiz(link, veriler);
    const r = JSON.parse(ham);
    if (r.hata) throw new Error(r.hata);
    r.zaman = Date.now();
    r.link = link;
    if (hakVar() && r.no) {  // hak yalnızca başarılı analizde sayılır
      const once = (hakOku() || {}).kullanilan;
      window.Hak.harca(String(r.no));
      const d = hakOku() || {};
      hakCiz();
      if (!d.premium && !d.sinirsiz && d.kullanilan !== once) {
        const kalan = d.ucretsiz - d.kullanilan;
        const t = kalan <= 0 ? "Bugünkü reklamsız hakların bitti; sonraki analizler reklamla açılır. Premium ile reklamsız." : `${kalan} reklamsız hakkın kaldı.`;
        setTimeout(() => tost(t), 700);
      }
    }
    const g = gecmisOku().filter((x) => String(x.no) !== String(r.no));
    g.unshift(kayitIcin(r));
    gecmisYaz(g.slice(0, MAKS_GECMIS));
    $("analizPerde").classList.add("gizli");
    raporAc(r);
    if (Bulten.veri) listeCiz();
  } catch (e) {
    $("analizHata").textContent = e.message || String(e);
    $("analizHata").classList.remove("gizli");
    $("analizKapat").classList.remove("gizli");
    document.querySelectorAll("#adimlar li.aktif").forEach((li) => (li.className = ""));
  } finally {
    clearInterval(sayac);
    calisiyor = false;
  }
}

// ================================================================ rapor
function guc(p) {
  if (p >= 0.6) return '<span class="guc g3">Güçlü</span>';
  if (p >= 0.45) return '<span class="guc g2">Orta</span>';
  return '<span class="guc g1">Riskli</span>';
}
function gecmisSatir(s, n) {
  if (!s || s.p_gecmis == null) return "";
  const r = s.uyum === false ? '<span class="rozet celiski">⚠ Çelişkili</span>' : '<span class="rozet uyum">✓ Uyumlu</span>';
  return `<div class="gecmis-satir">📚 Geçmiş: benzer ${n || 500} maçta <b>${yuzde(s.p_gecmis)}</b> tuttu ${r}</div>`;
}
function formSatir(s) {
  if (!s || s.p_form == null) return "";
  const r = s.uyum_form === false ? '<span class="rozet celiski">⚠ Çelişkili</span>' : '<span class="rozet uyum">✓ Uyumlu</span>';
  return `<div class="gecmis-satir">📋 Form: son maçlara göre <b>${yuzde(s.p_form)}</b> ${r}</div>`;
}
function gucG(s) {
  if (s && (s.uyum === false || s.uyum_form === false)) return '<span class="guc g1">Çelişkili</span>';
  return guc(s ? (s.p_ortak != null ? s.p_ortak : s.p) : 0);
}
function secimSatir(s) {
  if (!s) return "";
  return `<div class="secim"><b>${esc(s.ad)}</b>${s.oran ? `<span class="oran-rozet">${oran(s.oran)}</span>` : ""}<span class="yuzde">olasılık ${yuzde(s.p)}${s.adil ? ` · adil oran ${oran(s.adil)}` : ""}</span></div>`;
}

function ozetHtml(r) {
  const o = r.ozet, m = o.mac, b = o.beklenen || {}, an = o.anomali || {};
  const h = [];
  const [gun, saat] = (m.tarih || "").split(" ");
  h.push(`<div class="mac-kart">
    <div class="tarih">${esc(gun || "")} · ${esc(saat || "")} · Maç no ${m.no}</div>
    <div class="vs"><b>${esc(m.ev)}</b><div class="xg">${b.gol_ev != null ? `${b.gol_ev.toFixed(1)} - ${b.gol_dep.toFixed(1)}` : "vs"}<small>beklenen gol</small></div><b>${esc(m.dep)}</b></div>
    <div class="alt">${b.korner_ev != null ? `Korner ${b.korner_ev} - ${b.korner_dep}` : ""}${b.kart_ev != null ? ` · Kart ${b.kart_ev} - ${b.kart_dep}` : ""}</div>
  </div>`);
  const t = an.tarama || {};
  const top = (t.ikili || 0) + (t.uclu || 0) + (t.dortlu || 0);
  h.push(`<div class="tarama-bandi">⚡ <b>${m.oran}</b> oran · <b>${m.pazar}</b> pazar · <b>${top >= 1e6 ? (top / 1e6).toFixed(1).replace(".", ",") + " milyon" : top.toLocaleString("tr")}</b> kombinasyon çapraz tarandı · oranlar ${zamanYazi(r.zaman)}</div>`);
  const na = anomaliSay(an);
  h.push(`<button class="anomali-cip${na ? "" : " yok"}" onclick="document.getElementById('anomaliler').scrollIntoView({behavior:'smooth'})">${na ? `🚨 <b>${na}</b> anomali bulundu · görmek için dokun ↓` : "✓ Bu maçta anomali yok · ayrıntı ↓"}</button>`);

  const gn = o.gecmis ? o.gecmis.n : null;
  h.push('<div class="bolum-bas">⭐ Beş tahmin</div>');
  if (o.banko) {
    const x = o.banko;
    h.push(`<div class="banko"><div class="tahmin-ad">🛡️ En sağlam seçim</div>
      <div class="secim"><b>${esc(x.ad)}</b><span class="oran-rozet">${oran(x.oran)}</span></div>
      <div class="ek">Model ${yuzde(x.p_ortak)} · geçmişte benzer ${gn} maçta ${yuzde(x.p_gecmis)}${x.p_form != null ? ` · form ${yuzde(x.p_form)}` : ""} · ${x.uyum_form ? "<b>üç kaynak aynı yönde</b>" : "ikisi aynı yönde"}</div>${oranSecimSatir(m.no, x.tur, x.ad)}</div>`);
  } else if (o.banko_dusen) {
    const x = o.banko_dusen;
    h.push(`<div class="banko yok"><div class="tahmin-ad">🛡️ En sağlam seçim</div><div class="ek"><b>${esc(x.ad)}</b> @${oran(x.oran)} aday olacaktı (model ve geçmiş aynı yönde) ama <b>takım formu çelişiyor</b> (form ${yuzde(x.p_form || 0)}). Bu maçı kupona koymamak daha doğru.</div></div>`);
  } else if (o.gecmis) {
    h.push(`<div class="banko yok"><div class="tahmin-ad">🛡️ En sağlam seçim</div><div class="ek">Bu maçta model ve geçmişin birlikte %60'ın üstünde verdiği 1.20+ oranlı seçim yok: sıkı maç, kupona koymadan önce iki kez düşün.</div></div>`);
  }
  if (o.kaynaklar && o.kaynaklar.length) h.push(kaynakBolum(o.kaynaklar, m.no));
  h.push(oranBolum(m.no, o));
  h.push(supheBolum(m.no));
  h.push(dunyaBolum(m.no));
  h.push(hareketBolum(m.no));
  if (o.fark && (o.fark.artik.length || o.fark.eksik.length)) h.push(farkBolum(o.fark));
  if (o.ms) {
    const p = o.ms.olasilik, sec = o.ms.secim.ad;
    const parca = (k, c) => `<div class="${c} ${k === sec ? "vurgu" : ""}" style="flex:${Math.max(p[k], 0.08)}">${k === "0" ? "X" : k} ${yuzde(p[k])}</div>`;
    h.push(`<div class="tahmin"><div class="tahmin-ust"><span class="tahmin-ad">Maç sonucu</span>${gucG(o.ms.secim)}</div>
      ${secimSatir(o.ms.secim)}${gecmisSatir(o.ms.secim, gn)}${formSatir(o.ms.secim)}${oranSecimSatir(m.no, "MS", o.ms.secim.ad)}
      <div class="ms-cubuk">${parca("1", "c1")}${parca("0", "c0")}${parca("2", "c2")}</div>
      ${o.ms.guvenli ? `<div class="ek">Daha güvenli: <b>Çifte Şans ${esc(o.ms.guvenli.ad)}</b> @${oran(o.ms.guvenli.oran)} · ${yuzde(o.ms.guvenli.p)}</div>` : ""}</div>`);
  }
  if (o.iyms && o.iyms.liste.length) {
    const [ilk, ...diger] = o.iyms.liste;
    h.push(`<div class="tahmin"><div class="tahmin-ust"><span class="tahmin-ad">İlk yarı / Maç sonucu</span>${guc(ilk.p + 0.25)}</div>
      ${secimSatir(ilk)}${ilk.p_gecmis != null ? `<div class="gecmis-satir">📚 Geçmiş: benzer maçlarda <b>${yuzde(ilk.p_gecmis)}</b>${o.iyms.gecmis_en ? " · en sık: " + o.iyms.gecmis_en.map((x) => `${esc(x.ad)} ${yuzde(x.p)}`).join(", ") : ""}</div>` : ""}
      <div class="cipler">${diger.map((x) => `<span class="cip">${esc(x.ad)}${x.oran ? ` @${oran(x.oran)}` : ""} · ${yuzde(x.p)}</span>`).join("")}</div>
      ${o.iyms.pazar_yok ? '<div class="ek">Bu maçta sitede İY/MS bahsi açılmamış; tahmin modelin iki yarıyı ayrı hesaplamasından.</div>' : ""}
      ${o.iyms.iy ? `<div class="ek">Sadece ilk yarı: <b>${esc(o.iyms.iy.ad)}</b>${o.iyms.iy.oran ? ` @${oran(o.iyms.iy.oran)}` : ""} · ${yuzde(o.iyms.iy.p)}</div>` : ""}</div>`);
  }
  if (o.au) {
    const sec = o.au.secim;
    h.push(`<div class="tahmin"><div class="tahmin-ust"><span class="tahmin-ad">Alt / Üst</span>${gucG(sec)}</div>
      ${secimSatir(sec)}${gecmisSatir(sec, gn)}${formSatir(sec)}${oranSecimSatir(m.no, "Alt/Üst", sec.ad)}
      <div class="cubuklar">${o.au.cizgiler.filter((c) => c.cizgi >= 1.5).map((c) => `<div class="cubuk-satir ${c.cizgi === 2.5 ? "secili" : ""}"><span>${c.cizgi} Üst</span><div class="cubuk"><div style="width:${Math.round(c.ust * 100)}%"></div>${c.gecmis != null ? `<i style="left:${Math.round(c.gecmis * 100)}%"></i>` : ""}</div><span>${yuzde(c.ust)}</span></div>`).join("")}</div>
      ${o.au.cizgiler[0].gecmis != null ? '<div class="ek">Çubuk = model · beyaz çizgi = geçmişte gerçekleşen</div>' : ""}
      ${o.au.deger ? `<div class="ipucu">💎 Fiyatı en iyi barem: <b>${esc(o.au.deger.ad)}</b> @${oran(o.au.deger.oran)} · ${yuzde(o.au.deger.p)}</div>` : ""}</div>`);
  }
  if (o.kg) {
    h.push(`<div class="tahmin"><div class="tahmin-ust"><span class="tahmin-ad">Karşılıklı gol</span>${gucG(o.kg.secim)}</div>
      ${secimSatir(o.kg.secim)}${gecmisSatir(o.kg.secim, gn)}${formSatir(o.kg.secim)}${oranSecimSatir(m.no, "KG", o.kg.secim.ad)}
      <div class="cubuklar"><div class="cubuk-satir"><span>KG Var</span><div class="cubuk"><div style="width:${Math.round(o.kg.p_var * 100)}%"></div>${o.kg.p_gecmis != null ? `<i style="left:${Math.round(o.kg.p_gecmis * 100)}%"></i>` : ""}</div><span>${yuzde(o.kg.p_var)}</span></div></div>
      ${o.kg.secim.p_ortak != null ? `<div class="ek">Model + geçmiş ortak olasılık: <b>${yuzde(o.kg.secim.p_ortak)}</b></div>` : ""}</div>`);
  }
  if (o.skor) {
    const s = o.skor;
    h.push(`<div class="tahmin"><div class="tahmin-ust"><span class="tahmin-ad">Skor tahmini</span><span class="yuzde">${esc(s.aciklama)}</span></div>
      <div class="skor-buyuk">${esc(s.tahmin)}</div>
      <div class="yuzde">ortak olasılık ${yuzde(s.p_ortak != null ? s.p_ortak : s.p)}${s.oran ? ` · oran ${oran(s.oran)}` : ""}${s.p_gecmis != null ? ` · geçmişte ${yuzde(s.p_gecmis)}` : ""}</div>
      ${s.ortak_en ? `<div class="ek">En olası 3 skor: ${s.ortak_en.map((x) => `<b>${esc(x.skor)}</b> ${yuzde(x.p)}`).join(" · ")} · üçü birlikte ${yuzde(s.ortak_en.reduce((a, x) => a + x.p, 0))}. Tek skor en iyi ihtimalle ~%10–15 tutar; bu yüzden skorlar maçtan maça benzer çıkar.</div>` : ""}
      <div class="skor-liste">${s.liste.map((x) => `<div><b>${esc(x.skor)}</b>${yuzde(x.p)} · ${oran(x.oran)}${x.p_gecmis != null ? `<div class="soluk">geçmiş ${yuzde(x.p_gecmis)}</div>` : ""}${x.en_iyi ? `<div class="iyi">en iyi ${oran(x.en_iyi)}</div>` : ""}</div>`).join("")}</div>
      ${s.liste.filter((x) => x.en_iyi).slice(0, 2).map((x) => `<div class="ipucu">💡 ${esc(x.skor)} için skor pazarı ${oran(x.oran)}, ama <b>${oran(x.en_iyi)}</b> veren yer: ${esc(x.en_iyi_yer)}</div>`).join("")}</div>`);
  }

  h.push(anomaliBolum(an));
  if (o.takim) h.push(takimBolum(o.takim));
  if (o.gecmis) h.push(gecmisBolum(o));
  if (o.kombinasyon) h.push(kombinasyonBolum(o.kombinasyon));
  return h.join("");
}

function farkBolum(f) {
  const kat = (x) => x.kat >= 1 ? `normalden %${Math.round((x.kat - 1) * 100)} daha olası` : `normalden %${Math.round((1 - x.kat) * 100)} daha az olası`;
  const satir = (x, c) => `<div class="fark-satir ${c}"><div><small>${esc(x.tur)}</small><b>${esc(x.ad)}</b>${x.oran ? `<span class="oran-rozet">${oran(x.oran)}</span>` : ""}</div>
    <div class="fark-sag">gelme ihtimali <b class="${x.p >= 0.6 ? "p-yuksek" : x.p >= 0.35 ? "p-orta" : "p-dusuk"}">${yuzde(x.p)}</b><span>ortalama maçta ${yuzde(x.taban)} · ${kat(x)}</span></div></div>`;
  return `<div class="tahmin fark"><div class="tahmin-ust"><span class="tahmin-ad">🔎 Bu maçın farkı</span></div>
    <div class="ek" style="margin-top:0">Yukarıdaki tahminlerle <b>uyumlu</b> olup bu maçta ortalama bir maça göre öne çıkan sonuçlar. Büyük yüzde gelme ihtimalidir.</div>
    ${f.artik.length ? `<div class="fark-bas">⬆️ Bu maçta daha olası</div>${f.artik.map((x) => satir(x, "artik")).join("")}` : ""}
    ${f.eksik.length ? `<div class="fark-bas">⬇️ Bu maçta daha az olası</div>${f.eksik.map((x) => satir(x, "eksik")).join("")}` : ""}</div>`;
}

function kaynakBolum(rs, no) {
  const ad = (x) => (x ? (x.ad === "0" ? "X" : x.ad.replace(/^0\//, "X/").replace(/\/0$/, "/X")) : "—");
  const hucre = (x, o, b) => `<div class="k-hucre ${x && o && x.ad === o.ad ? "ayni" : x ? "farkli" : ""}"><small>${b}</small><b>${esc(ad(x))}</b><span>${x ? yuzde(x.p) : "yetersiz"}</span></div>`;
  const satir = (r) => {
    const o = r.ortak, es = oranKaynak(no, r.pazar);
    const destek = r.destek + (es && o && es.ad === o.ad ? 1 : 0), kaynak = r.kaynak + (es ? 1 : 0), tam = destek === kaynak;
    return `<div class="k-satir"><div class="k-bas"><span>${esc(r.pazar)}</span><b>${esc(ad(o))}</b><em>${o ? yuzde(o.p) : ""}</em>
      <i class="${tam ? "tam" : destek * 2 > kaynak ? "yarim" : "zayif"}">${destek}/${kaynak} kaynak aynı</i></div>
      <div class="k-izgara">${hucre(r.tek, o, "1 · Tek pazar")}${hucre(r.capraz, o, "2 · Çapraz tarama")}${hucre(r.gecmis, o, "3 · Eski maçlar")}${hucre(r.form, o, "4 · Takım formu")}${hucre(es, o, "5 · Oran eşleştirme")}</div></div>`;
  };
  return `<div class="tahmin kaynak"><div class="tahmin-ust"><span class="tahmin-ad">🧮 Beş kaynak · ortak sonuç</span></div>
    <div class="ek" style="margin-top:0">Her kaynak <b>ayrı ayrı</b> değerlendirildi, büyük yazan <b>ortak sonuç</b>. Yeşil kutu ortak sonuçla aynı, kırmızı farklı diyor.</div>
    ${rs.map(satir).join("")}
    <div class="ek soluk">1: sadece o pazarın kendi oranı · 2: tüm oranların ikili/üçlü/dörtlü çapraz karşılaştırması · 3: bu oranlarla oynanmış 500 eski maçın gerçek sonucu · 4: son maçlar + puan durumu · 5: eşleştirme motoru (eski excel yöntemi + YZ, oranı eşleşen eski maçlar). Ortak sonuçta ağırlıklar eski maçlarla yapılan testten: form olasılığa ek bilgi katmadığı için oy vermez, ters derse uyarır ve en sağlam seçimi düşürür.</div></div>`;
}

function anomaliBolum(an) {
  const h = [];
  h.push('<div class="bolum-bas" id="anomaliler">🚨 Yakalanan anomaliler</div>');
  h.push('<div class="anomali-aciklama">Anomali = sitenin kendi oranlarının birbirini tutmadığı yer. Tahmin değildir, <b>fiyat</b> bilgisidir: bir sonucu zaten oynayacaksan en iyi nereden oynanır, onu söyler. Her kartın altındaki <b>👉</b> satırı ne demek olduğunu yazar.</div>');
  h.push(`<div class="ozet-kutular">
    <div><b>${an.mantik_sayisi || 0}</b><small>mantık hatası</small></div>
    <div><b>${an.arbitraj_sayisi || 0}</b><small>arbitraj</small></div></div>`);
  for (const x of an.ayni || []) {
    h.push(`<div class="anomali"><div class="a-ust">Aynı olay · farklı fiyat · fark %${Math.round(x.fark * 100)}</div>
      <div class="a-ana">${esc(x.fiyatlar[0].ad)} <span class="oran-rozet">${oran(x.fiyatlar[0].oran)}</span>${ihtimal(x.p)}</div>
      <div class="fiyatlar">${x.fiyatlar.map((f) => `<div><span>${esc(f.pazar)} → ${esc(f.ad)}</span><b>${oran(f.oran)}</b></div>`).join("")}</div>
      ${aciklaAyni(x)}</div>`);
  }
  for (const s of an.deger || []) {
    h.push(`<div class="anomali deger"><div class="a-ust">Cömert fiyat · değer tarafı</div>
      <div class="a-ana">${esc(s.ad)} <span class="oran-rozet">${oran(s.oran)}</span>${ihtimal(s.p)}</div>
      <div class="a-alt">${esc(s.pazar)} · adil oran ${oran(s.adil)} · sitenin ortalama fiyatından <b>%${Math.round(s.goreli * 100)}</b> daha iyi</div>${aciklaDeger(s)}</div>`);
  }
  for (const s of an.surpriz || []) {
    h.push(`<div class="anomali surpriz"><div class="a-ust">Sürpriz · yüksek oranlı</div>
      <div class="a-ana">${esc(s.ad)} <span class="oran-rozet">${oran(s.oran)}</span>${ihtimal(s.p)}</div>
      <div class="a-alt">${esc(s.pazar)} · adil oran ${oran(s.adil)} · sitenin ortalama fiyatından <b>%${Math.round(s.goreli * 100)}</b> daha iyi</div>${aciklaSurpriz(s)}</div>`);
  }
  for (const x of an.mantik || []) {
    h.push(`<div class="anomali"><div class="a-ust">Mantık hatası</div><div class="a-alt">${esc(x)}</div><div class="acikla">👉 Sitenin iki oranı mantıken birbiriyle çelişiyor (biri diğerinden düşük olamaz ama öyle). Genelde kısa sürede düzeltilir.</div></div>`);
  }
  if (!anomaliSay(an)) h.push('<div class="anomali yok"><div class="a-alt">Bu maçta site kendi oranları arasında belirgin bir tutarsızlık bırakmamış. Anomali her maçta çıkmaz; listede başka maçlara bak.</div></div>');
  return h.join("");
}

function aciklaAyni(x) {
  const f = x.fiyatlar, e = f[0], k = f[f.length - 1];
  return `<div class="acikla">👉 Listedekilerin hepsi <b>aynı sonuç</b> demek (biri olursa hepsi kazanır), ama oranları farklı. Bu sonucu oynayacaksan <b>${esc(e.pazar)} → ${esc(e.ad)} @${oran(e.oran)}</b> seç: ${oran(k.oran)} yerine aynı riskle %${Math.round((e.oran / k.oran - 1) * 100)} daha fazla kazanırsın. Tutma ihtimali yalnızca ${yuzde(x.p)}; bu bir "oyna" tavsiyesi değil.</div>`;
}

function aciklaDeger(s) {
  const arti = s.oran >= s.adil;
  return `<div class="acikla">👉 Bu bahsin tutma ihtimali <b>${yuzde(s.p)}</b>. Site her bahiste kendine pay keser; burada her zamankinden <b>daha az</b> kesmiş. ${arti ? `Oran (${oran(s.oran)}) adil orandan (${oran(s.adil)}) yüksek: nadir görülen, uzun vadede artı değerli bahis.` : `Yine de oran (${oran(s.oran)}) adil orandan (${oran(s.adil)}) düşük, yani site hâlâ kârda; bu maçta oynanabilecek <b>en az kötü</b> fiyatlardan biri, kazanç garantisi değil.`}</div>`;
}

function aciklaSurpriz(s) {
  return `<div class="acikla">👉 Tutma ihtimali düşük (<b>${yuzde(s.p)}</b>, yani 100 maçta ~${Math.round(s.p * 100)} kez), ama oranı bu ihtimale göre sitedeki diğer bahislerden cömert. Az parayla, çoğu zaman kaybedeceğini bilerek oynanır.</div>`;
}

function ihtimal(p) {
  const y = Math.round(p * 100), c = y >= 60 ? "yuksek" : y >= 35 ? "orta" : "dusuk";
  return `<div class="ihtimal ${c}"><span>Gelme ihtimali</span><b>%${y}</b><i><u style="width:${Math.max(2, y)}%"></u></i><small>100 maçta ~${y} kez</small></div>`;
}

function anomaliSay(an) {
  return (an.ayni || []).length + (an.deger || []).length + (an.surpriz || []).length + (an.mantik || []).length;
}

function takimBolum(t) {
  const harf = (f) => (f || "").split("").map((c) => `<i class="f-${c}">${c}</i>`).join("");
  const k = (x) => x.lig || x.genel || {};
  const sayi = (v, d = 2) => (v == null ? "-" : (+v).toFixed(d));
  const tb = (x) => x.tablo ? `${x.tablo.sira}. / ${x.tablo.takim_sayisi} · <b>${x.tablo.puan}</b> puan` : "-";
  const satir = (ad, f) => `<tr><th>${ad}</th><td>${f(t.ev)}</td><td>${f(t.dep)}</td></tr>`;
  const fo = t.form_olasilik;
  return `<div class="bolum-bas">📋 Takım analizi</div><div class="tahmin takim">
    <table class="takim-tablo"><tr><th></th><td><b>${esc(t.ev.ad)}</b></td><td><b>${esc(t.dep.ad)}</b></td></tr>
    ${satir("Puan durumu", tb)}
    ${satir("Son 6", (x) => `<span class="form">${harf((x.genel || {}).form)}</span>`)}
    ${satir("İç saha / dep.", (x) => `<span class="form">${harf((x.yer || {}).form)}</span>`)}
    ${satir("Attığı / yediği", (x) => `${sayi(k(x).atilan)} / ${sayi(k(x).yenen)}`)}
    ${satir("2.5 Üst · KG", (x) => k(x).ust25 != null ? `${yuzde(k(x).ust25)} · ${yuzde(k(x).kg)}` : "-")}
    ${satir("Korner +/−", (x) => `${sayi(k(x).korner_lehine, 1)} / ${sayi(k(x).korner_aleyhine, 1)}`)}
    ${satir("İY korner", (x) => sayi(k(x).iy_korner, 1))}
    </table>
    ${t.h2h && t.h2h.length ? `<div class="ek"><b>Aralarındaki maçlar:</b> ${t.h2h.map((x) => `${esc(x.ev)} <b>${esc(x.skor)}</b> ${esc(x.dep)}`).join(" · ")}</div>` : ""}
    ${fo ? `<div class="ek">Yalnız forma göre: 1 ${yuzde(fo["1"])} · X ${yuzde(fo["0"])} · 2 ${yuzde(fo["2"])} · 2.5 Üst ${yuzde(fo.ust25)} · KG ${yuzde(fo.kg)}</div>` : ""}
    <div class="ek soluk">Form ve puan durumu oranlara zaten yansır; burada onay/uyarı olarak kullanılır. Geri testte oran ile form aynı yöndeyken isabet daha yüksek çıktı.</div>
  </div>`;
}

function gecmisBolum(o) {
  const g = o.gecmis;
  const satir = (ad, model, gercek, beklenen) => `<div class="cubuk-satir g"><span>${ad}</span><div class="cubuk"><div style="width:${Math.round((model == null ? gercek : model) * 100)}%"></div><i style="left:${Math.round(gercek * 100)}%"></i></div><span>${yuzde(gercek)}</span></div>`;
  const h = [];
  h.push(`<div class="bolum-bas">📚 Bu oranlarla oynanan ${g.n} maç</div>`);
  h.push(`<div class="tahmin"><div class="ek" style="margin-top:0">${g.lig_sayisi || 22} ligde ${g.ilk_yil || 2012}'den beri oynanan ${g.toplam.toLocaleString("tr")} maç içinden kapanış oranları bu maça en çok benzeyen ${g.n} maçın <b>gerçek sonuçları</b>. Çubuk = bu maç için model, beyaz çizgi ve sağdaki yüzde = geçmişte gerçekleşen.</div>
    <div class="cubuklar">
      ${o.ms ? satir("MS 1", o.ms.olasilik["1"], g.ms["1"]) + satir("MS X", o.ms.olasilik["0"], g.ms["0"]) + satir("MS 2", o.ms.olasilik["2"], g.ms["2"]) : ""}
      ${o.au ? o.au.cizgiler.filter((c) => c.cizgi >= 1.5 && c.cizgi <= 3.5).map((c) => satir(c.cizgi + " Üst", c.ust, g.au[String(c.cizgi)])).join("") : ""}
      ${o.kg ? satir("KG Var", o.kg.p_var, g.kg) : ""}
      ${satir("İY 0.5Ü", null, g.iy_au["0.5"])}
      ${g.korner ? satir("Kor 9.5Ü", null, g.korner["9.5"]) : ""}
      ${g.kart ? satir("Kart 4.5Ü", null, g.kart["4.5"]) : ""}
    </div>
    <div class="ek">En sık skorlar: ${g.skor.slice(0, 5).map((x) => `<b>${esc(x.skor)}</b> ${yuzde(x.p)}`).join(" · ")}</div>
    <div class="ornekler">${g.ornek.map((x) => `<div><span class="soluk">${esc(x.tarih.slice(3))} · ${esc(x.lig)}</span><span>${esc(x.ev)} - ${esc(x.dep)}</span><b>${esc(x.skor)}</b><small>İY ${esc(x.iy)}</small></div>`).join("")}</div>
  </div>`);
  return h.join("");
}

// eski "oran tablosu" yöntemi: bu maçın oranlarından 1, 2, 3 ya da 4'ü aynı olan geçmiş maçların sonuçları
// geçmiş kaydı telefonda yer kaplamasın: kombinasyonların örnek maçları ve ikililerin skorları kaydedilmez
function kayitIcin(r) {
  const k = r.ozet && r.ozet.kombinasyon;
  if (!k) return r;
  return Object.assign({}, r, { ozet: Object.assign({}, r.ozet, { kombinasyon: Object.assign({}, k, {
    liste: k.liste.map((x) => ({ degisken: x.degisken, n: x.n, s: x.s, skor: x.degisken.length === 2 ? [] : x.skor })) }) }) });
}

const KOMB_AD = { "1": "MS 1", X: "MS X", "2": "MS 2", "Ü": "2.5 Üst", AH: "Asya H.", "1a": "MS 1 açılış", Xa: "MS X açılış", "2a": "MS 2 açılış", "Üa": "2.5Ü açılış" };
// "101|1.5|1" -> "1.5 Üst", "90|0|2" -> "İY/MS 1/2", "92|0|0" -> "ÇŞ 1-X"
function kombAd(v) {
  if (KOMB_AD[v]) return KOMB_AD[v];
  const [mst, sov, i] = v.split("|");
  const t = PAZAR_TANIM[mst];
  return t ? `${pazarAdi(mst + "|" + sov)} ${t.s[+i]}` : v;
}
const KombDurum = { k: null };
const _KS = ["MS 1", "MS X", "MS 2", "2.5 Üst", "KG Var"];
function _kombSatir(x) {
  const k = KombDurum.k, yz = (v) => Math.round(v * 100);
  const deg = (v) => (v === "AH" ? `${k.degiskenler[v] > 0 ? "+" : ""}${k.degiskenler[v]}` : oran(k.degiskenler[v]));
  const en = Math.max(x.sonuc["MS 1"], x.sonuc["MS X"], x.sonuc["MS 2"]);
  const iyms = Object.keys(x.sonuc).filter((q) => q.startsWith("İY/MS")).sort((a, b) => x.sonuc[b] - x.sonuc[a]).slice(0, 3);
  return `<details class="komb"><summary><span class="komb-ad">${x.degisken.map((v) => `<b>${esc(kombAd(v))}</b> ${deg(v)}`).join(" + ")}</span><small>${x.n.toLocaleString("tr")} maç</small>
    <span class="komb-say">${_KS.map((q) => `<i class="${["MS 1", "MS X", "MS 2"].includes(q) && x.sonuc[q] === en ? "en" : ""}">${yz(x.sonuc[q])}</i>`).join("")}</span></summary>
    <div class="komb-ic">
      <div>Skor: ${(x.skor || []).map((y) => `<b>${esc(y.skor)}</b> %${yz(y.p)}`).join(" · ")}</div>
      <div>İY/MS: ${iyms.map((q) => `<b>${esc(q.slice(6))}</b> %${yz(x.sonuc[q])}`).join(" · ")}</div>
      <div>İY: 1 %${yz(x.sonuc["İY 1"])} · X %${yz(x.sonuc["İY X"])} · 2 %${yz(x.sonuc["İY 2"])} · İY 0.5 Üst %${yz(x.sonuc["İY 0.5 Üst"])}</div>
      <div>Gol: 1.5 Üst %${yz(x.sonuc["1.5 Üst"])} · 3.5 Üst %${yz(x.sonuc["3.5 Üst"])}</div>
      ${x.ornek && x.ornek.length ? `<div class="ornekler">${x.ornek.map((y) => `<div><span class="soluk">${esc(y.tarih.slice(3))} · ${esc(y.lig)}</span><span>${esc(y.ev)} - ${esc(y.dep)}</span><b>${esc(y.skor)}</b><small>İY ${esc(y.iy)}</small></div>`).join("")}</div>` : ""}
    </div></details>`;
}
const _KBAS = `<div class="komb-bas"><span>Kombinasyon</span><span class="komb-say">${["1", "X", "2", "2.5Ü", "KG"].map((q) => `<i>${q}</i>`).join("")}</span></div>`;

// ikili kombinasyonlar çok (yüzlerce): seçilen orana göre süzülür, sayfa yalnız gösterileni çizer
function kombSec(v) {
  const k = KombDurum.k;
  if (!k) return;
  let l = k.liste.filter((x) => x.degisken.length === 2);
  l = v ? l.filter((x) => x.degisken.includes(v)) : l.slice().sort((a, b) => b.n - a.n).slice(0, 40);
  if (v) l.sort((a, b) => b.n - a.n);
  const el = document.getElementById("kombIkili");
  if (el) el.innerHTML = _KBAS + l.map(_kombSatir).join("") + (l.length ? "" : '<div class="ek">Bu oranla en az 30 eski maçı olan ikili kombinasyon yok.</div>');
}

function kombinasyonBolum(k) {
  if (k.adlar) k.liste.forEach((x) => { if (!x.sonuc) { x.sonuc = {}; k.adlar.forEach((ad, i) => (x.sonuc[ad] = x.s[i] / 1000)); } });
  KombDurum.k = k;
  const yz = (v) => Math.round(v * 100);
  const b = k.beklenen || {};
  const t = k.test;
  const dg = k.degiskenler || {};
  const sira = Object.keys(KOMB_AD).filter((v) => v in dg).concat(Object.keys(dg).filter((v) => !KOMB_AD[v]));
  const say = (r) => k.liste.filter((x) => x.degisken.length === r).length;
  const grup = (r, ac) => {
    const l = k.liste.filter((x) => x.degisken.length === r).sort((a, b) => b.n - a.n);
    return l.length ? `<details class="komb-grup"${ac ? " open" : ""}><summary>${r} oran aynı · ${l.length} kombinasyon</summary>${_KBAS}${l.map(_kombSatir).join("")}</details>` : "";
  };
  const ortak = (k.ortak || []).filter((x) => x.orta >= 0.12).slice(0, 14);
  const ikiliVar = say(2);
  return `<div class="bolum-bas">🧮 Oran kombinasyonları · ${k.liste.length} kombinasyon</div>
  <div class="tahmin"><div class="ek" style="margin-top:0">Bu maçın <b>${sira.length} oranı</b> ile kurulan kombinasyonlar: her birinde o oranları <b>aynı</b> olan eski maçlar (${(k.toplam || 0).toLocaleString("tr")} maç içinden) ve sonuçları (skor, İY/MS, MS, gol).</div>
    <div class="komb-ortak"><div class="komb-ortak-bas"><span>Sonuç</span><span>ortanca</span><span>en az–en çok</span><span>%60+ olan</span></div>
      ${ortak.map((x) => `<div><span>${esc(x.ad)}</span><b>%${yz(x.orta)}</b><small>%${yz(x.en_az)}–${yz(x.en_cok)}</small><i>${x.u60}/${k.liste.length}</i></div>`).join("")}</div>
    <div class="ek">Bütün kombinasyonların ortak görüşü: "%60+ olan" = o sonucun kaç kombinasyonda %60 ve üstü geldiği.</div>
    ${b["MS 1"] != null ? `<div class="komb-bas bu"><span>Bu maçın kendi oranı</span><span class="komb-say">${_KS.map((q) => `<i>${b[q] != null ? yz(b[q]) : "–"}</i>`).join("")}</span></div>` : ""}
    ${ikiliVar ? `<div class="komb-sec"><b>İkili kombinasyonlar (${ikiliVar})</b> · bir oran seç, onunla kurulan bütün ikililer:
      <select onchange="kombSec(this.value)"><option value="">En çok maçlı 40</option>${sira.map((v) => `<option value="${esc(v)}">${esc(kombAd(v))} ${v === "AH" ? dg[v] : oran(dg[v])}</option>`).join("")}</select></div>
      <div id="kombIkili"></div>` : ""}
    ${grup(1, false)}${grup(3, false)}${grup(4, false)}
    <div class="ek">MS 1-X-2, 2.5, açılışlar ve Asya handikap eski maçların <b>gerçek</b> oranları. 1.5/3.5/4.5, KG, İY, 2Y, İY/MS, İY ve takım baremleri, handikap ve çifte şans eski veride yok: her eski maç için gerçek 1-X-2 ve 2.5 oranından gol modeliyle <b>hesaplandı</b> (bürolar da bu pazarları büyük ölçüde bunlardan fiyatlar). Sonuçlar (skor, İY/MS…) gerçek.</div>
    ${t ? `<div class="ek soluk">Test: ${t.n.toLocaleString("tr")} eski maçta kombinasyon piyasadan belirgin ayrıldığında (${t.uyari} kez) sonuç piyasaya uydu. "Daha çok gelir" dediğinde kombinasyon %${t.yuksek[0]}, piyasa %${t.yuksek[1]}, gerçek <b>%${t.yuksek[2]}</b>; "daha az gelir" dediğinde kombinasyon %${t.dusuk[0]}, piyasa %${t.dusuk[1]}, gerçek <b>%${t.dusuk[2]}</b>. Tabloyu bilgi olarak oku, fırsat sinyali değil.</div>` : ""}
  </div>`;
}

function mdHtml(md) {
  const kap = document.createElement("div");
  kap.className = "md";
  kap.innerHTML = marked.parse(md, { gfm: true });
  kap.querySelectorAll("table").forEach((t) => {
    const d = document.createElement("div");
    d.className = "tablo";
    t.parentNode.insertBefore(d, t);
    d.appendChild(t);
  });
  return kap;
}

let acikRapor = null, oncekiEkran = "ekranMaclar";
function raporAc(r) {
  acikRapor = r;
  const el = $("rapor");
  el.innerHTML = r.ozet ? ozetHtml(r) : "";
  if (r.ozet && r.ozet.kombinasyon) kombSec("");
  const d = document.createElement("details");
  d.className = "detay";
  if (!r.ozet) d.open = true;
  d.innerHTML = "<summary>📄 Detaylı rapor (bütün tablolar)</summary>";
  d.appendChild(mdHtml(r.md));
  el.appendChild(d);
  const u = document.createElement("div");
  u.className = "uyari";
  u.textContent = "Tahminler sitenin kendi oranlarından türetilir; sakatlık, kadro gibi oranlara yansımamış bilgiyi bilmez. Anomali, sitenin kendi içinde tutarsız olduğu yerdir, kesin sonuç değildir. Bahis risk içerir; 18 yaş altı oynayamaz.";
  el.appendChild(u);
  $("raporBaslik").textContent = r.baslik || "Rapor";
  const acik = document.querySelector(".ekran:not(.gizli)");
  if (acik && acik.id !== "ekranRapor") oncekiEkran = acik.id;
  ekranGoster("ekranRapor");
  window.scrollTo(0, 0);
}
function raporKapat() {
  acikRapor = null;
  ekranGoster(oncekiEkran);
}

function paylasMetni(r) {
  const o = r.ozet;
  if (!o) return `${r.baslik} (${r.tarih})`;
  const s = [`⚽ ${o.mac.ev} - ${o.mac.dep} (${o.mac.tarih})`, "🔍 İddaa Anomali tahmini"];
  const u = (x) => (x && x.uyum === false ? " ⚠" : x && x.uyum ? " ✓" : "");
  if (o.banko) s.push(`🛡️ En sağlam: ${o.banko.ad} @${oran(o.banko.oran)}`);
  if (o.ms) s.push(`MS: ${o.ms.secim.ad} @${oran(o.ms.secim.oran)} (${yuzde(o.ms.secim.p)})${u(o.ms.secim)}`);
  if (o.iyms && o.iyms.liste[0]) s.push(`İY/MS: ${o.iyms.liste[0].ad}${o.iyms.liste[0].oran ? ` @${oran(o.iyms.liste[0].oran)}` : ` %${Math.round(o.iyms.liste[0].p * 100)}`}`);
  if (o.au) s.push(`Alt/Üst: ${o.au.secim.ad} @${oran(o.au.secim.oran)} (${yuzde(o.au.secim.p_ortak || o.au.secim.p)})${u(o.au.secim)}`);
  if (o.kg) s.push(`KG: ${o.kg.secim.ad} @${oran(o.kg.secim.oran)} (${yuzde(o.kg.secim.p_ortak || o.kg.secim.p)})${u(o.kg.secim)}`);
  if (o.skor) s.push(`Skor: ${o.skor.tahmin}`);
  const t = o.anomali && o.anomali.tarama;
  if (t) s.push(`⚡ ${((t.ikili + t.uclu + t.dortlu) / 1e6).toFixed(1)} milyon kombinasyon tarandı`);
  return s.join("\n");
}

// ================================================================ geçmiş
// Şimdilik herkese açık. Abonelere özel yapmak için derlemede GECMIS_PREMIUM=1 (Hak.durum().gecmisPremium).
function gecmisAcik() {
  const d = HakDurum.veri || hakOku();
  return !d || !d.gecmisPremium || d.premium || d.sinirsiz;
}
function gecmisOku() {
  try { return JSON.parse(localStorage.getItem(GECMIS_ANAHTAR)) || []; } catch (e) { return []; }
}
function gecmisYaz(g) {
  while (g.length) {
    try { localStorage.setItem(GECMIS_ANAHTAR, JSON.stringify(g)); return; } catch (e) { g.pop(); }
  }
  localStorage.removeItem(GECMIS_ANAHTAR);
}
function gecmisCiz() {
  const acik = gecmisAcik();
  const g = gecmisOku();
  $("gecmisKilit").classList.toggle("gizli", acik);
  $("gecmisBos").classList.toggle("gizli", !acik || g.length > 0);
  $("gecmis").innerHTML = !acik ? "" : g.map((r, i) => {
    const o = r.ozet || {};
    const cip = [];
    if (o.ms) cip.push(`MS ${o.ms.secim.ad}`);
    if (o.au) cip.push(o.au.secim.ad);
    if (o.kg) cip.push(o.kg.secim.ad);
    if (o.skor) cip.push(`Skor ${o.skor.tahmin}`);
    return `<li data-i="${i}"><div class="g-metin"><b>${esc(r.baslik)}</b><small>${esc(r.tarih || "")} · analiz ${zamanYazi(r.zaman)}</small>
      <div class="g-cipler">${cip.map((c, j) => `<span class="cip ${j === 0 ? "yesil" : ""}">${esc(c)}</span>`).join("")}</div></div>
      <button class="sil" data-sil="${i}" aria-label="Sil">×</button></li>`;
  }).join("");
}

// ================================================================ ekranlar ve olaylar
function ekranGoster(id) {
  document.querySelectorAll(".ekran").forEach((e) => e.classList.toggle("gizli", e.id !== id));
  $("altMenu").classList.toggle("gizli", id === "ekranRapor");
  document.querySelectorAll("#altMenu button").forEach((b) => b.classList.toggle("secili", b.dataset.ekran === id));
  if (id === "ekranGecmis") gecmisCiz();
}

window.geri = function () {
  if (!$("analizPerde").classList.contains("gizli")) {
    if (!calisiyor) $("analizPerde").classList.add("gizli");
    return true;
  }
  if (!$("linkPencere").classList.contains("gizli")) { $("linkPencere").classList.add("gizli"); return true; }
  if (!$("hakPencere").classList.contains("gizli")) { $("hakPencere").classList.add("gizli"); return true; }
  if (acikRapor) { raporKapat(); return true; }
  if (!$("ekranMaclar").classList.contains("gizli")) return false;
  ekranGoster("ekranMaclar");
  return true;
};

window.disaridanLink = function (l) {
  $("linkPencere").classList.add("gizli");
  analizEt(l, "Link analizi");
};

$("maclar").addEventListener("click", (e) => {
  const k = e.target.closest(".mac");
  if (!k) return;
  const m = (Bulten.veri || []).find((x) => String(x.no) === k.dataset.no);
  analizEt(k.dataset.no, m ? `${m.ev} - ${m.dep}` : "");
});
$("gunler").addEventListener("click", (e) => {
  const b = e.target.closest(".gun");
  if (!b) return;
  Liste.gun = b.dataset.gun;
  Liste.ara = ""; $("ara").value = "";
  listeCiz();
  window.scrollTo({ top: 0 });
});
$("ara").addEventListener("input", () => { Liste.ara = $("ara").value.trim(); listeCiz(); });
$("yenile").onclick = () => listeYukle(true);
for (const [id, mod] of [["supheBtn", "suphe"], ["firsatBtn", "firsat"], ["dusenBtn", "dusen"], ["degerBtn", "deger"]]) {
  $(id).onclick = () => { Liste.mod = Liste.mod === mod ? null : mod; listeCiz(); window.scrollTo({ top: 0 }); };
}
document.querySelectorAll("#altMenu button").forEach((b) => (b.onclick = () => ekranGoster(b.dataset.ekran)));
$("gecmis").addEventListener("click", (e) => {
  if (!gecmisAcik()) return;
  const sil = e.target.closest("[data-sil]");
  if (sil) {
    const g = gecmisOku(); g.splice(+sil.dataset.sil, 1); gecmisYaz(g); gecmisCiz();
    return;
  }
  const li = e.target.closest("li");
  if (li) raporAc(gecmisOku()[+li.dataset.i]);
});
$("gecmisPremium").onclick = () => hakAc();
$("raporGeri").onclick = () => raporKapat();
$("raporPaylas").onclick = () => {
  if (!acikRapor) return;
  const t = paylasMetni(acikRapor);
  if (window.Native) window.Native.paylas(t);
  else if (navigator.share) navigator.share({ text: t }).catch(() => {});
};
$("linkAc").onclick = () => { $("linkHata").classList.add("gizli"); $("linkPencere").classList.remove("gizli"); setTimeout(() => $("link").focus(), 50); };
$("linkKapat").onclick = () => $("linkPencere").classList.add("gizli");
$("linkPencere").addEventListener("click", (e) => { if (e.target.id === "linkPencere") $("linkPencere").classList.add("gizli"); });
$("yapistir").onclick = async () => {
  let t = "";
  try { t = window.Native ? window.Native.pano() : await navigator.clipboard.readText(); } catch (e) {}
  if (t) $("link").value = t.trim(); else $("link").focus();
};
function linkGonder() {
  const l = $("link").value.trim();
  if (!/\d{6,8}/.test(l)) {
    $("linkHata").textContent = "Linkte maç numarası bulunamadı.";
    $("linkHata").classList.remove("gizli");
    return;
  }
  $("linkPencere").classList.add("gizli");
  analizEt(l, "Link analizi");
}
$("linkAnaliz").onclick = linkGonder;
$("link").addEventListener("keydown", (e) => { if (e.key === "Enter") linkGonder(); });
$("analizKapat").onclick = () => $("analizPerde").classList.add("gizli");
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && Date.now() - Bulten.zaman > 120000 && !calisiyor) listeYukle(false);
});

$("hakCip").onclick = () => hakAc();
$("hakKapat").onclick = () => { HakDurum.bekleyen = null; $("hakPencere").classList.add("gizli"); };
$("hakPencere").addEventListener("click", (e) => { if (e.target.id === "hakPencere") { HakDurum.bekleyen = null; $("hakPencere").classList.add("gizli"); } });
$("reklamIzle").onclick = () => {
  const b = HakDurum.bekleyen;
  if (!b || !hakVar()) return;
  $("reklamIzle").disabled = true;
  window.Hak.reklamIzle(String(b.no));
};
$("premiumAl").onclick = () => hakVar() && window.Hak.abone();
$("premiumYonet").onclick = () => hakVar() && window.Hak.aboneligiYonet();
// sahip kodu (yalnızca GitHub sürümü): pencere başlığına 7 kez dokun
$("hakBaslik").addEventListener("click", () => {
  const d = HakDurum.veri;
  if (!d || !d.sahipKodu || d.sinirsiz) return;
  hakAc.dokun = (hakAc.dokun || 0) + 1;
  if (hakAc.dokun < 7) return;
  hakAc.dokun = 0;
  const kod = prompt("Sahip kodu");
  if (kod && !window.Hak.sahipKodu(kod)) tost("Kod yanlış.");
});

// ---------------------------------------------------------------- açılış
try { localStorage.removeItem("sadeceDerin"); } catch (e) {}
if (hakVar()) { hakOku(); hakCiz(); }
listeYukle(false);
const ilkLink = new URLSearchParams(location.search).get("link");
if (ilkLink) analizEt(ilkLink, "Link analizi");
setTimeout(() => Motor.baslat().catch(() => {}), 1200);  // motor arka planda ısınır, arayüzü bekletmez
