// Hem Web Worker'da hem ana sayfada kullanılan Pyodide kurulum/çalıştırma kodu.
async function motorKur(kok, ilerleme) {
  ilerleme && ilerleme("motor");
  const p = await loadPyodide({ indexURL: kok + "pyodide/" });
  ilerleme && ilerleme("paket");
  await p.loadPackage(["numpy", "scipy"]);
  const liste = await (await fetch(kok + "py/liste.json")).json();
  p.FS.mkdirTree("/app/iddaa_bot");
  p.FS.mkdirTree("/app/data");
  p.FS.mkdirTree("/veri");
  for (const ad of liste) {
    const r = await fetch(kok + "py/" + ad);
    const ikili = ad.endsWith(".gz") || ad.endsWith(".bin");
    p.FS.writeFile("/app/" + ad.replace(/\.bin$/, ".json.gz"), ikili ? new Uint8Array(await r.arrayBuffer()) : await r.text());
  }
  p.FS.writeFile("/app/motor.py", await (await fetch(kok + "motor.py")).text());
  p.runPython("import sys; sys.path.insert(0, '/app'); import motor");
  return p;
}

function motorCalistir(p, link, veriler) {
  const dosyalar = {};
  for (const ad of ["nesine", "iddaa", "config"]) {
    if (veriler[ad]) { p.FS.writeFile("/veri/" + ad + ".json", veriler[ad]); dosyalar[ad] = "/veri/" + ad + ".json"; }
  }
  const f = p.globals.get("motor").calistir;
  try {
    return f(link, JSON.stringify(dosyalar));
  } finally {
    f.destroy && f.destroy();
    for (const ad of Object.keys(dosyalar)) { try { p.FS.unlink("/veri/" + ad + ".json"); } catch (e) {} }
  }
}
