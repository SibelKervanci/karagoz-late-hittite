#!/usr/bin/env python3
"""
Orthmann (1971) PDF'inden levha (Tafel) görsellerini ve katalog metnini çıkarır.

Kurulum:
  pip install pymupdf opencv-python numpy pandas pytesseract
  (OCR için ayrıca Tesseract programı + Almanca dil paketi gerekir;
   Windows: https://github.com/UB-Mannheim/tesseract/wiki  -> kurulumda "German" seçin)

Adımlar (sırayla çalıştırın):
  1) python orthmann_cikar.py bilgi   kitap.pdf
       -> sayfa sayısı, metin katmanı var mı, sayfa başına gömülü görsel sayısı
  2) python orthmann_cikar.py sayfa   kitap.pdf --bas 150 --son 260
       -> levha sayfalarını 400 dpi PNG olarak kaydeder (orthmann/sayfalar/)
  3) python orthmann_cikar.py kirp    kitap.pdf --bas 150 --son 260
       -> her levha sayfasındaki fotoğrafları ayrı ayrı kırpar (orthmann/kirpilmis/)
          ve altlarındaki etiketi (ör. "Malatya A/6", "Taf. 12a") OCR ile okuyup
          orthmann/kirpilmis/kirpmalar.csv dosyasına yazar
  4) python orthmann_cikar.py metin    kitap.pdf --bas 1 --son 149
       -> katalog/metin sayfalarını metne çevirir (orthmann/metin/), metin katmanı
          yoksa Almanca OCR yapar. Üslup grupları (Sp. I/II/III) bu metinden çıkarılır.

Not: Sayfa aralıklarını 1. adımın çıktısına ve kitabın içindekiler kısmına göre belirleyin.
"""
import argparse
import re
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pymupdf

OUT = Path("orthmann")

try:
    import pytesseract
    # Windows'ta Tesseract PATH'te değilse yolunu açıkça verin:
    # pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
except ImportError:
    pytesseract = None


def page_range(doc, bas, son):
    bas = max(1, bas or 1)
    son = min(doc.page_count, son or doc.page_count)
    return range(bas - 1, son)


def render(page, dpi=400):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)


def ocr(img, lang="deu", psm=6):
    if pytesseract is None:
        return ""
    try:
        return pytesseract.image_to_string(img, lang=lang, config=f"--psm {psm}").strip()
    except Exception as e:  # Tesseract kurulu değilse
        return f"[OCR hatası: {e}]"


# ------------------------------------------------------------------ 1) bilgi
def cmd_bilgi(doc, a):
    rows = []
    for i in range(doc.page_count):
        p = doc[i]
        txt = p.get_text().strip()
        imgs = p.get_images(full=True)
        rows.append(dict(sayfa=i + 1, metin_karakter=len(txt), gomulu_gorsel=len(imgs),
                         ilk_satir=txt.splitlines()[0][:60] if txt else ""))
    df = pd.DataFrame(rows)
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "sayfa_bilgisi.csv", index=False, encoding="utf-8-sig")
    print(f"Sayfa sayısı: {doc.page_count}")
    print(f"Metin katmanı olan sayfa: {(df.metin_karakter > 50).sum()}")
    print(f"Sayfa başına gömülü görsel (en sık): {df.gomulu_gorsel.value_counts().head(3).to_dict()}")
    print("Her sayfada tam olarak 1 görsel varsa PDF taranmış demektir -> 'kirp' adımını kullanın.")
    print(f"Ayrıntı: {OUT / 'sayfa_bilgisi.csv'}  (Excel'de açıp levha sayfalarını bulun)")


# ------------------------------------------------------------------ 2) sayfa
def cmd_sayfa(doc, a):
    d = OUT / "sayfalar"
    d.mkdir(parents=True, exist_ok=True)
    for i in page_range(doc, a.bas, a.son):
        cv2.imwrite(str(d / f"s{i + 1:03d}.png"), render(doc[i], a.dpi))
        print(f"  sayfa {i + 1}")


# ------------------------------------------------------------------ 3) kirp
def _longest_run(flags):
    best, cur, start, bs = 0, 0, 0, 0
    for i, f in enumerate(flags):
        if f:
            if cur == 0:
                start = i
            cur += 1
            if cur > best:
                best, bs = cur, start
        else:
            cur = 0
    return bs, best


def refine(gray, x, y, bw, bh):
    """Kutuyu yalnızca fotoğrafın yoğun kısmına daraltır (altındaki yazıyı dışarıda bırakır)."""
    sub = gray[y:y + bh, x:x + bw] < 235
    r0, rl = _longest_run(sub.mean(axis=1) > 0.6)      # fotoğraf satırları yoğun, yazı satırları seyrek
    c0, cl = _longest_run(sub.mean(axis=0) > 0.6)
    if rl < 0.3 * bh or cl < 0.3 * bw:                   # emin değilsek orijinal kutu
        return (x, y, bw, bh)
    return (x + c0, y + r0, cl, rl)


def find_photos(gray, min_frac=0.02):
    """Beyaz levha sayfasındaki fotoğraf bloklarını bulur (koyu, büyük dikdörtgensi alanlar)."""
    h, w = gray.shape
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, mask = cv2.threshold(blur, 235, 255, cv2.THRESH_BINARY_INV)      # kağıt dışı her şey
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(15, w // 80), max(15, h // 80)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)                    # fotoğrafı tek parça yap
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    boxes = []
    for x, y, bw, bh, area in stats[1:]:
        if bw * bh < min_frac * w * h:            # küçük parçalar = yazı, sayfa numarası
            continue
        if area / (bw * bh) < 0.5:                # içi boş çerçeveler
            continue
        boxes.append(refine(gray, x, y, bw, bh))
    # okuma sırası: yukarıdan aşağı, soldan sağa
    boxes.sort(key=lambda b: (round(b[1] / (h * 0.1)), b[0]))
    return boxes


def cmd_kirp(doc, a):
    d = OUT / "kirpilmis"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in page_range(doc, a.bas, a.son):
        gray = render(doc[i], a.dpi)
        h, w = gray.shape
        boxes = find_photos(gray)
        for j, (x, y, bw, bh) in enumerate(boxes, 1):
            crop = gray[y:y + bh, x:x + bw]
            name = f"orthmann_s{i + 1:03d}_{j:02d}.png"
            cv2.imwrite(str(d / name), crop)
            # Etiket: fotoğrafın hemen altındaki şerit
            cap = gray[min(h, y + bh): min(h, y + bh + int(0.05 * h)), x: x + bw]
            label = ocr(cap, psm=7) if cap.size else ""
            rows.append(dict(dosya=name, sayfa=i + 1, sira=j, x=x, y=y, genislik=bw, yukseklik=bh,
                             etiket_ocr=re.sub(r"\s+", " ", label), eser_no="", not_=""))
        print(f"  sayfa {i + 1}: {len(boxes)} fotoğraf")
    df = pd.DataFrame(rows)
    df.to_csv(d / "kirpmalar.csv", index=False, encoding="utf-8-sig")
    print(f"\nToplam {len(df)} kırpma -> {d}.  'eser_no' sütununu elle kontrol edin/doldurun.")


# ------------------------------------------------------------------ 4) metin
def cmd_metin(doc, a):
    d = OUT / "metin"
    d.mkdir(parents=True, exist_ok=True)
    allt = []
    for i in page_range(doc, a.bas, a.son):
        p = doc[i]
        txt = p.get_text().strip()
        kaynak = "pdf"
        if len(txt) < 50:                          # metin katmanı yok -> OCR
            txt, kaynak = ocr(render(p, 300), psm=4), "ocr"
        (d / f"s{i + 1:03d}.txt").write_text(txt, encoding="utf-8")
        allt.append(f"\n\n===== SAYFA {i + 1} ({kaynak}) =====\n{txt}")
        print(f"  sayfa {i + 1} ({kaynak}, {len(txt)} karakter)")
    (OUT / "orthmann_tum_metin.txt").write_text("".join(allt), encoding="utf-8")
    print(f"\nTüm metin: {OUT / 'orthmann_tum_metin.txt'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("adim", choices=["bilgi", "sayfa", "kirp", "metin"])
    ap.add_argument("pdf")
    ap.add_argument("--bas", type=int, help="ilk sayfa (1'den başlar)")
    ap.add_argument("--son", type=int, help="son sayfa")
    ap.add_argument("--dpi", type=int, default=400)
    a = ap.parse_args()
    doc = pymupdf.open(a.pdf)
    {"bilgi": cmd_bilgi, "sayfa": cmd_sayfa, "kirp": cmd_kirp, "metin": cmd_metin}[a.adim](doc, a)


if __name__ == "__main__":
    main()
