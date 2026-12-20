# -*- coding: utf-8 -*-
"""
ritter_levha.py  —  Ritter'in "Karagös: türkische Schattenspiele" ciltlerinden (ve benzeri
kitaplardan) Karagöz figürü levhalarını ayıklar.

Önce PDF'leri TARAYICIDAN elle indirin (site robot kontrolü yaptığı için betik indiremez):
  Folge 1 (1924, Die Blutpappel):          https://doi.org/10.25673/100959
  Folge 2 (1941, Ausflug nach Jalowa):     https://doi.org/10.25673/98583
  Folge 3 (1953, 65 levha, 115 resim):     https://opendata.uni-halle.de/handle/1981185920/102918
  (Hepsi: https://www.menalib.de → "Karagös" / MENAdoc)
PDF'leri şu klasöre koyun:  kontrol_data/ritter_pdf/

Sonra Spyder'da F5. Betik her sayfaya bakar; RESİM ağırlıklı ya da çok az metinli sayfaları
(levhalar) 300 dpi JPG olarak kontrol_data/KG_ritter/ klasörüne yazar. Metin sayfalarını atlar.
Ardından kontrol_tarama_olustur.py'yi tekrar çalıştırınca bu levhalar Tarama_Kontrol.xlsx'in
KG sayfasına eklenir (o ana kadarki kararlar korunur).

Ayıklama sonucu: kontrol_data/KG_ritter/ritter_levhalar.csv (hangi PDF, hangi sayfa, neden seçildi).
Yanlışlıkla atlanan levha olursa AYARLAR'daki eşikleri gevşetin ya da sayfa numarasını
ZORLA_EKLE listesine yazın.
"""
import re
from pathlib import Path

import pandas as pd

# ================================================================ AYARLAR
PDF_KLASOR = Path("kontrol_data") / "ritter_pdf"
CIKTI = Path("kontrol_data") / "KG_ritter"
DPI = 300
KOYU_ORAN = 0.04        # sayfa ortasının bu kadarı koyuysa (fotoğraf) levha adayı
RENK_ORAN = 0.06        # sayfa ortasının bu kadarı belirgin renkliyse (renkli levha) levha adayı
KONTRAST = 24           # sayfa ortasında gri ton sapması bundan büyükse levha adayı
COK_METIN = 250         # metin katmanında bundan çok kelime varsa metin sayfasıdır, alınmaz
ZORLA_EKLE = {}         # örn. {"Ritter_1953.pdf": [612, 613]}  (1'den başlayan PDF sayfa no)
# ================================================================


def merkez_olcu(sayfa):
    """Sayfanın kenarlarını atıp ortasında koyu, renkli ve kontrastlı alanın oranını ölçer."""
    import fitz
    import numpy as np
    pix = sayfa.get_pixmap(dpi=40, colorspace=fitz.csRGB)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(int)
    H, W = a.shape[:2]
    a = a[int(H * .12):int(H * .85), int(W * .18):int(W * .82)]
    gri = a.mean(axis=2)
    doyma = a.max(axis=2) - a.min(axis=2)
    return float((gri < 150).mean()), float((doyma > 60).mean()), float(gri.std())


def main():
    import fitz
    CIKTI.mkdir(parents=True, exist_ok=True)
    pdfler = sorted(PDF_KLASOR.glob("*.pdf"))
    if not pdfler:
        print(f"PDF bulunamadı. Ritter ciltlerini tarayıcıdan indirip şuraya koyun: {PDF_KLASOR.resolve()}")
        return
    satirlar = []
    for pdf in pdfler:
        secilen = 0
        with fitz.open(pdf) as doc:
            print(f"{pdf.name}: {len(doc)} sayfa taranıyor...")
            ornek = range(0, len(doc), max(1, len(doc) // 40))
            metinli = sum(len(doc[k].get_text("words")) > 20 for k in ornek) > len(ornek) * 0.3
            print("  metin katmanı " + ("var" if metinli else "YOK – koyuluk ölçütü kullanılacak"))
            for i, sayfa in enumerate(doc, 1):
                kelime = len(sayfa.get_text("words"))
                koyu, renk, kontrast = merkez_olcu(sayfa)
                zorla = i in ZORLA_EKLE.get(pdf.name, [])
                # Levha: sayfanın ORTASINDA koyu ya da renkli geniş bir alan var (fotoğraf/figür).
                # Kenarlar (siyah zemin, kitap sırtı, kütüphane şeridi) ölçüme girmez.
                gorsel = koyu > KOYU_ORAN or renk > RENK_ORAN or kontrast > KONTRAST
                levha = gorsel and (kelime < COK_METIN if metinli else True)
                neden = f"{kelime} kelime, koyu %{koyu * 100:.0f}, renkli %{renk * 100:.0f}, kontrast {kontrast:.0f}"
                if not (levha or zorla):
                    continue
                hedef = CIKTI / f"{pdf.stem}_s{i:04d}.jpg"
                if not hedef.exists():
                    sayfa.get_pixmap(dpi=DPI).save(hedef)
                # (alt yazı aşağıda metin katmanından okunur)
                metin = " ".join(sayfa.get_text().split())
                metin = metin.replace("Universitäts- und Landesbibliothek Sachsen-Anhalt", "")
                metin = re.sub(r"urn:nbn:\S+", "", metin).strip()
                satirlar.append({"pdf": pdf.name, "pdf_sayfa": i, "neden": "elle eklendi" if zorla else neden,
                                 "altyazi": metin[:250], "local_path": str(hedef)})
                secilen += 1
        print(f"  {secilen} levha sayfası seçildi")
    pd.DataFrame(satirlar).to_csv(CIKTI / "ritter_levhalar.csv", index=False, encoding="utf-8-sig")
    print(f"\nToplam {len(satirlar)} levha sayfası: {CIKTI.resolve()}")
    print("Klasördeki resimlere göz atın: metin sayfası karışmışsa silebilirsiniz; tarama sırasında da Dışla – Y verilir.")


if __name__ == "__main__":
    main()
