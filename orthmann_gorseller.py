#!/usr/bin/env python3
"""
Orthmann (1971) PDF'indeki levha fotoğraflarını JPG olarak kaydeder ve
hm_data/metadata.csv ile aynı sütun yapısında bir metadata tablosu üretir.

Spyder'da F5 ile çalışır: aşağıdaki AYARLAR bölümünü düzenlemeniz yeterli.

Kurulum (bir kez):
  pip install pymupdf opencv-python numpy pandas pytesseract
  + Tesseract programı (Almanca dil paketiyle):
    https://github.com/UB-Mannheim/tesseract/wiki  (kurulumda "German" seçin)

Çıktılar:
  orthmann/jpg/orthmann_s569_01.jpg ...      -> kırpılmış fotoğraflar
  orthmann/sayfa_jpg/orthmann_s569.jpg ...   -> sayfaların tamamı (kontrol için)
  orthmann/orthmann_metadata.csv             -> görsel başına bir satır
"""
import hashlib
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pymupdf

# ============================== AYARLAR ==============================
PDF_YOLU = "orthmann.pdf"   # PDF'in adı (bu betikle aynı klasörde) ya da tam yolu
BAS_SAYFA = 569             # PDF'teki ilk sayfa numarası (görüntüleyicinin gösterdiği)
SON_SAYFA = 642             # PDF'teki son sayfa numarası
DPI = 400                   # tarama çözünürlüğü; dosyalar çok büyükse 300 yapın
JPG_KALITE = 95
TUM_SAYFAYI_DA_KAYDET = True
CIKTI = Path("orthmann")
TESSERACT_YOLU = r"C:\Program Files\Tesseract-OCR\tesseract.exe"   # Windows varsayılanı
# ====================================================================

try:
    import pytesseract
    if Path(TESSERACT_YOLU).exists():
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_YOLU
except ImportError:
    pytesseract = None

# Orthmann'daki yer adları -> hittitemonuments.com klasör adları (eşleştirme için)
YER_KLASOR = {
    "malatya": "arslantepe", "arslantepe": "arslantepe",
    "karkemisch": "karkamis", "karkamis": "karkamis", "karkemis": "karkamis",
    "djerablus": "karkamis", "jerablus": "karkamis", "carchemish": "karkamis",
    "zincirli": "zincirli", "sendschirli": "zincirli", "sam'al": "zincirli",
    "sakcagozu": "sakcagozu", "tell halaf": "tellhalaf", "tell tayinat": "telltainat",
    "tell tainat": "telltainat", "tell ahmar": "tellahmar", "maras": "maras",
    "marasch": "maras", "karatepe": "karatepe", "ain dara": "aindara",
    "aleppo": "aleppo", "halab": "aleppo", "hama": "hama", "ivriz": "ivriz",
    "gurun": "gurun", "bor": "bor", "kululu": "kululu", "kizildag": "kizildag",
    "karadag": "karadag", "adiyaman": "adiyaman", "gaziantep": "gaziantep",
    "samsat": "samsat", "sultanhan": "sultanhani", "ancoz": "ancoz",
    "domuztepe": "domuztepe", "golludag": "golludag", "birecik": "birecik",
    "boybeypinari": "boybeypinari", "ciftlik": "ciftlik", "darende": "darende",
    "gercin": "gercin", "ordekburnu": "ordekburnu", "korkun": "korkun",
    "kurtul": "kurtul", "arslantas": "arslantas", "arslan tash": "arslantas2",
    "islahiye": "islahiye", "kurubel": "kurubel", "palanga": "palanga",
    "eregli": "eregli", "nigde": "nigde", "kayseri": "kayseri", "urfa": "urfa",
    "tilsevet": "tilsevet", "meharde": "meharde", "restan": "restan",
    "qal'at el mudiq": "qalatelmudiq", "jisr el hadid": "jisrelhadid",
}

COLS = ["site", "page_url", "object_title", "image_url", "local_path", "credit",
        "license_ok", "orthmann_ref", "hawkins_ref", "location_text", "description",
        "image_sources", "sha256",
        # Orthmann'a özgü ek sütunlar
        "kaynak", "pdf_sayfa", "tafel", "sira", "dosya", "yer", "etiket_ocr", "kontrol"]


def sade(s):
    """Aksanları kaldırıp küçük harfe çevirir (Karkamış -> karkamis)."""
    s = s.replace("ı", "i").replace("İ", "i")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def ocr(img, psm=6):
    if pytesseract is None:
        return ""
    try:
        return re.sub(r"\s+", " ", pytesseract.image_to_string(
            img, lang="deu", config=f"--psm {psm}")).strip()
    except Exception:
        return ""


def render(page, dpi):
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)


# ------------------------------------------------ fotoğraf bulma
def _longest_run(flags):
    best = cur = start = bs = 0
    for i, f in enumerate(flags):
        if f:
            start = i if cur == 0 else start
            cur += 1
            if cur > best:
                best, bs = cur, start
        else:
            cur = 0
    return bs, best


def _refine(gray, x, y, bw, bh):
    sub = gray[y:y + bh, x:x + bw] < 235
    r0, rl = _longest_run(sub.mean(axis=1) > 0.6)
    c0, cl = _longest_run(sub.mean(axis=0) > 0.6)
    if rl < 0.3 * bh or cl < 0.3 * bw:
        return (x, y, bw, bh)
    return (x + c0, y + r0, cl, rl)


def fotograflari_bul(gray, min_oran=0.02):
    h, w = gray.shape
    _, mask = cv2.threshold(cv2.GaussianBlur(gray, (5, 5), 0), 235, 255, cv2.THRESH_BINARY_INV)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(15, w // 80), max(15, h // 80)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    kutular = [_refine(gray, x, y, bw, bh) for x, y, bw, bh, a in stats[1:]
               if bw * bh >= min_oran * w * h and a / (bw * bh) >= 0.5]
    kutular.sort(key=lambda b: (round(b[1] / (h * 0.1)), b[0]))   # yukarıdan aşağı, soldan sağa
    return kutular


# ------------------------------------------------ etiket çözümleme
def etiketi_coz(etiket):
    """'Malatya A/6' -> ('Malatya', 'Malatya A/6');  'Adıyaman 1' -> ('Adıyaman', 'Adıyaman 1')"""
    m = re.search(r"([A-ZÄÖÜÇŞİ][\w'äöüçşğıİ\- ]{1,30}?)\s+([A-Z]{1,2}\s?\d?\s*/\s*\d+\s?[a-z]?)", etiket)
    if not m:
        m = re.search(r"([A-ZÄÖÜÇŞİ][\w'äöüçşğıİ\- ]{1,30}?)\s+(\d{1,3}\s?[a-z]?)\b", etiket)
    if not m:
        return "", ""
    yer = m.group(1).strip()
    numara = re.sub(r"\s+", "", m.group(2))
    return yer, yer + " " + numara


def klasor_bul(yer):
    s = sade(yer)
    if s in YER_KLASOR:
        return YER_KLASOR[s]
    for k, v in YER_KLASOR.items():          # "Tell Halaf A3" gibi uzun etiketler
        if s.startswith(k):
            return v
    return ""


def tafel_bul(gray):
    """Sayfanın üst ve alt şeridinde 'Tafel 12' / 'Taf. 12' / tek sayı arar."""
    h = gray.shape[0]
    for serit in (gray[: int(0.07 * h)], gray[int(0.93 * h):]):
        t = ocr(serit, psm=6)
        m = re.search(r"Taf(?:el|\.)?\s*([0-9IVXL]+)", t, re.I) or re.search(r"\b(\d{1,3})\b", t)
        if m:
            return m.group(1)
    return ""


# ------------------------------------------------ ana akış
def main():
    if not Path(PDF_YOLU).exists():
        raise SystemExit(f"PDF bulunamadı: {Path(PDF_YOLU).resolve()}  -> AYARLAR'daki PDF_YOLU'nu düzeltin.")
    if pytesseract is None:
        print("UYARI: pytesseract yok; etiketler okunmayacak (görseller yine kaydedilir).")

    doc = pymupdf.open(PDF_YOLU)
    son = min(SON_SAYFA, doc.page_count)
    jpg_dir, sayfa_dir = CIKTI / "jpg", CIKTI / "sayfa_jpg"
    jpg_dir.mkdir(parents=True, exist_ok=True)
    if TUM_SAYFAYI_DA_KAYDET:
        sayfa_dir.mkdir(parents=True, exist_ok=True)
    q = [cv2.IMWRITE_JPEG_QUALITY, JPG_KALITE]
    rows = []

    for no in range(BAS_SAYFA, son + 1):
        gray = render(doc[no - 1], DPI)
        h, w = gray.shape
        if TUM_SAYFAYI_DA_KAYDET:
            cv2.imwrite(str(sayfa_dir / f"orthmann_s{no:03d}.jpg"), gray, q)
        tafel = tafel_bul(gray)
        kutular = fotograflari_bul(gray)
        kontrol_sayfa = ""
        if not kutular:                       # fotoğraf ayrıştırılamadı -> tüm sayfa
            kutular, kontrol_sayfa = [(0, 0, w, h)], "kırpılamadı, tüm sayfa"

        for j, (x, y, bw, bh) in enumerate(kutular, 1):
            dosya = f"orthmann_s{no:03d}_{j:02d}.jpg"
            yol = jpg_dir / dosya
            cv2.imwrite(str(yol), gray[y:y + bh, x:x + bw], q)
            alt = gray[min(h, y + bh): min(h, y + bh + int(0.05 * h)), x:x + bw]
            etiket = ocr(alt, psm=7) if alt.size and not kontrol_sayfa else ""
            yer, ref = etiketi_coz(etiket)
            kontrol = kontrol_sayfa or ("etiket okunamadı" if not ref else "")
            rows.append({
                "site": klasor_bul(yer), "page_url": f"{Path(PDF_YOLU).name}#page={no}",
                "object_title": etiket, "image_url": "", "local_path": str(yol),
                "credit": f"W. Orthmann, 1971" + (f", Taf. {tafel}" if tafel else ""),
                "license_ok": False, "orthmann_ref": ref, "hawkins_ref": "",
                "location_text": "", "description": "", "image_sources": "Orthmann 1971",
                "sha256": hashlib.sha256(yol.read_bytes()).hexdigest(),
                "kaynak": "Orthmann 1971", "pdf_sayfa": no, "tafel": tafel, "sira": j,
                "dosya": dosya, "yer": yer, "etiket_ocr": etiket, "kontrol": kontrol,
            })
        print(f"sayfa {no}: {len(kutular)} görsel  (Taf. {tafel or '?'})  "
              + "; ".join(r["orthmann_ref"] or "?" for r in rows[-len(kutular):]))

    df = pd.DataFrame(rows, columns=COLS)
    out = CIKTI / "orthmann_metadata.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\nToplam {len(df)} görsel, {df['pdf_sayfa'].nunique()} sayfa.")
    print(f"Etiketi okunan: {(df['orthmann_ref'] != '').sum()} | "
          f"yeri eşleşen: {(df['site'] != '').sum()} | kontrol gereken: {(df['kontrol'] != '').sum()}")
    print(f"Metadata: {out.resolve()}")


if __name__ == "__main__":
    main()
