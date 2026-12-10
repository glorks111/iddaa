"""Kombinasyon taraması: bütün seçenekleri ikili ve üçlü olarak birbiriyle karşılaştırır.

Her seçenek, maçın olası durumları (gol ızgarası / korner ızgarası) üzerinde bir olaydır. İki olay arasındaki
mantıksal ilişki (aynı, alt küme, ayrık, tümleyen) ve üç olay arasındaki ilişki (parçalama A = B ⊔ C, üçlü bölüntü
A ⊔ B ⊔ C = her şey, kesişim A = B ∩ C) modelden bağımsız, kesin olarak bulunur; sonra oranların bu ilişkiye
uyup uymadığı ölçülür.

Ölçek: n seçenek için n(n-1)/2 ikili ve n(n-1)(n-2)/6 üçlü kombinasyon. Üçlü ilişkiler ikili ilişki
matrisinden kesin budamayla bulunur (bir üçlü, ikili koşulları sağlamıyorsa o ilişkiyi kuramaz), yani bütün
üçlüler taranmış olur.
"""
import math
from collections import defaultdict

import numpy as np

from .model import GOL, KORNER
from .pazarlar import ANAHTAR

DESTEK_ESIK = 1e-7  # bu olasılığın altındaki durumlar (ör. bir yarıda 8 gol) göz ardı edilir


def _secenekler(satirlar, uzay, ctx):
    p = ctx.get(ANAHTAR[uzay])
    if p is None:
        return [], None
    destek = p > DESTEK_ESIK
    ss = [s for s in satirlar if s.sonuc.get("uzay") == uzay and s.oran > 1.0001 and s.p_model is not None]
    if not ss:
        return [], None
    B = np.stack([s.sonuc["maske"][destek] for s in ss]).astype(np.float32)
    return ss, B


def _iliski(B):
    C = B @ B.T  # kesişim büyüklükleri
    sz = np.diag(C).copy()
    S = B.shape[1]
    return C, sz, S


def tara(satirlar, ctx, sinir=40):
    sonuc = {"ikili": 0, "uclu": 0, "dortlu": 0, "parcalama3_sayisi": 0, "mantik": [], "parcalama": [], "bolunu": [], "iliski": [], "alt_kume_sayisi": 0,
             "parcalama_sayisi": 0, "kesisim_sayisi": 0, "bolunu_sayisi": 0}
    for uzay in ("gol", "korner", "kart"):
        ss, B = _secenekler(satirlar, uzay, ctx)
        n = len(ss)
        if n < 2:
            continue
        sonuc["ikili"] += n * (n - 1) // 2
        sonuc["uclu"] += n * (n - 1) * (n - 2) // 6
        sonuc["dortlu"] += n * (n - 1) * (n - 2) * (n - 3) // 24
        C, sz, S = _iliski(B)
        o = np.array([s.oran for s in ss])
        q = 1 / o
        pm = np.array([s.p_model for s in ss])
        pa = np.array([s.p_adil if s.p_adil else s.p_model for s in ss])

        esit = (C == sz[:, None]) & (C == sz[None, :])
        alt = (C == sz[:, None]) & (sz[:, None] < sz[None, :])  # alt[i,j]: i ⊂ j (kesin)
        ayrik = C == 0
        sonuc["alt_kume_sayisi"] += int(alt.sum())

        # ---------------- 1) ikili: alt küme mantığı (i ⊂ j ise i'nin oranı j'den yüksek olmalı)
        ii, jj = np.nonzero(alt)
        for i, j in zip(ii, jj):
            # oran oranı: o_i/o_j ; model oranı: p_j/p_i ; < 1 ise i, j'ye göre cimri
            gercek = o[i] / o[j]
            model = pm[j] / max(pm[i], 1e-9)
            if o[i] <= o[j]:
                sonuc["mantik"].append({"tur": "HATA", "dar": ss[i], "genis": ss[j], "skor": gercek / model,
                                        "aciklama": f"'{ss[i].ad}' ({ss[i].pazar}) olayı '{ss[j].ad}' ({ss[j].pazar}) "
                                                    f"olayının içinde ama oranı daha yüksek değil: {o[i]:.2f} ≤ {o[j]:.2f}. "
                                                    f"Her durumda '{ss[j].ad}' daha iyi."})

        # ---------------- 2) üçlü: parçalama A = B ⊔ C  → sentetik oran
        for a in range(n):
            altlar = np.nonzero(alt[:, a])[0]
            if len(altlar) < 2:
                continue
            for x_i, b in enumerate(altlar):
                for c in altlar[x_i + 1:]:
                    if not ayrik[b, c] or sz[b] + sz[c] != sz[a]:
                        continue
                    sonuc["parcalama_sayisi"] += 1
                    o_sent = 1 / (q[b] + q[c])
                    sonuc["parcalama"].append({"A": ss[a], "parcalar": (ss[b], ss[c]), "o_sent": o_sent,
                                               "kazanc": o_sent / o[a] - 1})

        # ---------------- 2b) dörtlü: parçalama A = B ⊔ C ⊔ D
        for a in range(n):
            altlar = np.nonzero(alt[:, a])[0]
            if len(altlar) < 3:
                continue
            boy = defaultdict(list)
            for d in altlar:
                boy[int(sz[d])].append(d)
            for x_i, b in enumerate(altlar):
                for c in altlar[x_i + 1:]:
                    if not ayrik[b, c]:
                        continue
                    kalan = sz[a] - sz[b] - sz[c]
                    if kalan <= 0:
                        continue
                    for d in boy.get(int(kalan), ()):
                        if d <= c or not ayrik[b, d] or not ayrik[c, d]:
                            continue
                        sonuc["parcalama3_sayisi"] += 1
                        o_sent = 1 / (q[b] + q[c] + q[d])
                        sonuc["parcalama"].append({"A": ss[a], "parcalar": (ss[b], ss[c], ss[d]), "o_sent": o_sent,
                                                   "kazanc": o_sent / o[a] - 1})

        # ---------------- 3) üçlü bölüntü: A ⊔ B ⊔ C = her şey (farklı pazarlardan)
        boy_index = defaultdict(list)
        for k in range(n):
            boy_index[int(sz[k])].append(k)
        ai, bi = np.nonzero(np.triu(ayrik, 1))
        for a, b in zip(ai, bi):
            kalan = S - sz[a] - sz[b]
            if kalan <= 0:
                continue
            for c in boy_index.get(int(kalan), ()):
                if c <= b or not ayrik[a, c] or not ayrik[b, c]:
                    continue
                if ss[a].pazar == ss[b].pazar == ss[c].pazar:
                    continue  # tek pazarın kendisi: zaten o pazarın kâr payı
                sonuc["bolunu_sayisi"] += 1
                sonuc["bolunu"].append({"secenekler": (ss[a], ss[b], ss[c]), "toplam": q[a] + q[b] + q[c]})

        # ---------------- 4) üçlü: kesişim A = B ∩ C → sitenin ilişki (korelasyon) fiyatı
        for a in range(n):
            ustler = np.nonzero(alt[a, :])[0]
            if len(ustler) < 2:
                continue
            for x_i, b in enumerate(ustler):
                for c in ustler[x_i + 1:]:
                    if C[b, c] != sz[a] or alt[b, c] or alt[c, b] or esit[b, c]:
                        continue
                    if ss[b].pazar == ss[c].pazar:
                        continue
                    sonuc["kesisim_sayisi"] += 1
                    lift_site = pa[a] / (pa[b] * pa[c])
                    lift_model = pm[a] / (pm[b] * pm[c])
                    sonuc["iliski"].append({"A": ss[a], "B": ss[b], "C": ss[c], "lift_site": lift_site,
                                            "lift_model": lift_model, "sapma": lift_site / lift_model - 1})

    sonuc["mantik"].sort(key=lambda x: x["skor"])
    # aynı olayın en iyi sentetik yolunu tut (aynı olay birçok pazarda satıldığı için)
    en_iyi = {}
    for x in sorted(sonuc["parcalama"], key=lambda x: -x["o_sent"]):
        anahtar = (x["A"].sonuc["uzay"], x["A"].sonuc["maske"].tobytes())
        if anahtar not in en_iyi:
            en_iyi[anahtar] = x
    # olayın piyasadaki en iyi doğrudan fiyatı
    dogrudan = {}
    for s_ in satirlar:
        if s_.sonuc.get("maske") is not None and s_.oran > 1.0001:
            k_ = (s_.sonuc["uzay"], s_.sonuc["maske"].tobytes())
            if k_ not in dogrudan or s_.oran > dogrudan[k_].oran:
                dogrudan[k_] = s_
    par = []
    for k_, x in en_iyi.items():
        d = dogrudan.get(k_, x["A"])
        x["A"] = d
        x["kazanc"] = x["o_sent"] / d.oran - 1
        par.append(x)
    sonuc["parcalama"] = sorted(par, key=lambda x: -x["kazanc"])
    sonuc["bolunu"].sort(key=lambda x: x["toplam"])
    # ilişki: anlamlı olasılıklı olaylar, olay başına en büyük sapma
    il, gor = [], set()
    for x in sorted(sonuc["iliski"], key=lambda x: -abs(x["sapma"])):
        if x["A"].p_model < 0.05:
            continue
        k_ = (x["A"].pazar, x["A"].ad)
        if k_ in gor:
            continue
        gor.add(k_)
        il.append(x)
    sonuc["iliski"] = il
    return sonuc


# ---------------------------------------------------------------- oyuncu ve istatistik baremleri: mantık kuralları
def oyuncu_mantik(oyuncu_pz):
    """Oyuncu pazarlarında alt küme kuralları: hat-trick ⊂ 2+ ⊂ gol atar ⊂ gol veya asist; ilk golü ⊂ gol atar;
    iki yarıda gol ⊂ 2+; gol ve asist ⊂ gol atar, ⊂ asist; A ⊂ 'A veya B'. Ayrıca 'A veya B' ≤ A + B."""
    import re
    import unicodedata

    def k(ad):
        if "," in ad:  # "Soyad, Ad" -> "Ad Soyad"
            soy, ad_ = [x.strip() for x in ad.split(",", 1)]
            ad = f"{ad_} {soy}"
        a = ad.replace("ı", "i").replace("İ", "I").replace("-", " ")
        a = unicodedata.normalize("NFKD", a)
        return "".join(c for c in a if not unicodedata.combining(c)).lower().strip()

    tur_ad = {12: "Gol atar", 3: "İlk golü atar", 942: "2+ gol", 789: "Hat-trick", 788: "İki yarıda gol",
              859: "Gol veya asist", 798: "Gol ve asist", 797: "Asist", 7972: "2+ asist", 889: "Gol çifte şans"}
    fiyat = {}
    cifte = []
    for pz in oyuncu_pz:
        for o in pz["oranlar"]:
            ad = (o["ad"] or "").strip()
            if o["oran"] <= 1.0001 or not ad or ad == "-":
                continue
            mb = re.search(r"\s+(\d+)\+$", ad)
            st = pz["st"]
            if mb:
                ad = ad[:mb.start()]
                if int(mb.group(1)) == 2 and st == 797:
                    st = 7972
                elif int(mb.group(1)) != 1:
                    continue
            if pz["st"] == 889:
                p = [x.strip() for x in ad.split(" veya ")]
                if len(p) == 2:
                    cifte.append((p, o["oran"]))
                continue
            fiyat[(st, k(ad))] = (o["oran"], ad)
    kurallar = [(789, 942), (942, 12), (12, 859), (3, 12), (788, 942), (798, 12), (798, 797), (797, 859),
                (7972, 797)]
    bulgular, sayac = [], 0
    oyuncular = {p for (_, p) in fiyat}
    for p in oyuncular:
        for dar, genis in kurallar:
            if (dar, p) in fiyat and (genis, p) in fiyat:
                sayac += 1
                od, ad = fiyat[(dar, p)]
                og, _ = fiyat[(genis, p)]
                if od <= og:
                    bulgular.append(f"HATA · {ad}: '{tur_ad[dar]}' {od:.2f} ≤ '{tur_ad[genis]}' {og:.2f} "
                                    f"(dar olay daha yüksek oran vermeli)")
    for (a, b), oab in cifte:
        fa, fb = fiyat.get((12, k(a))), fiyat.get((12, k(b)))
        for f in (fa, fb):
            if f:
                sayac += 1
                if oab >= f[0]:
                    bulgular.append(f"HATA · '{a} veya {b}' {oab:.2f} ≥ tek başına '{f[1]}' {f[0]:.2f}")
        if fa and fb:
            sayac += 1
            o_sent = 1 / (1 / fa[0] + 1 / fb[0])
            if o_sent > oab:
                bulgular.append(f"İPUCU · '{a} veya {b}' {oab:.2f}: ikisini ayrı ayrı bölerek oynamak en az "
                                f"{o_sent:.2f} veriyor (ikisi de atarsa daha fazla)")
    return sayac, bulgular


def barem_mantik(ladder_pz):
    """İstatistik baremleri: aynı konuda N+ ⊃ (N+2)+ ; takım N+ ⊂ Toplam N+."""
    import re
    sayac, bulgular = 0, []
    for pz in ladder_pz:
        kayit = defaultdict(list)
        for o in pz["oranlar"]:
            m = re.match(r"(.+?)\s+(\d+)\+$", (o["ad"] or "").strip())
            if m and o["oran"] > 1.0001:
                kayit[m.group(1)].append((int(m.group(2)), o["oran"]))
        for konu, xs in kayit.items():
            xs.sort()
            for (n1, o1), (n2, o2) in zip(xs, xs[1:]):
                sayac += 1
                if o2 <= o1:
                    bulgular.append(f"HATA · {pz['ad']}: {konu} {n2}+ ({o2:.2f}) ≤ {konu} {n1}+ ({o1:.2f})")
        top = dict(kayit.get("Toplam", []))
        for konu, xs in kayit.items():
            if konu == "Toplam":
                continue
            for n_, o_ in xs:
                for nt, ot in top.items():
                    if nt <= n_:
                        sayac += 1
                        if ot >= o_:
                            bulgular.append(f"HATA · {pz['ad']}: Toplam {nt}+ ({ot:.2f}) ≥ {konu} {n_}+ ({o_:.2f})")
    return sayac, bulgular
