#!/usr/bin/env bash
# APK'yı gradle'sız derler: javac -> d8 -> aapt2 -> zipalign -> apksigner.
# Gerekenler: ANDROID_HOME (build-tools 35 + platform 34), JDK, python3, curl.
# İmza: KEYSTORE (yoksa build/debug.keystore üretilir), KS_PASS (varsayılan "iddaa123").
set -euo pipefail
cd "$(dirname "$0")/.."
SDK="${ANDROID_HOME:?ANDROID_HOME gerekli}"
BT="$SDK/build-tools/${BUILD_TOOLS:-35.0.0}"
PLAT="$SDK/platforms/android-${PLATFORM:-34}/android.jar"
PYODIDE="${PYODIDE_SURUM:-0.27.2}"
OUT=app/build
INDIR=app/.indirilen/pyodide-$PYODIDE
KS="${KEYSTORE:-$OUT/../debug.keystore}"
KS_PASS="${KS_PASS:-iddaa123}"
VCODE="${VERSION_CODE:-$(git rev-list --count HEAD 2>/dev/null || echo 1)}"
VNAME="${VERSION_NAME:-1.$VCODE}"

# 1) Pyodide çekirdeği + numpy/scipy/openblas (bir kez indirilir, sha256 doğrulanır)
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

# 2) assets
rm -rf "$OUT"
mkdir -p "$OUT/assets/pyodide" "$OUT/assets/py/iddaa_bot" "$OUT/assets/py/data" "$OUT/classes"
cp app/assets/* "$OUT/assets/"
cp "$INDIR"/* "$OUT/assets/pyodide/"
cp iddaa_bot/*.py "$OUT/assets/py/iddaa_bot/"
cp data/gecmis.json.gz "$OUT/assets/py/data/"
(cd "$OUT/assets/py" && python3 -c "import glob,json;print(json.dumps(sorted(glob.glob('iddaa_bot/*.py'))+sorted(glob.glob('data/*.gz'))))" > liste.json)

# 3) derleme
javac -nowarn --release 8 -classpath "$PLAT" -d "$OUT/classes" app/src/com/iddaa/anomali/*.java 2>&1 | grep -v "bootstrap classpath\|source value 8\|target value 8\|To suppress warnings\|^[0-9]* warning" || true
ls "$OUT"/classes/com/iddaa/anomali/MainActivity.class >/dev/null
"$BT/d8" --min-api 24 --lib "$PLAT" --output "$OUT" $(find "$OUT/classes" -name '*.class')
"$BT/aapt2" compile --dir app/res -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$PLAT" --manifest app/AndroidManifest.xml -A "$OUT/assets" "$OUT/res.zip" \
  --min-sdk-version 24 --target-sdk-version 34 --version-code "$VCODE" --version-name "$VNAME" \
  -0 whl -0 wasm -0 zip -0 gz
(cd "$OUT" && zip -q base.apk classes.dex)
"$BT/zipalign" -f -p 4 "$OUT/base.apk" "$OUT/hizali.apk"

# 4) imza
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -storepass "$KS_PASS" -keypass "$KS_PASS" -alias iddaa \
    -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Iddaa Anomali" >/dev/null 2>&1
fi
"$BT/apksigner" sign --ks "$KS" --ks-pass "pass:$KS_PASS" --out "$OUT/iddaa-anomali.apk" "$OUT/hizali.apk"
"$BT/apksigner" verify "$OUT/iddaa-anomali.apk"
ls -la "$OUT/iddaa-anomali.apk"
