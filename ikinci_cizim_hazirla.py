# -*- coding: utf-8 -*-
"""
ikinci_cizim_hazirla.py  —  İkinci kişinin (Bayram Hoca) siluet çizimi için tek dosyalık HTML aracı üretir.
analiz.py ile AYNI klasörde çalıştırın (C:\\kodlar\\bayramHoca), Spyder'da F5.

Çıktı:  Ikinci_Cizim.html   -> Bayram Hoca'ya gönderin (WhatsApp / e-posta). Chrome'da açılır, kurulum gerekmez.
        ikinci_cizim_liste.csv  (seçilen figürler; sizde kalsın)
Hoca çizimi bitirince "Sonuçları indir" düğmesiyle ikinci_cizim_sonuc.json dosyasını size gönderir.
"""
import os, sys, json, base64
import numpy as np, cv2

ORNEK = {"LH": 8, "KG": 6, "CN": 5, "EG": 3, "NA": 3, "IN": 3, "MA": 2}   # toplam 30
TOHUM = 2026
MAKS_PIKSEL = 1000          # gösterilen görüntünün en uzun kenarı
KENAR = 0.15                # figür kutusunun çevresine bırakılan pay

KOK = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
os.chdir(KOK); sys.path.insert(0, KOK)
import analiz as A

df = A.figurleri_yukle()
df = df[df.dis_hat == "tam"].reset_index(drop=True)
rng = np.random.default_rng(TOHUM)
secim = []
for g, n in ORNEK.items():
    alt = df[df.grup == g]
    secim += list(rng.choice(alt.index.values, size=min(n, len(alt)), replace=False))
rng.shuffle(secim)
sec = df.loc[secim].reset_index(drop=True)

ogeler = []
for _, r in sec.iterrows():
    img = cv2.imdecode(np.fromfile(r.gorsel, np.uint8), cv2.IMREAD_COLOR)
    o = r.olcek
    if o < 1:
        img = cv2.resize(img, None, fx=o, fy=o, interpolation=cv2.INTER_AREA)
    H, W = img.shape[:2]
    bx0, by0 = round(r.x0 * o), round(r.y0 * o)
    bx1, by1 = round(r.x1 * o), round(r.y1 * o)
    mx, my = int((bx1 - bx0) * KENAR), int((by1 - by0) * KENAR)
    cx0, cy0 = max(bx0 - mx, 0), max(by0 - my, 0)
    cx1, cy1 = min(bx1 + mx, W), min(by1 + my, H)
    kes = img[cy0:cy1, cx0:cx1]
    f = min(1.0, MAKS_PIKSEL / max(kes.shape[:2]))
    if f < 1:
        kes = cv2.resize(kes, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", kes, [cv2.IMWRITE_JPEG_QUALITY, 85])
    ogeler.append({"id": r.figur_id, "img": "data:image/jpeg;base64," + base64.b64encode(buf).decode(),
                   "cx0": cx0, "cy0": cy0, "f": f, "W": W, "H": H,
                   "kutu": [(bx0 - cx0) * f, (by0 - cy0) * f, (bx1 - cx0) * f, (by1 - cy0) * f]})

sec[["figur_id", "grup", "gorsel"]].to_csv(os.path.join(KOK, "ikinci_cizim_liste.csv"), index=False, encoding="utf-8-sig")

HTML = r"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Siluet çizimi (ikinci kodlayıcı)</title>
<style>
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#222;color:#eee;display:flex;height:100vh;overflow:hidden}
#yan{width:300px;padding:14px;background:#2d2d2d;overflow:auto;font-size:14px;line-height:1.45}
#yan h2{font-size:17px;margin:4px 0 8px}#yan b{color:#ffd54f}
button{margin:3px 2px;padding:7px 10px;font-size:14px;border:0;border-radius:4px;background:#555;color:#fff;cursor:pointer}
button.ana{background:#2e7d32}button.uyari{background:#b71c1c}
#tuval{flex:1;position:relative}canvas{position:absolute;left:0;top:0;cursor:crosshair}
#durum{font-size:15px;margin:8px 0;color:#90caf9}ul{padding-left:18px;margin:6px 0}
</style></head><body>
<div id="yan">
<h2>Siluet çizimi</h2>
<div id="durum"></div>
<p><b>Sarı kesikli kutudaki figürün</b> dış hattını çizin.</p>
<ul>
<li><b>Sol tuşu basılı tutup</b> figürün kenarı boyunca sürükleyin. Tek tek tıklayarak da nokta koyabilirsiniz.</li>
<li>Çizgi başladığı yere kendiliğinden kapanır; tam başlangıca götürmeniz gerekmez.</li>
<li><b>Z</b>: son çizgi parçasını geri al &nbsp; <b>R</b>: baştan çiz</li>
<li><b>Fare tekerleği</b>: yakınlaştır &nbsp; <b>Sağ tuş sürükle</b>: kaydır</li>
<li><b>Enter</b>: bitti, sonraki figür &nbsp; <b>← →</b>: önceki / sonraki</li>
</ul>
<p><b>Kurallar</b> (İlkay Hoca'nın çizimindeki gibi):</p>
<ul>
<li>Başlık, kanat, kuyruk, giysi <b>dahil</b>.</li>
<li>Elde tutulan nesneler (asa, mızrak, kılıç vb.) ve kuklanın <b>çubuğu hariç</b>.</li>
<li>Kukla parçaları tek siluet olarak çizilir.</li>
<li>Bacak arası gibi açıklıkları dış hatla izleyin (içi boş bırakılır).</li>
</ul>
<button class="ana" onclick="bitir()">Bitti → sonraki (Enter)</button>
<button onclick="geriAl()">Geri al (Z)</button>
<button onclick="sifirla()">Baştan (R)</button><br>
<button onclick="git(-1)">← Önceki</button><button onclick="git(1)">Sonraki →</button><br>
<button class="uyari" onclick="atla()">Bu figürü çizemiyorum</button>
<hr><button class="ana" onclick="indir()" style="width:100%;padding:11px">Sonuçları indir</button>
<p style="font-size:12px;color:#aaa">Çizimler bu tarayıcıda otomatik saklanır; ara verebilirsiniz. Bitince <b>Sonuçları indir</b>'e basın ve inen <b>ikinci_cizim_sonuc.json</b> dosyasını İlkay Hoca'ya gönderin.</p>
</div>
<div id="tuval"><canvas id="c"></canvas></div>
<script>
const OG=__OGELER__;
const KEY="ikinci_cizim_v1";
let kayit={};try{kayit=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){kayit={}}
let i=0,cizgiler=[],img=new Image(),olc=1,ox=0,oy=0,basili=false,kaydir=false,sx=0,sy=0;
const cv=document.getElementById("c"),cx=cv.getContext("2d"),tv=document.getElementById("tuval");
function sakla(){try{localStorage.setItem(KEY,JSON.stringify(kayit))}catch(e){}}
function boyut(){cv.width=tv.clientWidth;cv.height=tv.clientHeight;ciz()}
window.addEventListener("resize",boyut);
function yukle(k){i=(k+OG.length)%OG.length;const o=OG[i];const s=kayit[o.id];
 cizgiler=s&&s.cizgiler?JSON.parse(JSON.stringify(s.cizgiler)):[];
 img=new Image();img.onload=()=>{olc=Math.min(cv.width/img.width,cv.height/img.height)*0.95;
 ox=(cv.width-img.width*olc)/2;oy=(cv.height-img.height*olc)/2;ciz()};img.src=o.img;durum()}
function durum(){const n=Object.values(kayit).filter(v=>v.bitti||v.atla).length;
 const s=kayit[OG[i].id];document.getElementById("durum").innerHTML=
 `Figür <b>${i+1}</b> / ${OG.length} &nbsp; (${OG[i].id})<br>Tamamlanan: <b>${n}</b> / ${OG.length}`+
 (s&&s.bitti?"<br><span style='color:#81c784'>Bu figür çizildi ✓</span>":"")+(s&&s.atla?"<br><span style='color:#e57373'>Atlandı</span>":"")}
function noktalar(){return cizgiler.flat()}
function ciz(){cx.setTransform(1,0,0,1,0,0);cx.fillStyle="#222";cx.fillRect(0,0,cv.width,cv.height);
 if(!img.width)return;cx.setTransform(olc,0,0,olc,ox,oy);cx.drawImage(img,0,0);
 const k=OG[i].kutu;cx.setLineDash([8/olc,6/olc]);cx.strokeStyle="#ffeb3b";cx.lineWidth=2/olc;
 cx.strokeRect(k[0],k[1],k[2]-k[0],k[3]-k[1]);cx.setLineDash([]);
 const p=noktalar();if(!p.length)return;cx.beginPath();cx.moveTo(p[0][0],p[0][1]);
 for(const q of p)cx.lineTo(q[0],q[1]);
 const s=kayit[OG[i].id];if(s&&s.bitti){cx.closePath();cx.fillStyle="rgba(255,0,0,0.25)";cx.fill()}
 cx.strokeStyle="#ff1744";cx.lineWidth=2/olc;cx.stroke();
 cx.fillStyle="#00e5ff";cx.beginPath();cx.arc(p[0][0],p[0][1],4/olc,0,7);cx.fill()}
function konum(e){const b=cv.getBoundingClientRect();return[(e.clientX-b.left-ox)/olc,(e.clientY-b.top-oy)/olc]}
cv.addEventListener("contextmenu",e=>e.preventDefault());
cv.addEventListener("mousedown",e=>{if(e.button===2){kaydir=true;sx=e.clientX;sy=e.clientY;return}
 if(e.button!==0)return;basili=true;if(kayit[OG[i].id])kayit[OG[i].id].bitti=false;cizgiler.push([konum(e)]);ciz()});
window.addEventListener("mousemove",e=>{if(kaydir){ox+=e.clientX-sx;oy+=e.clientY-sy;sx=e.clientX;sy=e.clientY;ciz();return}
 if(!basili)return;const p=konum(e),s=cizgiler[cizgiler.length-1],q=s[s.length-1];
 if(Math.hypot(p[0]-q[0],p[1]-q[1])*olc>=3){s.push(p);ciz()}});
window.addEventListener("mouseup",e=>{if(e.button===2){kaydir=false;return}if(basili){basili=false;ara()}});
cv.addEventListener("wheel",e=>{e.preventDefault();const b=cv.getBoundingClientRect(),mx=e.clientX-b.left,my=e.clientY-b.top;
 const z=e.deltaY<0?1.15:1/1.15;ox=mx-(mx-ox)*z;oy=my-(my-oy)*z;olc*=z;ciz()},{passive:false});
function ara(){const o=OG[i];kayit[o.id]=Object.assign(kayit[o.id]||{},{cizgiler:cizgiler});sakla();durum()}
function geriAl(){cizgiler.pop();if(kayit[OG[i].id])kayit[OG[i].id].bitti=false;ara();ciz()}
function sifirla(){cizgiler=[];kayit[OG[i].id]={cizgiler:[]};sakla();ciz();durum()}
function bitir(){if(noktalar().length<10){alert("Önce figürün dış hattını çizin.");return}
 const o=OG[i];kayit[o.id]={cizgiler:cizgiler,bitti:true,atla:false};sakla();ciz();sonrakiBos()}
function sonrakiBos(){for(let k=1;k<=OG.length;k++){const j=(i+k)%OG.length,s=kayit[OG[j].id];
 if(!(s&&(s.bitti||s.atla))){yukle(j);return}}durum();alert("Bütün figürler tamamlandı. Şimdi 'Sonuçları indir'e basın.")}
function atla(){const n=prompt("Neden çizemiyorsunuz? (ör. figür seçilemiyor, oturuyor, kırık)");if(n===null)return;
 kayit[OG[i].id]={cizgiler:[],atla:true,neden:n};sakla();sonrakiBos()}
function git(d){yukle(i+d)}
document.addEventListener("keydown",e=>{if(e.target.tagName==="INPUT")return;const k=e.key.toLowerCase();
 if(k==="enter")bitir();else if(k==="z"||k==="backspace"){e.preventDefault();geriAl()}else if(k==="r")sifirla();
 else if(k==="arrowright")git(1);else if(k==="arrowleft")git(-1)});
function indir(){const out={tarih:new Date().toISOString(),figurler:[]};
 for(const o of OG){const s=kayit[o.id]||{};const p=(s.cizgiler||[]).flat();
  out.figurler.push({id:o.id,bitti:!!s.bitti,atla:!!s.atla,neden:s.neden||"",W:o.W,H:o.H,
   nokta:s.bitti?p.map(q=>[o.cx0+q[0]/o.f,o.cy0+q[1]/o.f]):[]})}
 const n=out.figurler.filter(f=>f.bitti).length;
 if(n<OG.length&&!confirm(`${OG.length} figürden ${n} tanesi çizildi. Yine de indirilsin mi?`))return;
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(out)],{type:"application/json"}));
 a.download="ikinci_cizim_sonuc.json";a.click()}
boyut();yukle(0);
</script></body></html>"""

with open(os.path.join(KOK, "Ikinci_Cizim.html"), "w", encoding="utf-8") as fh:
    fh.write(HTML.replace("__OGELER__", json.dumps(ogeler)))
print(f"Hazır: Ikinci_Cizim.html  ({len(ogeler)} figür, "
      f"{os.path.getsize(os.path.join(KOK, 'Ikinci_Cizim.html'))/1e6:.1f} MB)")
print(sec.grup.value_counts().to_dict())
