#!/usr/bin/env python3
"""
Tarama_HM.xlsx dosyasına küçük önizleme görselleri ekler.

Kullanım (C:\\kodlar\\bayramHoca klasöründe, hm_data klasörünün yanında):
    python onizleme_ekle.py
Spyder'da F5 de olur. Çıktı: Tarama_HM_onizlemeli.xlsx (orijinal dosya değişmez).

Kurulum: pip install openpyxl pillow
"""
import io
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
from PIL import Image

GIRIS = "Tarama_HM.xlsx"
CIKIS = "Tarama_HM_onizlemeli.xlsx"
YUKSEKLIK_PX = 130          # önizleme yüksekliği (piksel)
SAYFALAR = ["Tarama", "İkinci kodlayıcı"]


def kucuk_resim(yol):
    with Image.open(yol) as im:
        im = im.convert("RGB")
        oran = YUKSEKLIK_PX / im.height
        im = im.resize((max(1, int(im.width * oran)), YUKSEKLIK_PX))
        if im.width > 2 * YUKSEKLIK_PX:                   # çok geniş panoramaları sınırla
            im.thumbnail((2 * YUKSEKLIK_PX, YUKSEKLIK_PX))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=70)
        buf.seek(0)
        return XLImage(buf)


def main():
    wb = load_workbook(GIRIS)
    for ad in SAYFALAR:
        ws = wb[ad]
        basliklar = {ws.cell(1, j).value: j for j in range(1, ws.max_column + 1)}
        yol_col, on_col = basliklar["yol"], basliklar["Önizleme"]
        harf = ws.cell(1, on_col).column_letter
        ws.column_dimensions[harf].width = 2 * YUKSEKLIK_PX / 7
        eklenen = eksik = 0
        for r in range(2, ws.max_row + 1):
            yol = ws.cell(r, yol_col).value
            if not yol:
                continue
            p = Path(str(yol).replace("\\", "/"))
            if not p.exists():
                eksik += 1
                continue
            try:
                img = kucuk_resim(p)
            except Exception as e:
                print(f"  açılamadı: {p} ({e})")
                eksik += 1
                continue
            ws.add_image(img, f"{harf}{r}")
            ws.row_dimensions[r].height = YUKSEKLIK_PX * 0.78
            eklenen += 1
            if eklenen % 200 == 0:
                print(f"  {ad}: {eklenen} önizleme...")
        print(f"{ad}: {eklenen} önizleme eklendi, {eksik} görsel bulunamadı")
    wb.save(CIKIS)
    print(f"\nKaydedildi: {Path(CIKIS).resolve()}")


if __name__ == "__main__":
    main()
