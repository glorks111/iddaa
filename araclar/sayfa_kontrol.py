"""Üretilen sayfadaki JavaScript'in sözdizimini node ile kontrol eder (bozuk sayfa yayınlanmasın)."""
import re
import subprocess
import sys
import tempfile

html = open(sys.argv[1], encoding="utf-8").read()
betikler = re.findall(r"<script>(.*?)</script>", html, re.S)
if not betikler:
    sys.exit("sayfada <script> yok")
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
    f.write("\n".join(betikler))
r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
if r.returncode:
    print(r.stderr[-2000:])
    sys.exit("JavaScript hatası: sayfa yayınlanmadı")
print("sayfa JavaScript kontrolü tamam")
