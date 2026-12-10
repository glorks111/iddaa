"use strict";
const $ = (id) => document.getElementById(id);
const KOK = location.origin + "/";
const URL_NESINE = "https://cdnbulten.nesine.com/api/bulten/getprebultenfull";
const URL_IDDAA = "https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0";
const URL_CONFIG = "https://sportsbookv2.iddaa.com/sportsbook/get_market_config";
const GECMIS_ANAHTAR = "gecmis_v1";
const MAKS_GECMIS = 40;

let py = null, pyYukleniyor = null, calisiyor = false, acikRapor = null;

// ------------------------------------------------------------ yardımcılar
function durum(yazi) {
  $("durum").classList.toggle("gizli", !yazi);
  $("durumYazi").textContent = yazi || "";
}
function hata(yazi) {
  $("hata").classList.toggle("gizli", !yazi);
  $("hata").textContent = yazi || "";
}
const bekle = (ms) => new Promise((r) => setTimeout(r, ms));
const ciz = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 30)));

function macNo(s) {
  s = String(s || "").trim();
  const m = s.match(/\/mac-detay\/\d+\/(\d+)/);
  if (m) return m[1];
  const t = s.match(/(?<!\d)\d{6,8}(?!\d)/g);
  return t ? t[t.length - 1] : null;
}

function gecmisOku() {
  try { return JSON.parse(localStorage.getItem(GECMIS_ANAHTAR)) || []; } catch (e) { return []; }
}
function gecmisYaz(g) {
  while (g.length) {
    try { localStorage.setItem(GECMIS_ANAHTAR, JSON.stringify(g)); return; }
    catch (e) { g.pop(); }  // kota dolarsa en eskileri at
  }
  localStorage.removeItem(GECMIS_ANAHTAR);
}
function zamanYazi(t) {
  const d = new Date(t);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

// ------------------------------------------------------------ Python motoru
async function motor() {
  if (py) return py;
  if (!pyYukleniyor) {
    pyYukleniyor = (async () => {
      durum("Analiz motoru açılıyor… (ilk seferde 20-40 sn)");
      await ciz();
      const p = await loadPyodide({ indexURL: KOK + "pyodide/" });
      durum("Hesap kütüphaneleri yükleniyor (numpy, scipy)…");
      await ciz();
      await p.loadPackage(["numpy", "scipy"]);
      const liste = await (await fetch(KOK + "py/liste.json")).json();
      p.FS.mkdirTree("/app/iddaa_bot");
      p.FS.mkdirTree("/veri");
      for (const ad of liste) {
        const metin = await (await fetch(KOK + "py/" + ad)).text();
        p.FS.writeFile("/app/" + ad, metin);
      }
      const motorKod = await (await fetch(KOK + "motor.py")).text();
      p.FS.writeFile("/app/motor.py", motorKod);
      p.runPython("import sys; sys.path.insert(0, '/app'); import motor");
      py = p;
      return p;
    })();
    pyYukleniyor.catch(() => { pyYukleniyor = null; });
  }
  return pyYukleniyor;
}

async function indir(url, ad, zorunlu) {
  try {
    const r = await fetch(url + (url.includes("?") ? "&" : "?") + "_=" + Date.now(), { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const metin = await r.text();
    if (!metin || metin.length < 20) throw new Error("boş yanıt");
    return metin;
  } catch (e) {
    if (zorunlu) throw new Error(ad + " indirilemedi: " + e.message + ". İnternet bağlantını kontrol et.");
    return null;
  }
}

// ------------------------------------------------------------ analiz akışı
async function analizEt(link) {
  if (calisiyor) return;
  link = (link || "").trim();
  hata("");
  if (!macNo(link)) { hata("Linkte maç numarası bulunamadı. nesine / iddaa.com / mackolik maç linki ya da 7 haneli maç no yapıştır."); return; }
  calisiyor = true;
  $("analizBtn").disabled = true;
  $("tekrarBtn").disabled = true;
  try {
    const motorSoz = motor();
    durum("Oranlar indiriliyor (Nesine tam bülten + iddaa.com)…");
    const [nesine, iddaa, config] = await Promise.all([
      indir(URL_NESINE, "Nesine bülteni", false),
      indir(URL_IDDAA, "iddaa.com bülteni", false),
      indir(URL_CONFIG, "iddaa.com pazar tanımı", false),
    ]);
    if (!nesine && !iddaa) throw new Error("Oranlar indirilemedi (Nesine ve iddaa.com yanıt vermedi). İnternet bağlantını kontrol et.");
    const p = await motorSoz;
    durum("Bütün oranlar çapraz taranıyor (milyonlarca kombinasyon)… 20-90 sn");
    await ciz();
    const dosyalar = {};
    const yaz = (url, ad, metin) => { if (metin) { p.FS.writeFile("/veri/" + ad, metin); dosyalar[url] = "/veri/" + ad; } };
    yaz(URL_NESINE, "nesine.json", nesine || '{"sg":{"EA":[]}}');
    yaz(URL_IDDAA, "iddaa.json", iddaa || '{"isSuccess":false,"data":{"events":[]}}');
    yaz(URL_CONFIG, "config.json", config || '{"isSuccess":false,"data":{}}');
    await ciz();
    const t0 = performance.now();
    const calistir = p.globals.get("motor").calistir;
    const sonuc = JSON.parse(calistir(link, JSON.stringify(dosyalar)));
    calistir.destroy && calistir.destroy();
    for (const ad of ["nesine.json", "iddaa.json", "config.json"]) { try { p.FS.unlink("/veri/" + ad); } catch (e) {} }
    if (sonuc.hata) throw new Error(sonuc.hata);
    sonuc.zaman = Date.now();
    sonuc.sure = Math.round((performance.now() - t0) / 1000);
    sonuc.link = link;
    const g = gecmisOku().filter((x) => String(x.no) !== String(sonuc.no));
    g.unshift(sonuc);
    gecmisYaz(g.slice(0, MAKS_GECMIS));
    durum("");
    gecmisCiz();
    raporAc(sonuc, true);
  } catch (e) {
    durum("");
    hata(e.message || String(e));
    if (acikRapor) { raporKapat(); }
  } finally {
    calisiyor = false;
    $("analizBtn").disabled = false;
    $("tekrarBtn").disabled = false;
  }
}

// ------------------------------------------------------------ rapor görünümü
function raporHtml(md) {
  const kap = document.createElement("div");
  kap.innerHTML = marked.parse(md, { gfm: true });
  // tabloları yatay kaydırılabilir yap
  kap.querySelectorAll("table").forEach((t) => {
    const d = document.createElement("div");
    d.className = "tablo";
    t.parentNode.insertBefore(d, t);
    d.appendChild(t);
  });
  // her "##" bölümünü açılır-kapanır kutuya al; Beş tahmin ve anomaliler açık
  const cocuklar = Array.from(kap.childNodes);
  const sonuc = document.createElement("div");
  let kutu = null;
  for (const c of cocuklar) {
    if (c.nodeType === 1 && c.tagName === "H2") {
      kutu = document.createElement("details");
      kutu.className = "bolum-kutu";
      const yazi = c.textContent;
      if (/Beş tahmin/.test(yazi)) kutu.classList.add("yildiz");
      if (/Beş tahmin|^2\. Anomaliler|^7\. Tahminler/.test(yazi)) kutu.open = true;
      const ozet = document.createElement("summary");
      ozet.appendChild(c);
      kutu.appendChild(ozet);
      sonuc.appendChild(kutu);
    } else if (kutu) {
      kutu.appendChild(c);
    } else {
      sonuc.appendChild(c);
    }
  }
  return sonuc;
}

function raporAc(r, yeni) {
  acikRapor = r;
  const el = $("rapor");
  el.innerHTML = "";
  el.appendChild(raporHtml(r.md));
  $("raporZaman").textContent = "Oranlar: " + zamanYazi(r.zaman) + (r.sure ? ` · ${r.sure} sn` : "");
  $("baslik").textContent = r.baslik || "Rapor";
  $("ana").classList.add("gizli");
  $("raporEkrani").classList.remove("gizli");
  $("geriBtn").classList.remove("gizli");
  $("paylasBtn").classList.toggle("gizli", !window.Native);
  window.scrollTo(0, 0);
  if (!yeni || history.state !== "rapor") history.pushState("rapor", "");
}

function raporKapat() {
  acikRapor = null;
  $("raporEkrani").classList.add("gizli");
  $("ana").classList.remove("gizli");
  $("geriBtn").classList.add("gizli");
  $("paylasBtn").classList.add("gizli");
  $("baslik").textContent = "İddaa Anomali";
}

function gecmisCiz() {
  const g = gecmisOku();
  const ul = $("gecmis");
  ul.innerHTML = "";
  $("gecmisBos").classList.toggle("gizli", g.length > 0);
  g.forEach((r, i) => {
    const li = document.createElement("li");
    const m = document.createElement("div");
    m.className = "g-metin";
    const b = document.createElement("b");
    b.textContent = r.baslik;
    const s = document.createElement("small");
    const ozet = (r.md.match(/\*\*Özet tahmin:\*\*(.*)/) || [, ""])[1].replace(/\*\*/g, "").trim();
    s.textContent = `${r.tarih || ""} · analiz ${zamanYazi(r.zaman)}` + (ozet ? "\n" + ozet : "");
    s.style.whiteSpace = "pre-line";
    m.append(b, s);
    const sil = document.createElement("button");
    sil.className = "sil";
    sil.textContent = "×";
    sil.setAttribute("aria-label", "Sil");
    sil.onclick = (e) => {
      e.stopPropagation();
      const g2 = gecmisOku();
      g2.splice(i, 1);
      gecmisYaz(g2);
      gecmisCiz();
    };
    li.append(m, sil);
    li.onclick = () => raporAc(r, false);
    ul.appendChild(li);
  });
}

// ------------------------------------------------------------ olaylar
window.geri = function () {
  if (acikRapor) { history.back(); return true; }
  return false;
};
window.addEventListener("popstate", () => { if (acikRapor) raporKapat(); });

window.disaridanLink = function (l) {
  if (acikRapor) { history.back(); }
  $("link").value = l;
  analizEt(l);
};

$("analizBtn").onclick = () => analizEt($("link").value);
$("link").addEventListener("keydown", (e) => { if (e.key === "Enter") analizEt($("link").value); });
$("yapistir").onclick = async () => {
  let t = "";
  try { t = window.Native ? window.Native.pano() : await navigator.clipboard.readText(); } catch (e) {}
  if (t) { $("link").value = t.trim(); } else { $("link").focus(); }
};
$("geriBtn").onclick = () => window.geri();
$("tekrarBtn").onclick = () => { if (acikRapor) { const l = acikRapor.link || String(acikRapor.no); history.back(); $("link").value = l; analizEt(l); } };
$("paylasBtn").onclick = () => {
  if (!acikRapor || !window.Native) return;
  const bes = (acikRapor.md.split("## ⭐ Beş tahmin")[1] || "").split("\n## ")[0].replace(/\*\*/g, "");
  window.Native.paylas(`${acikRapor.baslik} (${acikRapor.tarih})\n${bes.trim()}`);
};

gecmisCiz();
const ilk = new URLSearchParams(location.search).get("link");
if (ilk) { $("link").value = ilk; analizEt(ilk); }
else { setTimeout(() => motor().then(() => { if (!calisiyor) durum(""); }).catch(() => { if (!calisiyor) durum(""); }), 400); }  // motoru arka planda ısıt
