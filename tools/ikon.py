"""Uygulama simgesi: koyu zemin, yükselen yeşil çubuklar, tek kırmızı 'anomali' çubuğu. python tools/ikon.py"""
import struct
import zlib

import numpy as np


def png(yol, rgba):
    h, w, _ = rgba.shape
    ham = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))
    def parca(t, v):
        return struct.pack(">I", len(v)) + t + v + struct.pack(">I", zlib.crc32(t + v) & 0xFFFFFFFF)
    with open(yol, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + parca(b"IDAT", zlib.compress(ham, 9)) + parca(b"IEND", b""))


def ciz(n):
    S = 4  # süper örnekleme
    N = n * S
    y, x = np.mgrid[0:N, 0:N] + 0.5
    img = np.zeros((N, N, 4), np.float64)
    # yuvarlak köşeli kare zemin
    r = N * 0.22
    cx = np.clip(x, r, N - r)
    cy = np.clip(y, r, N - r)
    zemin = (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    t = y / N
    renk = np.stack([15 + 10 * t, 22 + 12 * t, 28 + 14 * t], -1)
    img[zemin, :3] = renk[zemin]
    img[zemin, 3] = 255
    # çubuklar
    cubuk = [(0.30, (47, 191, 113)), (0.42, (47, 191, 113)), (0.74, (239, 91, 91)), (0.56, (47, 191, 113))]
    bw = N * 0.12
    gap = N * 0.045
    x0 = (N - (4 * bw + 3 * gap)) / 2
    taban = N * 0.78
    for i, (yuk, c) in enumerate(cubuk):
        xa = x0 + i * (bw + gap)
        m = (x >= xa) & (x < xa + bw) & (y <= taban) & (y >= taban - yuk * N * 0.75) & zemin
        img[m, :3] = c
    # taban çizgisi
    m = (y > taban + N * 0.02) & (y < taban + N * 0.045) & (x > x0 - N * 0.03) & (x < N - x0 + N * 0.03)
    img[m, :3] = (143, 161, 174)
    img = img.reshape(n, S, n, S, 4).mean(axis=(1, 3))
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    import os
    for klasor, n in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        d = f"app/res/mipmap-{klasor}"
        os.makedirs(d, exist_ok=True)
        png(f"{d}/ic_launcher.png", ciz(n))
    print("simgeler yazıldı")
