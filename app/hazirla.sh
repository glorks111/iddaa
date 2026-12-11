#!/usr/bin/env bash
# Gradle derlemesinden önce çalışır: Pyodide çekirdeği + numpy/scipy (bir kez indirilir, sha256 doğrulanır),
# analiz motorunun Python dosyaları ve geçmiş maç veritabanı app/uretilen/ altına konur (assets olarak paketlenir).
# İmza anahtarı yoksa (KEYSTORE verilmemişse) app/debug.keystore üretilir.
set -euo pipefail
cd "$(dirname "$0")/.."
PYODIDE="${PYODIDE_SURUM:-0.27.2}"
INDIR=app/.indirilen/pyodide-$PYODIDE
OUT=app/uretilen

mkdir -p "$INDIR"
CDN="https://cdn.jsdelivr.net/pyodide/v$PYODIDE/full"
for f in pyodide.js pyodide.asm.js pyodide.asm.wasm python_stdlib.zip pyodide-lock.json; do
  [ -s "$INDIR/$f" ] || curl -fsSL --retry 4 -o "$INDIR/$f" "$CDN/$f"
done
python3 - "$INDIR" "$CDN" <<'PY'
import hashlib, json, os, subprocess, sys
d, cdn = sys.argv[1], sys.argv[2]
lock = json.load(open(os.path.join(d, "pyodide-lock.json")))
for ad in ("numpy", "scipy", "openblas"):
    p = lock["packages"][ad]
    yol = os.path.join(d, p["file_name"])
    if not (os.path.exists(yol) and hashlib.sha256(open(yol, "rb").read()).hexdigest() == p["sha256"]):
        subprocess.run(["curl", "-fsSL", "--retry", "4", "-o", yol, f"{cdn}/{p['file_name']}"], check=True)
        if hashlib.sha256(open(yol, "rb").read()).hexdigest() != p["sha256"]:
            sys.exit(f"sha256 uyuşmadı: {p['file_name']}")
print("pyodide paketleri hazır")
PY

rm -rf "$OUT"
mkdir -p "$OUT/pyodide" "$OUT/py/iddaa_bot" "$OUT/py/data"
cp "$INDIR"/* "$OUT/pyodide/"
cp iddaa_bot/*.py iddaa_bot/*.json "$OUT/py/iddaa_bot/"
# .gz uzantısı Android derlemesinde açılıp atılır: .bin adıyla konur, motor /app/data/gecmis.json.gz olarak yazar
cp data/gecmis.json.gz "$OUT/py/data/gecmis.bin"
(cd "$OUT/py" && python3 -c "import glob,json;print(json.dumps(sorted(glob.glob('iddaa_bot/*.py'))+sorted(glob.glob('iddaa_bot/*.json'))+sorted(glob.glob('data/*.bin'))))" > liste.json)

if [ -z "${KEYSTORE:-}" ] && [ ! -f app/debug.keystore ]; then
  keytool -genkeypair -keystore app/debug.keystore -storepass "${KS_PASS:-iddaa123}" -keypass "${KS_PASS:-iddaa123}" \
    -alias iddaa -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Iddaa Anomali" >/dev/null 2>&1
fi
echo "assets hazır: $OUT"
