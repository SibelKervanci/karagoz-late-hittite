# -*- coding: utf-8 -*-
"""
kaplama_kontrol.py  —  Siluet maskelerini fotoğrafın üzerine çizip kontrol sayfaları üretir.
analiz.py ile AYNI klasörde çalıştırın (C:\\kodlar\\bayramHoca). Spyder'da F5.
Çıktı: kaplama_kontrol\\<GRUP>_<sayfa>.jpg   (her sayfada 12 figür; kırmızı çizgi = maskenin dış hattı)
"""
import os, sys
import numpy as np, cv2

GRUPLAR = ["IN"]          # kontrol edilecek gruplar, ör. ["IN", "CN", "MA"]
SAYFA_BASI = 12
KARE = 420                # her karenin piksel boyu

KOK = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
os.chdir(KOK); sys.path.insert(0, KOK)
import analiz as A        # analiz.py'nin yükleme fonksiyonlarını kullanır (analizi çalıştırmaz)

df = A.figurleri_yukle()
CIK = os.path.join(KOK, "kaplama_kontrol"); os.makedirs(CIK, exist_ok=True)


def kare(satir):
    m = A.maske_oku(satir.yol)
    yol = satir.gorsel
    img = cv2.imdecode(np.fromfile(yol, np.uint8), cv2.IMREAD_COLOR) if yol and os.path.exists(yol) else None
    if img is None:
        t = np.full((KARE, KARE, 3), 255, np.uint8)
        cv2.putText(t, satir.figur_id + " FOTO YOK", (10, 30), 0, 0.7, (0, 0, 255), 2)
        return t
    o = satir.olcek
    if o < 1:
        img = cv2.resize(img, None, fx=o, fy=o, interpolation=cv2.INTER_AREA)
    x0, y0 = int(round(satir.x0 * o)), int(round(satir.y0 * o))
    H, W = img.shape[:2]
    # maskeyi fotoğraf koordinatına yerleştir (maskeler 10 px kenar boşluklu)
    tam = np.zeros((H, W), np.uint8)
    mh, mw = m.shape
    ys, xs = y0 - 10, x0 - 10
    a0, b0 = max(ys, 0), max(xs, 0)
    a1, b1 = min(ys + mh, H), min(xs + mw, W)
    if a1 > a0 and b1 > b0:
        tam[a0:a1, b0:b1] = m[a0 - ys:a1 - ys, b0 - xs:b1 - xs]
    kont, _ = cv2.findContours(tam, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(img, kont, -1, (0, 0, 255), max(2, int(round(max(H, W) / 300))))
    s = (KARE - 30) / max(H, W)
    img = cv2.resize(img, (max(1, int(W * s)), max(1, int(H * s))))
    t = np.full((KARE, KARE, 3), 255, np.uint8)
    t[30:30 + img.shape[0], :img.shape[1]] = img
    cv2.putText(t, f"{satir.figur_id}  {satir.get('yontem', '')}", (5, 22), 0, 0.6, (0, 0, 0), 2)
    return t


for g in GRUPLAR:
    alt = df[df.grup == g].reset_index(drop=True)
    for p in range(0, len(alt), SAYFA_BASI):
        kareler = [kare(alt.iloc[i]) for i in range(p, min(p + SAYFA_BASI, len(alt)))]
        while len(kareler) % 4:
            kareler.append(np.full((KARE, KARE, 3), 255, np.uint8))
        sayfa = np.vstack([np.hstack(kareler[k:k + 4]) for k in range(0, len(kareler), 4)])
        ad = os.path.join(CIK, f"{g}_{p // SAYFA_BASI + 1}.jpg")
        cv2.imencode(".jpg", sayfa, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tofile(ad)
        print("yazıldı:", ad)
print("Bitti. kaplama_kontrol klasöründeki jpg'leri gönderin.")
