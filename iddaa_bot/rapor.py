"""Analiz sonucunu Türkçe Markdown rapora çevirir."""
import numpy as np

from .model import GOL, KORNER, KART


def _y(p):
    return "-" if p is None else f"%{100 * p:.1f}"


def _o(x):
    return "-" if x is None else f"{x:.2f}"


def _secenek_bul(satirlar, st, ad_bas):
    for s in satirlar:
        if s.st == st and s.ad == ad_bas:
            return s
    return None


def _bes_tahmin(a, w):
    """MS, İY/MS, Alt/Üst, KG, Skor: en olası seçenek + en iyi fiyatlı yol."""
    m, ctx = a["mac"], a["ctx"]
    pg = ctx.get("pg")
    if pg is None:
        return
    tm, en_iyi = a["tipik_marj"], a.get("en_iyi", {})
    S = [s for s in a["satirlar"] if s.p_model is not None and s.oran and s.oran > 1.0001]

    def bul(st, ad, sov=None):
        for s in S:
            if s.st == st and s.ad == ad and (sov is None or abs((s.sov or 0) - sov) < 1e-6):
                return s
        return None

    def satir(s, p=None):
        p = s.p_model if p is None else p
        t = f"**{s.ad} @{s.oran:.2f}** (%{100 * p:.0f}, adil oran {1 / max(p, 1e-9):.2f})"
        b = en_iyi.get(id(s))
        if b and b[0] > s.oran * 1.005:
            t += f" · aynı olayın en iyi fiyatı: **{b[0]:.2f}** ({b[1]})"
        return t

    def goreli(s):
        return s.oran * s.p_model * tm - 1

    H, A, T = GOL.H, GOL.A, GOL.T
    w("## ⭐ Beş tahmin")
    # 1) Maç sonucu
    ms = [x for x in (bul(1, "1"), bul(1, "0"), bul(1, "2")) if x]
    if ms:
        en = max(ms, key=lambda s: s.p_model)
        t = "**Maç Sonucu:** " + satir(en) + " — " + " · ".join(f"{s.ad} %{100 * s.p_model:.0f}" for s in ms)
        ikinci = "0" if en.ad != "0" else (sorted(ms, key=lambda s: -s.p_model)[1].ad if len(ms) > 1 else "")
        cs = [s for s in S if s.st == 92 and set(s.ad.split("-")) == {en.ad, ikinci}]
        if cs:
            g = max(cs, key=lambda s: s.p_model)
            t += f"; daha güvenli: Çifte Şans {satir(g)}"
        w("- " + t)
    # 2) İY/MS
    iyms = [s for s in S if s.st == 90]
    if iyms:
        iyms.sort(key=lambda s: -s.p_model)
        t = "**İY/MS:** " + satir(iyms[0]) + " — sonra " + ", ".join(
            f"{s.ad} %{100 * s.p_model:.0f} @{s.oran:.2f}" for s in iyms[1:3])
        iy = [s for s in S if s.st == 88]
        if iy:
            t += "; yalnız ilk yarı: " + satir(max(iy, key=lambda s: s.p_model))
        w("- " + t)
    # 3) Alt/Üst
    au = [s for s in (bul(101, "2.5 Üst", 2.5), bul(101, "2.5 Alt", 2.5)) if s]
    if au:
        en = max(au, key=lambda s: s.p_model)
        t = "**Alt/Üst:** " + satir(en)
        deg = [s for s in S if s.st == 101 and s.p_model >= 0.5 and s.oran >= 1.25]
        if deg:
            d = max(deg, key=goreli)
            if d is not en:
                t += f"; fiyatı en iyi barem: {satir(d)} (göreli {100 * goreli(d):+.1f}%)"
        w("- " + t)
    # 4) KG
    kg = [s for s in (bul(89, "KG Var"), bul(89, "KG Yok")) if s]
    if kg:
        en = max(kg, key=lambda s: s.p_model)
        w("- **KG:** " + satir(en))
    # 5) Skor
    pv = {}
    for h in range(7):
        for d in range(7):
            pv[(h, d)] = float(pg[(H == h) & (A == d)].sum())
    sirali = sorted(pv, key=lambda k: -pv[k])
    p_ms = {"1": float(pg[H > A].sum()), "0": float(pg[H == A].sum()), "2": float(pg[H < A].sum())}
    ms_sec = max(p_ms, key=p_ms.get)
    ust = float(pg[T > 2.5].sum()) >= 0.5
    kgv = float(pg[(H > 0) & (A > 0)].sum()) >= 0.5

    def uygun(k, au_k=True, kg_k=True):
        h, d = k
        r = "1" if h > d else ("0" if h == d else "2")
        return r == ms_sec and (not au_k or (h + d > 2.5) == ust) and (not kg_k or (h > 0 and d > 0) == kgv)

    def skor_metni(k):
        s = bul(86, f"{k[0]}:{k[1]}")
        o = f" @{s.oran:.2f}" if s else ""
        b = en_iyi.get(id(s)) if s else None
        if b and s and b[0] > s.oran * 1.005:
            o += f" (en iyi fiyat **{b[0]:.2f}**: {b[1]})"
        return f"{k[0]}-{k[1]} %{100 * pv[k]:.1f}{o}"

    tutarli, aciklama = sirali[0], "en olası skor"
    for au_k, kg_k, ac in ((True, True, "MS, Alt/Üst ve KG tahminleriyle uyumlu en olası skor"),
                           (True, False, "MS ve Alt/Üst ile uyumlu en olası skor; üçü birlikte mümkün değil"),
                           (False, True, "MS ve KG ile uyumlu en olası skor; üçü birlikte mümkün değil"),
                           (False, False, "MS ile uyumlu en olası skor")):
        k = next((k for k in sirali if uygun(k, au_k, kg_k)), None)
        if k:
            tutarli, aciklama = k, ac
            break
    w(f"- **Skor:** **{tutarli[0]}-{tutarli[1]}** ({aciklama}) — en olasılar: "
      + " · ".join(skor_metni(k) for k in sirali[:4]))
    w("")


def _isaret(x):
    if not x or x.get("uyum") is None:
        return ""
    return "✓" if x["uyum"] else "⚠ çelişki"


def _gecmis_kontrol(a, w):
    """Beş tahminin geçmişte benzer oranlı maçlardaki karşılığı (özet bölümü)."""
    from .ozet import ozet_verisi
    try:
        o = ozet_verisi(a)
    except Exception:  # noqa: BLE001
        return
    a["_ozet"] = o
    g = o.get("gecmis")
    if not g:
        return
    par = []
    if o.get("ms"):
        x = o["ms"]["secim"]
        par.append(f"MS {x['ad']} geçmişte %{100 * x['p_gecmis']:.0f} {_isaret(x)}")
    if o.get("au"):
        x = o["au"]["secim"]
        par.append(f"{x['ad']} %{100 * x['p_gecmis']:.0f} {_isaret(x)}")
    if o.get("kg"):
        x = o["kg"]["secim"]
        par.append(f"{x['ad']} %{100 * x['p_gecmis']:.0f} {_isaret(x)}")
    if o.get("skor"):
        par.append("en sık skorlar " + ", ".join(f"{x['skor']} %{100 * x['p']:.0f}" for x in g["skor"][:3]))
    toplam = f"{g['toplam']:,}".replace(",", ".")
    w(f"**Geçmiş kontrolü** ({g['n']} benzer oranlı maç, toplam {toplam} maçlık veritabanı): " + " · ".join(par))
    fo = (o.get("takim") or {}).get("form_olasilik")
    if fo:
        par = []
        for k in ("ms", "au", "kg"):
            x = (o.get(k) or {}).get("secim")
            if x and x.get("p_form") is not None:
                par.append(f"{('MS ' if k == 'ms' else '') + x['ad']} formda %{100 * x['p_form']:.0f} "
                           + ("✓" if x.get("uyum_form") else "⚠ çelişki"))
        if par:
            w("**Form kontrolü** (son 6 maç + puan durumu): " + " · ".join(par))
    b = o.get("banko")
    if b:
        w(f"- **En sağlam seçim:** {b['tur']} **{b['ad']} @{b['oran']:.2f}** (model %{100 * b['p_ortak']:.0f}, "
          f"geçmiş %{100 * b['p_gecmis']:.0f}" + (f", form %{100 * b['p_form']:.0f}" if b.get("p_form") is not None else "")
          + (" · üç kaynak aynı yönde" if b.get("uyum_form") else "") + ")")
    elif o.get("banko_dusen"):
        b = o["banko_dusen"]
        w(f"- **En sağlam seçim yok:** {b['ad']} @{b['oran']:.2f} aday olacaktı (model ve geçmiş aynı yönde) ama "
          f"takım formu çelişiyor (form %{100 * (b['p_form'] or 0):.0f}). Bu maçı kupona koymamak daha doğru.")
    else:
        w("- **En sağlam seçim:** bu maçta model ve geçmişin birlikte %60'ın üstünde verdiği 1.20+ oranlı seçim yok "
          "(sıkı maç).")
    celiski = [x["ad"] for x in (o.get("ms", {}).get("secim"), o.get("au", {}).get("secim"), o.get("kg", {}).get("secim"))
               if x and x.get("uyum") is False]
    if celiski:
        w(f"- ⚠ Model ile geçmişin çeliştiği tahmin(ler): {', '.join(celiski)}. Geri testte çelişkili tahminler "
          "yazı-tura seviyesinde tuttu; bunları kupona koyma.")
    w("")


def _form_harf(f):
    return " ".join({"G": "🟩", "B": "🟨", "M": "🟥"}.get(c, c) for c in f)


def _takim_bolumu(a, w):
    o = a.get("_ozet")
    t = o and o.get("takim")
    if not t:
        return
    w("## 9. Takım analizi (form, puan durumu, rekabet geçmişi)")
    w("Kaynak: Nesine istatistik. Son 6 maç; `lig` = yalnız bu ligdeki maçlar.")
    w("")
    w("| | " + t["ev"]["ad"] + " | " + t["dep"]["ad"] + " |")
    w("|---|---|---|")

    def satir(ad, f):
        w(f"| {ad} | {f(t['ev'])} | {f(t['dep'])} |")

    def g(x, k, fmt="{:.2f}"):
        v = x.get(k) if x else None
        return "-" if v is None else fmt.format(v)
    tb = lambda x: (f"{x['tablo']['sira']}./{x['tablo']['takim_sayisi']} · {x['tablo']['puan']} puan "
                    f"({x['tablo']['g']}G {x['tablo']['b']}B {x['tablo']['m']}M, {x['tablo']['ag']}:{x['tablo']['yg']})") if x.get("tablo") else "-"
    satir("Puan durumu", tb)
    satir("Son 6 (tümü)", lambda x: _form_harf(x["genel"]["form"]) if x.get("genel") else "-")
    satir("Son 6 (lig)", lambda x: _form_harf(x["lig"]["form"]) if x.get("lig") else "-")
    satir("İç saha / deplasman son 6", lambda x: _form_harf(x["yer"]["form"]) if x.get("yer") else "-")
    k = lambda x: x.get("lig") or x.get("genel")
    satir("Attığı / yediği (maç başı)", lambda x: f"{g(k(x), 'atilan')} / {g(k(x), 'yenen')}")
    satir("2.5 Üst / KG Var oranı", lambda x: f"%{100 * k(x)['ust25']:.0f} / %{100 * k(x)['kg']:.0f}" if k(x) else "-")
    satir("İlk yarı gol (maç başı)", lambda x: g(k(x), "iy_gol"))
    satir("Korner lehine / aleyhine", lambda x: f"{g(k(x), 'korner_lehine', '{:.1f}')} / {g(k(x), 'korner_aleyhine', '{:.1f}')}")
    satir("İlk yarı toplam korner", lambda x: g(k(x), "iy_korner", "{:.1f}"))
    satir("Sarı kart (maç başı)", lambda x: g(k(x), "sari_kart", "{:.1f}"))
    w("")
    if t.get("h2h"):
        h = t.get("h2h_ozet") or {}
        w(f"**Aralarındaki son {len(t['h2h'])} maç:** " + " · ".join(f"{x['ev']} {x['skor']} {x['dep']} ({x['tarih']})" for x in t["h2h"])
          + (f" — 2.5 Üst %{100 * h['ust25']:.0f}, KG %{100 * h['kg']:.0f}" if h else ""))
        w("")
    fo = t.get("form_olasilik")
    if fo:
        w(f"**Yalnız forma göre:** MS 1 %{100 * fo['1']:.0f} · X %{100 * fo['0']:.0f} · 2 %{100 * fo['2']:.0f} · "
          f"2.5 Üst %{100 * fo['ust25']:.0f} · KG Var %{100 * fo['kg']:.0f}")
        w("")
    w("> Geri test (~98 bin maç, 2023 sonrası 23 bin maçta test): form ve puan durumu oranların üstüne olasılık "
      "olarak neredeyse bilgi eklemiyor (oranlar bunu zaten içeriyor). Ama oranlar ile form aynı yönü gösterdiğinde "
      "isabet daha yüksek: 2.5 Alt/Üst %58.4'e karşı çelişkide %56.2, KG %56.9'a karşı %53.3. Bu yüzden form "
      "olasılığı değiştirmez, onay/uyarı olarak kullanılır.")
    w("")


def _gecmis_bolumu(a, w):
    o = a.get("_ozet")
    g = o and o.get("gecmis")
    if not g:
        return
    w("## 8. Geçmişte bu oranlarla oynanan maçlar")
    toplam = f"{g['toplam']:,}".replace(",", ".")
    w(f"Kâr payı ayıklanmış 1-X-2 ve 2.5 Üst olasılıkları bu maça en yakın **{g['n']}** maç "
      f"(22 Avrupa ligi 2000'den, 16 ek lig 2012'den, toplam {toplam} maç; kaynak football-data.co.uk, kapanış oranları). "
      + "`Oranların öngördüğü` = o maçların kendi oranlarının ortalama olasılığı; `Gerçekleşen` = sahada olan.")
    w("")
    w("| Olay | Bu maç (model) | Benzer maçlarda gerçekleşen | Oranların öngördüğü |")
    w("|---|---|---|---|")
    ms = o.get("ms")
    if ms:
        for k, ad in (("1", "MS 1"), ("0", "MS X"), ("2", "MS 2")):
            w(f"| {ad} | {_y(ms['olasilik'][k])} | {_y(g['ms'][k])} | {_y(g['ms_beklenen'][k])} |")
    au = o.get("au")
    if au:
        for c in au["cizgiler"]:
            if c["cizgi"] >= 1.5:
                w(f"| {c['cizgi']} Üst | {_y(c['ust'])} | {_y(g['au'][str(c['cizgi'])])} | - |")
    if o.get("kg"):
        w(f"| KG Var | {_y(o['kg']['p_var'])} | {_y(g['kg'])} | - |")
    w(f"| İY 0.5 Üst | - | {_y(g['iy_au']['0.5'])} | - |")
    if g.get("korner"):
        w(f"| Korner 9.5 Üst | - | {_y(g['korner']['9.5'])} (ort. {g['korner']['ort']:.1f}) | - |")
    if g.get("kart"):
        w(f"| Kart 4.5 Üst (sarı) | - | {_y(g['kart']['4.5'])} (ort. {g['kart']['ort']:.1f}) | - |")
    w("")
    w("En sık skorlar: " + " · ".join(f"{x['skor']} {_y(x['p'])}" for x in g["skor"][:6]))
    w("")
    w("**Oranları bu maça en çok benzeyen maçlar**")
    w("| Tarih | Lig | Maç | 1-X-2 (adil) | İY | MS |")
    w("|---|---|---|---|---|---|")
    for x in g["ornek"]:
        w(f"| {x['tarih']} | {x['lig']} | {x['ev']} - {x['dep']} | {' / '.join(f'{v:.2f}' for v in x['oran'])} | "
          f"{x['iy']} | **{x['skor']}** |")
    w("")
    w("> Geri test (2023 sonrası 4000 maç, benzerler yalnız daha eski sezonlardan): model ile geçmişin aynı tarafı "
      "gösterdiği tahminler MS favoride %52.6, 2.5 Alt/Üst'te %58.5, KG'de %57.0 tuttu; çeliştiği tahminler "
      "%40.8 / %49.5 / %52.1. Kapanış oranları verimlidir: geçmiş, MS olasılığını iyileştirmez, yalnız onay verir.")
    w("")


def rapor(a, en_cok=15):
    m = a["mac"]
    gp, kp, ctx = a["gp"], a["kp"], a["ctx"]
    S = [s for s in a["satirlar"] if s.p_model is not None]
    out = []
    w = out.append
    w(f"# {m['ev']} - {m['dep']}  ({m['tarih']})")
    w(f"Maç no: {m['no']} · Kaynak: {m['kaynak']} · {len(m['pazarlar'])} pazar, "
      f"{sum(len(p['oranlar']) for p in m['pazarlar'])} oran · Tipik kâr payı: %{100 * (a['tipik_marj'] - 1):.1f}")
    w("")

    # ------------------------------------------------ kısa özet
    if gp:
        pg = ctx["pg"]
        H, A, T = GOL.H, GOL.A, GOL.T
        ms = max([(float(pg[H > A].sum()), "1"), (float(pg[H == A].sum()), "0"), (float(pg[H < A].sum()), "2")])
        au = float(pg[T > 2.5].sum())
        kg = float(pg[(H > 0) & (A > 0)].sum())
        w("**Özet tahmin:** MS **" + ms[1] + f"** (%{100 * ms[0]:.0f}) · " +
          (f"**2.5 Üst** (%{100 * au:.0f})" if au >= 0.5 else f"**2.5 Alt** (%{100 * (1 - au):.0f})") + " · " +
          (f"**KG Var** (%{100 * kg:.0f})" if kg >= 0.5 else f"**KG Yok** (%{100 * (1 - kg):.0f})") +
          (f" · Korner **9.5 {'Üst' if ctx['pk'][KORNER.T > 9.5].sum() >= 0.5 else 'Alt'}** "
           f"(%{100 * max(float(ctx['pk'][KORNER.T > 9.5].sum()), 1 - float(ctx['pk'][KORNER.T > 9.5].sum())):.0f})" if kp else ""))
        w("")
        _bes_tahmin(a, w)
        _gecmis_kontrol(a, w)

    # ------------------------------------------------ modelin okuduğu maç
    w("## 1. Oranların birlikte anlattığı maç")
    if gp:
        le, ld, f, rho = gp
        pg = ctx["pg"]
        w(f"- Beklenen gol: **{m['ev']} {le:.2f}**, **{m['dep']} {ld:.2f}** (toplam {le + ld:.2f}); "
          f"gollerin %{100 * f:.0f}'i ilk yarıda; düşük skor düzeltmesi ρ={rho:+.2f}")
        H, A = GOL.H, GOL.A
        skorlar = []
        for h in range(7):
            for d in range(7):
                skorlar.append((float(pg[(H == h) & (A == d)].sum()), f"{h}-{d}"))
        skorlar.sort(reverse=True)
        w("- En olası skorlar: " + ", ".join(f"{sk} ({_y(p)})" for p, sk in skorlar[:6]))
        p1, p0, p2 = (float(pg[H > A].sum()), float(pg[H == A].sum()), float(pg[H < A].sum()))
        w(f"- Maç sonucu olasılığı: 1 {_y(p1)} · 0 {_y(p0)} · 2 {_y(p2)}")
        T = GOL.T
        w(f"- 2.5 Üst {_y(float(pg[T > 2.5].sum()))} · KG Var {_y(float(pg[(H > 0) & (A > 0)].sum()))} · "
          f"Tek {_y(float(pg[T % 2 == 1].sum()))}")
    if kp:
        me, md, f, k = kp
        pk = ctx["pk"]
        w(f"- Beklenen korner: **{m['ev']} {me:.1f}**, **{m['dep']} {md:.1f}** (toplam {me + md:.1f}); "
          f"ilk yarı payı %{100 * f:.0f}; 9.5 Üst {_y(float(pk[KORNER.T > 9.5].sum()))}")
    cp = a.get("cp")
    if cp:
        pc = ctx["pc"]
        w(f"- Beklenen kart: **{m['ev']} {cp[0]:.1f}**, **{m['dep']} {cp[1]:.1f}** (toplam {cp[0] + cp[1]:.1f}); "
          f"4.5 Üst {_y(float(pc[KART.T > 4.5].sum()))} (takımların kartları bağımsız varsayılır; hakem etkisi "
          f"'iki takım da kart görür' türü seçeneklerde sitenin daha yüksek olasılık vermesine yol açar)")
    w("")

    # ------------------------------------------------ anomaliler
    w("## 2. Anomaliler: oranı diğer bütün oranlarla çelişen seçenekler")
    w("`Model` = diğer bütün pazarların birlikte verdiği olasılık. `Site` = seçeneğin kendi pazarından kâr payı "
      "ayıklanmış olasılık. `Getiri` = oran × model olasılığı − 1 (uzun vadede 1 birimden beklenen kazanç). "
      f"`Göreli` = getirinin bu sitedeki tipik seçeneğe göre farkı (tipik getiri %{100 * (1 / a['tipik_marj'] - 1):.0f}). "
      "Göreli değeri yüksek olan seçenekler sitenin kendi oranlarına göre cömert fiyatladığı yerlerdir.")
    w("")
    aday = [s for s in S if s.p_adil and s.p_model and s.p_model >= 0.03 and s.oran > 1.0001]
    for s in aday:
        s.grup = s.oran * s.p_model * a["tipik_marj"] - 1  # göreli değer
    isaret = lambda s: " ≈" if s.sonuc.get("yaklasik") else ""
    w("### 2a. Cömert fiyatlanmış seçenekler (değer tarafı)")
    w("| Pazar | Seçenek | Oran | Site | Model | Adil oran | Getiri | Göreli |")
    w("|---|---|---|---|---|---|---|---|")
    for s in sorted([s for s in aday if not s.sonuc.get("yaklasik")], key=lambda s: -s.grup)[:en_cok]:
        w(f"| {s.pazar} | {s.ad} | {_o(s.oran)} | {_y(s.p_adil)} | {_y(s.p_model)} | {_o(1 / s.p_model)} | "
          f"{100 * (s.oran * s.p_model - 1):+.1f}% | {100 * s.grup:+.1f}% |")
    w("")
    yak = sorted([s for s in aday if s.sonuc.get("yaklasik")], key=lambda s: -s.grup)[:6]
    if yak:
        w("**Yaklaşık hesaplananlar** (dakika aralığı ve gol+korner kombo bahisleri: gollerin/kornerlerin dakikalara "
          "eşit dağıldığı ve gol-korner bağımsızlığı varsayılır; gerçekte ilk dakikalarda gol daha az olur, ihtiyatlı okuyun)")
        w("| Seçenek | Oran | Model | Adil oran | Göreli |")
        w("|---|---|---|---|---|")
        for s in yak:
            w(f"| {s.ad} | {_o(s.oran)} | {_y(s.p_model)} | {_o(1 / s.p_model)} | {100 * s.grup:+.1f}% |")
        w("")
    w("### 2b. Cimri fiyatlanmış seçenekler (uzak durulacak)")
    w("| Pazar | Seçenek | Oran | Site | Model | Adil oran | Getiri | Göreli |")
    w("|---|---|---|---|---|---|---|---|")
    for s in sorted(aday, key=lambda s: s.grup)[:10]:
        w(f"| {s.pazar} | {s.ad}{isaret(s)} | {_o(s.oran)} | {_y(s.p_adil)} | {_y(s.p_model)} | {_o(1 / s.p_model)} | "
          f"{100 * (s.oran * s.p_model - 1):+.1f}% | {100 * s.grup:+.1f}% |")
    w("")

    w("### 2c. Pazar bazında uyumsuzluk (en çok çelişenden aza)")
    w("| Pazar | Uyumsuzluk (KL×1000) | Kâr payı |")
    w("|---|---|---|")
    for ad, kl, mj in a["pazar_uyum"][:12]:
        w(f"| {ad} | {1000 * kl:.1f} | %{100 * (mj - 1):.1f} |")
    w("")

    # ------------------------------------------------ çapraz eşleşmeler
    w("## 3. Pazarlar arası çapraz kontroller")
    w("### 3a. Aynı olay, farklı pazarda farklı fiyat")
    if a["ayni"]:
        w("| Olay | Fiyatlar | Fark |")
        w("|---|---|---|")
        for fark, ss in a["ayni"][:en_cok]:
            if fark < 0.005:
                continue
            fiyat = "; ".join(f"{s.pazar} → {s.ad} **{s.oran:.2f}**" for s in sorted(ss, key=lambda s: -s.oran))
            w(f"| {ss[0].ad} | {fiyat} | %{100 * fark:.1f} |")
    else:
        w("Yok.")
    w("")
    w("### 3b. Ters olaylar (iki farklı pazardan birbirini tamamlayan seçenekler)")
    w("Toplam (1/oran) < 1 olursa ikisini birden oynamak her sonuçta kazandırır (**arbitraj**).")
    w("| Seçenek A | Seçenek B | Σ 1/oran | Durum |")
    w("|---|---|---|---|")
    for top, x, y in a["ters"][:10]:
        durum = "**ARBİTRAJ**" if top < 1 else ("çok yakın" if top < 1.03 else "kâr payı var")
        w(f"| {x.pazar}: {x.ad} @{x.oran:.2f} | {y.pazar}: {y.ad} @{y.oran:.2f} | {top:.3f} | {durum} |")
    w("")
    w("### 3c. Pazarlar, diğer pazarlardaki en iyi eşdeğer fiyatlarla kurulursa")
    w("| Pazar | Σ 1/oran (en iyi fiyatlarla) | Durum |")
    w("|---|---|---|")
    for ad, top, _ in a["dutch"][:8]:
        w(f"| {ad} | {top:.3f} | {'**ARBİTRAJ**' if top < 1 else '-'} |")
    w("")

    # ------------------------------------------------ iddaa vs nesine
    fark = [(s.oran / s.iddaa_oran - 1, s) for s in a["satirlar"] if s.iddaa_oran and s.iddaa_oran > 1.0001 and s.oran > 1.0001]
    fark = [x for x in fark if abs(x[0]) >= 0.02]
    if fark:
        w("### 3d. iddaa.com ile Nesine arasındaki fiyat farkları (≥%2)")
        w("Fark genelde güncelleme zamanından kaynaklanır; hızlı oynayan oran piyasanın yönünü gösterir.")
        w("| Pazar | Seçenek | Nesine | iddaa.com | Fark |")
        w("|---|---|---|---|---|")
        for d, s in sorted(fark, key=lambda x: -abs(x[0]))[:12]:
            w(f"| {s.pazar} | {s.ad} | {s.oran:.2f} | {s.iddaa_oran:.2f} | %{100 * d:+.1f} |")
        w("")

    # ------------------------------------------------ oyuncu / istatistik
    oy = a["oyuncu"]
    if oy:
        w("## 4. Oyuncu pazarları (gol atar / ilk golü / 2+ / hat-trick / asist çapraz)")
        w("Her oyuncunun gol beklentisi bütün oyuncu pazarlarından birlikte çıkarıldı; `Tutarlı oran` = o oyuncunun "
          "diğer pazarlardaki fiyatıyla uyumlu oran.")
        w("- Gol beklentisi: " + ", ".join(f"{p} {mu:.2f}" for p, mu in oy["gol_beklentisi"][:8]))
        w("")
        w("| Pazar | Oyuncu | Oran | Tutarlı oran | Sapma |")
        w("|---|---|---|---|---|")
        tr = {"gol": "Gol atar", "ilk": "İlk golü atar", "2+": "2+ gol", "hat": "Hat-trick", "iki_yari": "İki yarıda gol",
              "cifte": "Gol çifte şans", "asist": "Asist", "asist2": "2+ asist", "gol_veya_asist": "Gol veya asist", "gol_ve_asist": "Gol ve asist"}
        for x in oy["sapmalar"][:en_cok]:
            w(f"| {tr.get(x['tur'], x['tur'])} | {x['oyuncu']} | {x['oran']:.2f} | {x['tutarli_oran']:.2f} | %{100 * x['sapma']:+.1f} |")
        w("")
    if a["ladder"]:
        w("## 5. Takım istatistik baremleri (takım baremleri ↔ toplam baremi çapraz)")
        for L in a["ladder"]:
            bek = ", ".join(f"{k} {v:.1f}" for k, v in L["beklenen"].items())
            enb = max(L["satirlar"], key=lambda x: abs(x["sapma"]))
            if abs(enb["sapma"]) >= 0.25:
                w(f"  - ⚠️ **BÜYÜK SAPMA**: {enb['secenek']} @{enb['oran']:.2f}, diğer baremlerle tutarlı oran "
                  f"{enb['tutarli_oran']:.2f} (model olasılığı %{100 * enb['p_model']:.0f}). Bültende fiyat hatası olabilir.")
            w(f"- **{L['pazar']}** (beklenen: {bek}) · en büyük sapma: {enb['secenek']} @{enb['oran']:.2f} "
              f"(tutarlı oran {enb['tutarli_oran']:.2f}, %{100 * enb['sapma']:+.1f})")
        w("")

    # ------------------------------------------------ kombinasyon taraması
    k = a.get("kombinasyon")
    if k:
        w("## 6. Kombinasyon taraması (ikili · üçlü · dörtlü)")
        t = lambda x: f"{x:,}".replace(",", ".")
        w(f"{t(k['ikili'])} ikili, {t(k['uclu'])} üçlü ve {t(k['dortlu'])} dörtlü kombinasyon tarandı "
          f"(kesin budamayla bulunan: {t(k['alt_kume_sayisi'])} alt küme ilişkisi, "
          f"{t(k['parcalama_sayisi'] + k['parcalama3_sayisi'])} parçalama, {t(k['bolunu_sayisi'])} üçlü bölüntü, "
          f"{t(k['kesisim_sayisi'])} kesişim). Oyuncu kuralları: {k['oyuncu'][0]} kontrol; istatistik baremleri: "
          f"{k['barem'][0]} kontrol.")
        w("")
        w("### 6a. Mantık hataları (dar olay, kendisini kapsayan olaydan yüksek oran vermiyor)")
        hatalar = [m["aciklama"] for m in k["mantik"]] + k["oyuncu"][1] + k["barem"][1]
        if hatalar:
            for h in hatalar[:20]:
                w(f"- {h}")
        else:
            w("- Bulunamadı.")
        w("")
        w("### 6b. Parçalama: aynı olayı parçalarına bölüp oynamak daha yüksek oran veriyor mu?")
        w("Olay A, birbirini dışlayan B, C (ve D) seçeneklerinin toplamına eşit. Parçaları, olasılıklarıyla orantılı "
          "paylarla oynarsan hangi parça gelirse gelsin aynı parayı alırsın: buna **sentetik oran** denir.")
        w("| Olay (en iyi doğrudan fiyat) | Doğrudan | Parçalar | Sentetik oran | Fark |")
        w("|---|---|---|---|---|")
        for x in [x for x in k["parcalama"] if x["kazanc"] > 0][:15]:
            parca = " + ".join(f"{p.ad} @{p.oran:.2f}" for p in x["parcalar"])
            w(f"| {x['A'].ad} ({x['A'].pazar}) | {x['A'].oran:.2f} | {parca} | **{x['o_sent']:.2f}** | %{100 * x['kazanc']:+.1f} |")
        w("")
        w("### 6c. Üç farklı seçenekle bütün sonuçları kapsama (üçlü arbitraj kontrolü)")
        w("| Seçenekler | Σ 1/oran | Durum |")
        w("|---|---|---|")
        for x in k["bolunu"][:6]:
            sec = " · ".join(f"{s.pazar}: {s.ad} @{s.oran:.2f}" for s in x["secenekler"])
            w(f"| {sec} | {x['toplam']:.3f} | {'**ARBİTRAJ**' if x['toplam'] < 1 else 'kâr payı var'} |")
        w("")
        w("### 6d. Gizli ilişki ipuçları (A = B ∩ C)")
        w("Site, A'yı fiyatlarken B ile C arasındaki bağı nasıl görüyor? `Site bağı` = P(A)/(P(B)·P(C)) sitenin "
          "oranlarından, `Model bağı` diğer bütün pazarlardan. Site bağı yüksekse A, B ve C'ye göre ucuz (düşük oran); "
          "düşükse A pahalı tarafta değil, cömert.")
        w("| A | B | C | Site bağı | Model bağı | Sapma |")
        w("|---|---|---|---|---|---|")
        for x in k["iliski"][:12]:
            w(f"| {x['A'].ad} @{x['A'].oran:.2f} | {x['B'].ad} @{x['B'].oran:.2f} | {x['C'].ad} @{x['C'].oran:.2f} | "
              f"{x['lift_site']:.2f} | {x['lift_model']:.2f} | %{100 * x['sapma']:+.0f} |")
        w("")

    # ------------------------------------------------ tahminler
    w("## 7. Tahminler")
    kesin = [s for s in S if not s.sonuc.get("yaklasik")]
    guvenli = sorted([s for s in kesin if s.p_model >= 0.70 and s.oran >= 1.15],
                     key=lambda s: -(s.oran * s.p_model))[:5]
    deger = sorted([s for s in aday if not s.sonuc.get("yaklasik") and s.p_model >= 0.30 and s.grup > 0],
                   key=lambda s: -s.grup)[:6]
    surpriz = sorted([s for s in aday if not s.sonuc.get("yaklasik") and 0.06 <= s.p_model < 0.30
                      and s.oran >= 3.5 and s.grup > 0.03], key=lambda s: -s.grup)[:4]

    def lst(baslik, xs):
        w(f"**{baslik}**")
        if not xs:
            w("- (uygun seçenek yok)")
        for s in xs:
            w(f"- {s.pazar}: **{s.ad}** @ {s.oran:.2f} · model %{100 * s.p_model:.0f} (adil oran {1 / s.p_model:.2f}) · "
              f"getiri {100 * (s.oran * s.p_model - 1):+.1f}% · göreli {100 * (s.oran * s.p_model * a['tipik_marj'] - 1):+.1f}%")
        w("")
    lst("Yüksek olasılıklı (model ≥ %70)", guvenli)
    lst("Değer tarafı (olasılık ≥ %30, site tipiğinden iyi fiyat)", deger)
    lst("Sürpriz (düşük olasılık, fiyatı modele göre yüksek)", surpriz)
    if k:
        iyi = [x for x in k["parcalama"] if x["kazanc"] >= 0.03 and x["A"].p_model and x["A"].p_model >= 0.05][:5]
        if iyi:
            w("**Aynı tahmini daha yüksek oranla almak (parçalayarak)**")
            for x in iyi:
                parca = " + ".join(f"{p.ad} @{p.oran:.2f}" for p in x["parcalar"])
                w(f"- **{x['A'].ad}** doğrudan @{x['A'].oran:.2f} yerine {parca} → sentetik @{x['o_sent']:.2f} "
                  f"(%{100 * x['kazanc']:+.1f}) · model olasılığı %{100 * x['A'].p_model:.0f}")
            w("")
    w("> Not: Model sitenin kendi oranlarından türetilir; sitenin bilmediği bir bilgiyi (sakatlık, kadro) bilmez. "
      "Beklenen getirisi pozitif seçenek nadirdir; anomaliler 'sitenin kendi içinde tutarsız olduğu yer'dir, kesin sonuç değildir.")
    w("")
    _gecmis_bolumu(a, w)
    _takim_bolumu(a, w)
    if a["atlanan"]:
        w("<details><summary>Modele bağlanamayan pazarlar</summary>\n")
        for ad, neden in a["atlanan"]:
            w(f"- {ad}: {neden}")
        w("\n</details>")
    return "\n".join(out)
