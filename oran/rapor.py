"""Excel (eski iddaa exceli tarzı) ve telefondan açılan HTML rapor."""
from __future__ import annotations

import html
import json
import math
import os
from datetime import datetime

import pandas as pd


def _sayi(v):
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float):
        return None if math.isnan(v) else round(v, 4)
    return v


def _tablo(df: pd.DataFrame) -> list[dict]:
    return [{k: _sayi(v) for k, v in r.items()} for r in df.to_dict("records")] if df is not None else []


def excel(sonuclar: list[dict], geritest: dict | None, dosya: str) -> str:
    os.makedirs(os.path.dirname(dosya) or ".", exist_ok=True)
    tah, y90, esl, maclar, komb, dg = [], [], [], [], [], []
    for m in sonuclar:
        ad = f"{m['ev']} - {m['dep']}"
        bas = {"Kod": m["kod"], "Tarih": m["tarih"], "Saat": m["saat"], "Lig": m["lig"], "Maç": ad}
        n, a = m["nesine"], m.get("avrupa") or {}
        maclar.append({**bas, "MBS": m["mbs"], "Nesine 1": n["o1"], "Nesine X": n["ox"], "Nesine 2": n["o2"],
                       "Nesine 2,5 Alt": n["o_alt"], "Nesine 2,5 Üst": n["o_ust"],
                       "Avrupa 1": a.get("a1"), "Avrupa X": a.get("ax"), "Avrupa 2": a.get("a2"),
                       "Avrupa 2,5 Üst": a.get("a_ust"), "Pinnacle 1": a.get("pin_1"),
                       "Bet365 1": a.get("b365_1"), "Eşleşme kaynağı": m["kaynak"]})
        satir = dict(bas)
        for g in m["gruplar"]:
            s = g["secenekler"][0]
            satir[g["grup"]] = f"{s['sonuc']} %{s['yz']}" + (f" ({s['nesine_oran']})" if s["nesine_oran"] else "")
        tah.append(satir)
        for s in m["yuzde90"]:
            y90.append({**bas, "Market": s["grup"], "Sonuç": s["sonuc"], "Eşleşmede %": s["yuzde"],
                        "Tutan / Eşleşen": f"{s['tutan']}/{s['n']}", "Seçilen oranlar": s["kombinasyon"],
                        "Tolerans ±%": s["tolerans"], "Uzlaşı": s["uzlasi"], "YZ %": s["yz"],
                        "Nesine oranı": s["nesine_oran"], "Nesine ihtimali %": s.get("ima"),
                        "Fark (puan)": s.get("fark")})
        for d in m.get("firsat", []):
            dg.append({**bas, "Market": d["grup"], "Sonuç": d["sonuc"], "Nesine oranı": d["oran"],
                       "Eşleşme %": d["eslesme"], "Tutan/Eşleşen": f"{d['tutan']}/{d['n']}",
                       "YZ %": d["yz"], "Avrupa oranı": d["avrupa_oran"], "Avrupa ihtimali %": d["avrupa_ihtimal"],
                       "Birleşik ihtimal %": d["ihtimal"], "Oran hareketi %": d["hareket"],
                       "Şüpheli": ", ".join(d["supheli"]), "Puan": d["puan"]})
        for e in m["eslesen"]:
            esl.append({"Kod": m["kod"], "Analiz edilen maç": ad, "Geçmiş tarih": e["tarih"], "Lig": e["lig"],
                        "Geçmiş maç": e["mac"], "1 / X / 2": e["oran"], "2,5 Alt / Üst": e["au"],
                        "İY": e["iy"], "MS": e["ms"], "Oran farkı %": e["fark"]})
        for s in m["sinyaller"]:
            komb.append({"Kod": m["kod"], "Maç": ad, "Seçilen oranlar": s["oran_kombinasyonu"],
                         "Tolerans ±%": round(s["tolerans"] * 100), "Sonuç": s["ad"],
                         "Eşleşen": s["n"], "Tutan": s["tutan"], "%": round(s["yuzde"] * 100, 1)})

    with pd.ExcelWriter(dosya, engine="xlsxwriter") as w:
        def yaz(df, ad):
            df.to_excel(w, sheet_name=ad, index=False)
            ws = w.sheets[ad]
            ws.freeze_panes(1, 0)
            if len(df.columns):
                ws.autofilter(0, 0, max(len(df), 1), len(df.columns) - 1)
            for i, k in enumerate(df.columns):
                genis = min(max([len(str(k))] + [len(str(v)) for v in df[k].head(300)]) + 2, 45)
                ws.set_column(i, i, genis)

        d = pd.DataFrame(dg)
        yaz(d.sort_values("Puan", ascending=False) if len(d) else d, "Fırsatlar")
        yaz(pd.DataFrame(tah), "Tahminler")
        d = pd.DataFrame(y90)
        yaz(d.sort_values(["Eşleşmede %"], ascending=False) if len(d) else d, "Yüksek Eşleşmeler")
        yaz(pd.DataFrame(esl), "Eşleşen Geçmiş Maçlar")
        yaz(pd.DataFrame(maclar), "Maçlar ve Oranlar")
        yaz(pd.DataFrame(komb), "Kombinasyon Detayı")
        if geritest:
            yaz(geritest["pazar"], "Geri Test - Market")
            yaz(geritest["excel"], "Geri Test - Eşleşme %")
    return dosya


def html_rapor(sonuclar: list[dict], geritest: dict | None, dosya: str, excel_adi: str | None) -> str:
    veri = [{k: v for k, v in m.items() if k not in ("sinyaller", "kombinasyonlar")} for m in sonuclar]
    gt = None
    if geritest:
        gt = {"ozet": geritest["ozet"], "pazar": _tablo(geritest["pazar"]),
              "excel": _tablo(geritest["excel"].astype({"dilim": str}) if len(geritest["excel"]) else None),
              "excel_grup": _tablo(geritest["excel_grup"]), "firsat": _tablo(geritest.get("firsat"))}
    zaman = datetime.now().strftime("%d.%m.%Y %H:%M")
    sayfa = SABLON.replace("__VERI__", json.dumps(veri, ensure_ascii=False, default=str, separators=(",", ":"))) \
        .replace("__GT__", json.dumps(gt, ensure_ascii=False, default=str)) \
        .replace("__ZAMAN__", html.escape(zaman)) \
        .replace("__EXCEL__", html.escape(excel_adi or ""))
    os.makedirs(os.path.dirname(dosya) or ".", exist_ok=True)
    with open(dosya, "w", encoding="utf-8") as f:
        f.write(sayfa)
    return dosya


SABLON = r"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Oran Eşleştirme Analizi</title>
<style>
:root{--bg:#0f1216;--kart:#181c22;--cizgi:#2a3039;--yazi:#e7eaee;--soluk:#8b95a3;--yesil:#3ecf8e;--sari:#f2c14e;--kirmizi:#ef6461;--mavi:#5aa9e6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--yazi);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:12px 14px;border-bottom:1px solid var(--cizgi);position:sticky;top:0;background:var(--bg);z-index:2}
h1{font-size:17px;margin:0 0 2px}.alt{color:var(--soluk);font-size:12px}
.arac{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
input,select{background:var(--kart);color:var(--yazi);border:1px solid var(--cizgi);border-radius:8px;padding:7px;font-size:14px}
input[type=search]{flex:1;min-width:150px}label{display:flex;align-items:center;gap:5px;color:var(--soluk);font-size:13px}
main{padding:10px;max-width:980px;margin:auto}
.kutu{background:var(--kart);border:1px solid var(--cizgi);border-radius:12px;padding:12px;margin-bottom:12px}
.kutu h2{font-size:15px;margin:0 0 6px}h3{font-size:13px;margin:10px 0 4px;color:var(--soluk);font-weight:600}
.takim{font-weight:700;font-size:16px}.lig{color:var(--soluk);font-size:12px}
.oranlar{display:flex;gap:5px;flex-wrap:wrap;margin:8px 0;font-size:12px}
.oranlar span{background:#11151a;border:1px solid var(--cizgi);border-radius:6px;padding:2px 7px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:5px 4px;text-align:left;border-top:1px solid var(--cizgi);vertical-align:top}
th{color:var(--soluk);font-weight:500;font-size:11px}td.s,th.s{text-align:right;white-space:nowrap}
.rozet{display:inline-block;border-radius:5px;padding:0 6px;font-size:12px;font-weight:700}
.r90{background:#173d2c;color:var(--yesil)}.r80{background:#3d3517;color:var(--sari)}.r0{background:#2a2f37;color:var(--soluk)}
.deger{color:var(--yesil);font-weight:700}.kotu{color:var(--soluk)}
.not{color:var(--soluk);font-size:12px}details summary{cursor:pointer;color:var(--mavi);font-size:13px;margin-top:6px}
.yildiz{background:#122b20;border:1px solid #1f5a40;border-radius:8px;padding:6px 8px;margin:6px 0}
.yildiz b{color:var(--yesil)}.alt-sec{color:var(--soluk);font-size:12px}
.para{background:#2b2410;border:1px solid #6b5318;border-radius:8px;padding:6px 8px;margin:6px 0}.para b{color:var(--sari)}
.skor{font-weight:700;font-variant-numeric:tabular-nums}a{color:var(--mavi)}
</style></head><body>
<header><h1>Oran Eşleştirme — Nesine bülteni</h1>
<div class="alt">Güncelleme: __ZAMAN__ · Geçmiş: football-data.co.uk (Avrupa bahis şirketleri) <span id="xl"></span></div>
<div class="arac"><input type="search" id="ara" placeholder="Takım, lig, maç kodu...">
<select id="gun"></select>
<select id="esik"><option value="95">%95+ eşleşme</option><option value="90">%90+ eşleşme</option><option value="85">%85+ eşleşme</option><option value="80" selected>%80+ eşleşme</option></select>
<select id="minoran"><option value="1.2">Oran 1,20+</option><option value="1.5" selected>Oran 1,50+</option><option value="2">Oran 2,00+</option><option value="3">Oran 3,00+</option></select>
<select id="sira"><option value="deger">Fırsat puanı önce</option><option value="fark">En şaşırtıcı eşleşme</option><option value="guc">En yüksek eşleşme</option><option value="saat">Saate göre</option></select>
<label><input type="checkbox" id="sadece"> Sadece eşleşmesi olanlar</label></div></header>
<main><div id="gt"></div><div id="ozet"></div><div id="liste"></div></main>
<script>
const V=__VERI__, GT=__GT__, XL="__EXCEL__";
const e=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const P=x=>x==null?'–':'%'+(x*100).toFixed(1);
if(XL)document.getElementById('xl').innerHTML=' · <a href="'+XL+'">Excel indir</a>'+(/; wv\)/.test(navigator.userAgent)?'':' · <a href="https://github.com/glorks111/iddaa/releases/download/apk/iddaa-anomali.apk">Android APK</a>');
function rozet(p){const c=p>=90?'r90':p>=80?'r80':'r0';return `<span class="rozet ${c}">%${p}</span>`}
function gtKutu(){if(!GT)return'';
 const g90=(GT.excel||[]).filter(r=>r.dilim==='%90-95')[0];
 return `<details class="kutu"><summary><b>Geri test</b>${g90?': %90+ eşleşmeler gerçekte '+P(g90.gercek)+' tuttu':''} — ayrıntı</summary>
 <div class="not">Son sezondan ${GT.ozet.test_mac} maç; sistem sadece o maçlardan <b>önceki</b> ${GT.ozet.egitim_mac.toLocaleString('tr')} maçı görerek tahmin etti.</div>
 <h3>Her markette en olası sonuç (YZ) gerçekte</h3>
 <table><tr><th>Market</th><th class="s">YZ dedi</th><th class="s">Gerçek</th><th class="s">Kâr/zarar*</th></tr>
 ${GT.pazar.map(r=>`<tr><td>${e(r.grup)}</td><td class="s">${P(r.yz_ortalama)}</td><td class="s"><b>${P(r.isabet)}</b></td><td class="s">${r.kar_zarar==null?'':P(r.kar_zarar)}</td></tr>`).join('')}</table>
 <h3>Excel yöntemi: kombinasyonda yüksek çıkan sonuç gerçekte</h3>
 <table><tr><th>Eşleşmede</th><th class="s">Sinyal</th><th class="s">Ortalama</th><th class="s">Gerçek</th></tr>
 ${(GT.excel||[]).map(r=>`<tr><td>${e(r.dilim)}</td><td class="s">${r.sinyal}</td><td class="s">${P(r.soylenen)}</td><td class="s"><b>${P(r.gercek)}</b></td></tr>`).join('')}</table>
 ${(GT.firsat||[]).length?`<h3>💰 Fırsat kuralı (eşleşme %80+, oran 1,50+) gerçekte — MS, 2,5 A/Ü, Avrupa ort. oranıyla</h3>
 <table><tr><th>Puan ≥</th><th class="s">Bahis</th><th class="s">İhtimal</th><th class="s">Gerçek</th><th class="s">Kâr/zarar</th></tr>
 ${GT.firsat.map(r=>`<tr><td>${r.deger_esigi.toFixed(2)}</td><td class="s">${r.sinyal}</td><td class="s">${P(r.yz)}</td><td class="s"><b>${P(r.gercek)}</b></td><td class="s">${P(r.kar)}</td></tr>`).join('')}</table>`:''}
 ${GT.ozet.surpriz_sinyal?`<h3>"Oranın beklentisinden fazla gelmiş" sonuçlar gerçekte (MS, 2,5 A/Ü)</h3>
 <table><tr><th>Sinyal</th><th class="s">Oranın ihtimali</th><th class="s">Eşleşmede</th><th class="s">Gerçek</th><th class="s">Kâr/zarar</th></tr>
 <tr><td>${GT.ozet.surpriz_sinyal}</td><td class="s">${P(GT.ozet.surpriz_ima)}</td><td class="s">${P(GT.ozet.surpriz_eslesme)}</td><td class="s"><b>${P(GT.ozet.surpriz_gercek)}</b></td><td class="s">${P(GT.ozet.surpriz_kar)}</td></tr></table>
 <p class="not">Eşleşmede fazla gelmiş görünen sonuç, gerçekte oranın söylediği kadar geliyor: oranlar bu bilgiyi zaten içeriyor. Uzun vadede işe yarayan tek ölçü 💰 <b>değerli oran</b>: Nesine'nin oranı keskin Avrupa piyasasının (Pinnacle) adil oranından yüksekse.</p>`:''}
 <p class="not">Az maçlı eşleşmede %90 çıkan sonuç gerçekte daha az tutar (şans payı). YZ yüzdeleri ise gerçeğe yakın. *Avrupa ortalama oranıyla; Nesine oranı daha düşük olduğundan sonuç daha kötü olur. Hiçbir yöntem kazanç garanti etmez.</p></details>`}
const gunler=[...new Set(V.map(m=>m.tarih))];
const $=i=>document.getElementById(i);
$('gun').innerHTML='<option value="">Tüm günler</option>'+gunler.map(g=>`<option>${e(g)}</option>`).join('');
// Seçimler telefonda saklanır; sayfa yenilense de kaybolmaz
const AY='oranAyar6';const ACIK={};
function ayarYukle(){try{const a=JSON.parse(localStorage.getItem(AY)||'{}');
 if(a.esik)$('esik').value=a.esik;if(a.sira)$('sira').value=a.sira;if(a.gun!=null&&gunler.includes(a.gun))$('gun').value=a.gun;
 if(a.minoran)$('minoran').value=a.minoran;if(a.sadece!=null)$('sadece').checked=a.sadece;if(a.ara)$('ara').value=a.ara}catch(_){}}
function ayarKaydet(){try{localStorage.setItem(AY,JSON.stringify({esik:$('esik').value,sira:$('sira').value,gun:$('gun').value,
 minoran:$('minoran').value,sadece:$('sadece').checked,ara:$('ara').value}))}catch(_){}}
let ES=90,MINO=1.5;
function esikli(m){return m.yuzde90.filter(s=>s.yuzde>=ES&&(s.nesine_oran||0)>=MINO)}
const firsat=m=>m.firsat||[];
const enDeger=m=>(firsat(m)[0]||{}).puan||0;
const pRenk=d=>d>=1?'deger':'';
const yuz=v=>v==null?'–':'%'+v;
function fSatir(d){return `<div class="para">💰 <b>${e(d.grup)}: ${e(d.sonuc)} · Nesine ${d.oran}</b> · puan <b class="${pRenk(d.puan)}">${d.puan.toFixed(2)}</b>
 <div class="not">Eski maçlar: ${d.tutan}/${d.n} (%${d.eslesme}, düzeltilmiş %${d.eslesme_duzeltilmis}) · YZ ${yuz(d.yz)} · Avrupa ${d.avrupa_oran?d.avrupa_oran+' ('+yuz(d.avrupa_ihtimal)+')':'yok'} → birleşik ihtimal <b>%${d.ihtimal}</b>${d.hareket?' · oran hareketi '+(d.hareket>0?'+':'')+d.hareket+'%':''}${d.supheli.length?' · 📉 '+e(d.supheli.join(', ')):''}</div></div>`}
function esTablo(m){return `<table><tr><th>Tarih</th><th>Maç · oranlar</th><th class="s">İY</th><th class="s">MS</th></tr>`+m.eslesen.map(x=>`<tr><td>${e(x.tarih)}<div class="alt-sec">${e(x.lig)}</div></td><td>${e(x.mac)}<div class="alt-sec">${e(x.oran)}${x.au?' · A/Ü '+e(x.au):''}</div></td><td class="s skor">${e(x.iy)}</td><td class="s skor">${e(x.ms)}</td></tr>`).join('')+'</table>'}
function kart(m,i){const n=m.nesine,a=m.avrupa;
 const o=[`Nesine ${n.o1} / ${n.ox} / ${n.o2}`];if(n.o_ust)o.push(`2,5 A/Ü ${n.o_alt} / ${n.o_ust}`);
 if(a&&a.a1)o.push(`Avrupa ${a.a1} / ${a.ax} / ${a.a2}`);if(a&&a.pin_1)o.push(`Pinnacle ${a.pin_1} / ${a.pin_x} / ${a.pin_2}`);
 const y=m._y.map(s=>`<div class="yildiz">⭐ <b>${e(s.grup)}: ${e(s.sonuc)}</b> — eşleşen ${s.n} maçın ${s.tutan}'inde geldi ${rozet(s.yuzde)}
   <div class="not">${s.ima!=null?`Nesine oranı ${s.nesine_oran} → ihtimal %${s.ima}, eşleşmede %${s.yuzde} (<b>${s.fark>=0?'+':''}${s.fark}</b> puan) · `:''}Seçilen oranlar: ${e(s.kombinasyon)} (±%${s.tolerans}) · YZ %${s.yz??'–'}</div></div>`).join('');
 const fs=firsat(m);
 const dv=fs.map(fSatir).join('');
 const sp=(m.supheli||[]).length?`<div class="not" style="color:#f2c14e">📉 Şüpheli oran hareketi: ${m.supheli.map(x=>e(x.sonuc)+' '+x.oran+(x.hareket!=null?' (ilk görülenden '+(x.hareket>0?'+':'')+x.hareket+'%)':'')+(x.pay_farki!=null&&x.pay_farki>=5?' (kâr payı çıkınca Nesine %'+x.ima+', Avrupa %'+x.avrupa_ihtimal+': '+x.pay_farki+' puan fazla kırılmış)':'')).join(' · ')}</div>`:'';
 const g=m.gruplar.map(gr=>{const s=gr.secenekler[0],ey=s.en_yuksek;const alt=gr.secenekler.slice(1,3).map(x=>`${e(x.sonuc.replace(gr.grup+' ',''))} %${x.yz}`).join(', ');
   return `<tr><td><b>${e(gr.grup)}</b><div class="alt-sec">${alt?'sonra: '+alt:''}</div></td><td><span class="skor">${e(s.sonuc)}</span></td><td class="s">%${s.yz??'–'}</td>
   <td class="s">${ey?rozet(ey.yuzde)+' <span class="not">'+ey.tutan+'/'+ey.n+'</span>':'–'}</td><td class="s">${s.nesine_oran??'<span class="kotu">–</span>'}</td></tr>`}).join('');
 return `<div class="kutu"><div class="takim">${e(m.ev)} – ${e(m.dep)}</div>
 <div class="lig">${e(m.tarih)} ${e(m.saat)} · ${e(m.lig)} · Kod ${e(m.kod)}${m.mbs?' · MBS '+m.mbs:''}</div>
 <div class="oranlar">${o.map(x=>`<span>${e(x)}</span>`).join('')}</div>
 ${dv}${sp}${y||`<div class="not">Bu maçta oranı ${MINO}+ olan %${ES}+ eşleşme yok.</div>`}
 <h3>Market tahminleri</h3><table><tr><th>Market</th><th>En olası</th><th class="s">YZ</th><th class="s">Eşleşmede en yüksek</th><th class="s">Nesine</th></tr>${g}</table>
 <details data-i="${i}"><summary>Oranı en yakın ${m.eslesen.length} geçmiş maç (İY / MS skorları)</summary><div class="es"></div></details></div>`}
// Liste parça parça çizilir (20'şer); aşağı kaydırdıkça devamı gelir -> kasma olmaz
const PARCA=20;let L=[],gosterilen=0;
const liste=$('liste'),kartlar=document.createElement('div'),devam=document.createElement('button');
devam.textContent='Daha fazla maç göster';devam.style.cssText='width:100%;padding:12px;margin:4px 0 20px;background:#181c22;color:#5aa9e6;border:1px solid #2a3039;border-radius:10px;font-size:14px';
const bilgi=document.createElement('div');bilgi.className='not';bilgi.style.margin='0 0 8px';
liste.append(bilgi,kartlar,devam);
function ekle(){if(gosterilen>=L.length)return;const son=Math.min(L.length,gosterilen+PARCA);let h='';
 for(let i=gosterilen;i<son;i++)h+=kart(L[i],i);kartlar.insertAdjacentHTML('beforeend',h);gosterilen=son;devam.style.display=gosterilen<L.length?'':'none'}
devam.onclick=ekle;
if('IntersectionObserver' in window)new IntersectionObserver(g=>{if(g[0].isIntersecting)ekle()},{rootMargin:'800px'}).observe(devam);
kartlar.addEventListener('toggle',ev=>{const d=ev.target;if(d.tagName==='DETAILS'&&d.open){const k=d.querySelector('.es');if(k&&!k.innerHTML)k.innerHTML=esTablo(L[+d.dataset.i])}},true);
function ciz(){ayarKaydet();
 const q=$('ara').value.trim().toLocaleLowerCase('tr'),gn=$('gun').value,sad=$('sadece').checked,sr=$('sira').value;
 ES=+$('esik').value;MINO=+$('minoran').value;let say=0;
 for(const m of V){m._y=esikli(m);if(m._y.length)say++}
 L=V.filter(m=>(!gn||m.tarih===gn)&&(!sad||m._y.length)&&(!q||(m.ev+' '+m.dep+' '+m.lig+' '+m.kod).toLocaleLowerCase('tr').includes(q)));
 if(sr==='deger')L.sort((a,b)=>enDeger(b)-enDeger(a)||((b._y[0]||{}).fark||-99)-((a._y[0]||{}).fark||-99));
 if(sr==='fark')L.sort((a,b)=>((b._y[0]||{}).fark??-99)-((a._y[0]||{}).fark??-99));
 if(sr==='guc')L.sort((a,b)=>((b._y[0]||{}).yuzde||0)-((a._y[0]||{}).yuzde||0)||b._y.length-a._y.length);
 bilgi.textContent=`${L.length} maç · ${say} maçta %${ES}+ eşleşme var`;
 kartlar.innerHTML='';gosterilen=0;ekle()}
$('gt').innerHTML=gtKutu();ozetCiz();
function ozetCiz(){const D=[];for(const m of V)for(const d of firsat(m))D.push([d,m]);D.sort((a,b)=>b[0].puan-a[0].puan);
 const S=[];for(const m of V)for(const x of (m.supheli||[]))S.push([x,m]);S.sort((a,b)=>((a[0].hareket??0)-(a[0].pay_farki??0))-((b[0].hareket??0)-(b[0].pay_farki??0)));
 const f=GT&&GT.firsat&&GT.firsat[0];
 $('ozet').innerHTML=`<details class="kutu" id="dFir"${ACIK.dFir?' open':''}><summary><b>💰 Bugünün fırsatları (${D.length})</b>${D[0]?' — en iyi: '+e(D[0][1].ev)+' '+e(D[0][0].sonuc)+' '+D[0][0].oran:''}</summary><div class="not">Kural: eski maçlardaki eşleşmede <b>%80+</b> gelmiş ve Nesine oranı <b>1,50+</b>. Puan = birleşik ihtimal × Nesine oranı × oran hareketi çarpanı. Birleşik ihtimal = %50 Avrupa adil ihtimali + %25 YZ + %25 eski maç eşleşmesi (az maçlıysa YZ'ye doğru düzeltilmiş); Avrupa oranı yoksa %50 YZ + %50 eşleşme. Nesine oranı ilk görüldüğünden %5+ düştüyse veya kâr payları çıkarıldıktan sonra Nesine bu sonucu Avrupa'dan 5+ puan fazla kırmışsa (para girişi / şüpheli hareket) puan artar. Nesine oranının Avrupa'dan düşük olması tek başına şüpheli değildir: Nesine'nin kâr payı zaten %15-20 fazla. <b>1,00 üstü</b> puan: oran, ihtimale göre iyi.${f?` <br>Geri test: bu kural geçmişte ${f.sinyal} kez çıktı, ihtimal ${P(f.yz)} dedi, gerçekte <b>${P(f.gercek)}</b> tuttu, kâr/zarar ${P(f.kar)}.`:''}</div>`+
 (D.length?`<table><tr><th>Maç</th><th>Sonuç</th><th class="s">Nesine</th><th class="s">Eşleşme</th><th class="s">İhtimal</th><th class="s">Puan</th></tr>`+D.slice(0,25).map(([d,m])=>`<tr><td>${e(m.ev)} – ${e(m.dep)}<div class="alt-sec">${e(m.tarih)} ${e(m.saat)} · Kod ${e(m.kod)}</div></td><td>${e(d.sonuc)}<div class="alt-sec">${d.avrupa_oran?'Avrupa '+d.avrupa_oran:'Avrupa yok'}${d.supheli.length?' · 📉':''}</div></td><td class="s">${d.oran}</td><td class="s">%${d.eslesme}<div class="alt-sec">${d.tutan}/${d.n}</div></td><td class="s">%${d.ihtimal}</td><td class="s ${pRenk(d.puan)}"><b>${d.puan.toFixed(2)}</b></td></tr>`).join('')+'</table>':'<div class="not" style="margin-top:6px">Şu an kurala uyan fırsat yok.</div>')+`</details><details class="kutu" id="dSup"${ACIK.dSup?' open':''}><summary><b>📉 Şüpheli oran hareketleri (${S.length})</b></summary><div class="not">Nesine oranı ilk görüldüğünden %10+ düştüyse, ya da kâr payları çıkarıldıktan sonra Nesine bu sonuca Avrupa'dan 5+ puan fazla ihtimal veriyorsa (normal kâr payından fazla kırmışsa).</div>`+
 (S.length?`<table><tr><th>Maç</th><th>Sonuç</th><th class="s">Nesine</th><th class="s">Neden</th></tr>`+S.slice(0,15).map(([x,m])=>`<tr><td>${e(m.ev)} – ${e(m.dep)}<div class="alt-sec">${e(m.tarih)} ${e(m.saat)}</div></td><td>${e(x.sonuc)}</td><td class="s">${x.oran}</td><td class="s">${x.hareket!=null&&x.hareket<=-10?'Oran '+x.hareket+'%':''}${x.pay_farki!=null&&x.pay_farki>=5?'<div class="alt-sec">Nesine %'+x.ima+' / Avrupa %'+x.avrupa_ihtimal+'</div>':''}</td></tr>`).join('')+'</table>':'<div class="not" style="margin-top:6px">📉 Şüpheli oran hareketi: Nesine oranları her güncellemede saklanıyor; hareketler ikinci güncellemeden itibaren görünür.</div>')+'</details>';
 for(const id of ['dFir','dSup'])$(id).addEventListener('toggle',ev=>{ACIK[id]=ev.target.open})}
let zam;$('ara').addEventListener('input',()=>{clearTimeout(zam);zam=setTimeout(ciz,300)});
['gun','sira','sadece','esik','minoran'].forEach(i=>$(i).addEventListener('change',ciz));
ayarYukle();ciz();
</script></body></html>"""


# ---------------------------------------------------------------- iddaa uygulaması için birleşik çıktı
# Uygulama her maçın raporunda bu dosyayı kullanır: eşleştirme motorunun (YZ + eski maç eşleşmesi)
# sonuçları iddaa analiziyle aynı tabloya girer. Maç anahtarı Nesine maç kodu (bültendeki C).
OZET_GRUP = {"MS": 3, "2,5 A/Ü": 2, "KG": 2, "İY/MS": 9, "Skor": 6, "İY": 3, "3,5 A/Ü": 2, "İY 1,5 A/Ü": 2,
             "Toplam Gol": 4}


def _gt_ozet(geritest):
    if not geritest:
        return None
    o = {"test_mac": geritest["ozet"].get("test_mac"), "baslangic": geritest["ozet"].get("test_baslangic")}
    ex = geritest.get("excel")
    if ex is not None and len(ex):
        o["dilim"] = [{"d": str(r["dilim"]), "n": int(r["sinyal"]), "s": round(float(r["soylenen"]), 3),
                       "g": round(float(r["gercek"]), 3)} for _, r in ex.iterrows()]
    pz = geritest.get("pazar")
    if pz is not None and len(pz):
        o["pazar"] = [{"g": r["grup"], "n": int(r["mac"]), "i": round(float(r["isabet"]), 3),
                       "k": None if r["kar_zarar"] != r["kar_zarar"] else round(float(r["kar_zarar"]), 3)}
                      for _, r in pz.iterrows()]
    fr = geritest.get("firsat")
    if fr is not None and len(fr):
        o["firsat"] = [{"e": float(r["deger_esigi"]), "n": int(r["sinyal"]), "g": round(float(r["gercek"]), 3),
                        "o": round(float(r["ort_oran"]), 2), "k": round(float(r["kar"]), 3)} for _, r in fr.iterrows()]
    return o


def iddaa_json(sonuclar: list[dict], geritest: dict | None, dosya: str, excel_adi: str | None) -> str:
    maclar = {}
    for m in sonuclar:
        gr = {}
        for g in m["gruplar"]:
            if g["grup"] not in OZET_GRUP:
                continue
            gr[g["grup"]] = [[s["sonuc"], s["yz"], (s["en_yuksek"] or {}).get("yuzde"), (s["en_yuksek"] or {}).get("tutan"),
                              (s["en_yuksek"] or {}).get("n"), s["nesine_oran"]] for s in g["secenekler"][:OZET_GRUP[g["grup"]]]]
        maclar[str(m["kod"])] = {
            "g": gr,
            "f": [{k: f[k] for k in ("grup", "sonuc", "oran", "eslesme", "tutan", "n", "kombinasyon", "yz",
                                       "avrupa_ihtimal", "ihtimal", "puan", "supheli")} for f in m["firsat"][:4]],
            "y": [{k: s[k] for k in ("grup", "sonuc", "yuzde", "tutan", "n", "kombinasyon", "tolerans", "nesine_oran",
                                       "ima", "fark", "uzlasi")} for s in m["yuzde90"][:6]],
            "e": [[x["tarih"], x["mac"], x["oran"], x["au"], x["iy"], x["ms"]] for x in m["eslesen"][:10]],
            "k": m["kombinasyon_sayisi"], "q": m["kaynak"],
        }
    cikti = {"zaman": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "excel": excel_adi, "geritest": _gt_ozet(geritest),
             "maclar": maclar}
    os.makedirs(os.path.dirname(dosya) or ".", exist_ok=True)
    with open(dosya, "w", encoding="utf-8") as f:
        json.dump(cikti, f, ensure_ascii=False, separators=(",", ":"), default=str)
    return dosya
