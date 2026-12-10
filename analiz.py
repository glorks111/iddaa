#!/usr/bin/env python3
"""Kullanım:  python analiz.py <iddaa.com maç linki veya maç no> [--nesine DOSYA] [--iddaa DOSYA]

--nesine / --iddaa: canlı bülten yerine kaydedilmiş bülten dosyası kullan (maç başladıktan sonra
maç öncesi oranları yeniden analiz etmek için; bkz. kayitlar/).

Örnek: python analiz.py https://www.iddaa.com/program/futbol/mac-detay/1/3365907/tum-oranlar
Rapor ekrana yazılır ve raporlar/<maç no>.md dosyasına kaydedilir.
"""
import os
import sys

import argparse

from iddaa_bot import veri
from iddaa_bot.veri import mac_no, mac_verisi
from iddaa_bot.analiz import analiz_et
from iddaa_bot.rapor import rapor


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("link")
    ap.add_argument("--nesine")
    ap.add_argument("--iddaa")
    arg = ap.parse_args()
    if arg.nesine:
        veri.DOSYA["nesine"] = arg.nesine
    if arg.iddaa:
        veri.DOSYA["iddaa"] = arg.iddaa
    no = mac_no(arg.link)
    mac = mac_verisi(no)
    a = analiz_et(mac)
    md = rapor(a)
    os.makedirs("raporlar", exist_ok=True)
    yol = os.path.join("raporlar", f"{no}.md")
    with open(yol, "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    print(f"\n[rapor kaydedildi: {yol}]")


if __name__ == "__main__":
    main()
