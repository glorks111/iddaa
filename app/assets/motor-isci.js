// Analiz motoru arka plan iş parçacığında: arayüz hiç donmaz.
let kurSoz = null, py = null;
function kur(kok) {
  if (!kurSoz) {
    kurSoz = (async () => {
      importScripts(kok + "pyodide/pyodide.js", kok + "motor-ortak.js");
      py = await motorKur(kok, (asama) => postMessage({ tip: "asama", asama }));
    })();
    kurSoz.catch(() => { kurSoz = null; });
  }
  return kurSoz;
}
self.onmessage = async (e) => {
  const m = e.data;
  try {
    await kur(m.kok);
    if (m.tip === "baslat") { postMessage({ tip: "hazir" }); return; }
    if (m.tip === "analiz") {
      postMessage({ tip: "asama", asama: "tarama", id: m.id });
      postMessage({ tip: "sonuc", id: m.id, sonuc: motorCalistir(py, m.link, m.veriler) });
    }
  } catch (err) {
    postMessage({ tip: "hata", id: m.id, yazi: String((err && err.message) || err) });
  }
};
