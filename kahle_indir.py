# -*- coding: utf-8 -*-
"""
kahle_indir.py  —  Paul Kahle'nin Mısır/Memlük gölge oyunu yayınlarını bulur, PDF'leri indirir
ve her sayfayı JPG olarak kaydeder (MA grubu için kaynak).

Spyder'da F5 ile çalışır. AYARLAR bölümünü gerekirse değiştirin.

Aranan yerler (ikisi de ücretsiz, kayıt gerektirmez):
  1. Zenodo   — "Der Islam" dergisinin eski sayılarındaki makaleler burada PDF olarak duruyor.
                Hedef: Kahle, "Islamische Schattenspielfiguren aus Egypten",
                Der Islam 1 (1910) 264–299 ve 2 (1911) 143–195 (figür levhaları burada).
  2. Internet Archive — Kahle'nin diğer gölge oyunu yayınları (ör. Zur Geschichte des
                arabischen Schattentheaters in Egypten, 1909).

Çıktı (kontrol_data/MA_kahle/):
  pdf/<kaynak>_<kimlik>.pdf            indirilen PDF
  sayfalar/<kaynak>_<kimlik>_s###.jpg  her sayfa (300 dpi)
  kahle_metadata.csv                   sayfa başına bir satır (yayın, sayfa no, figür_var? sütunu boş)
  kahle_bulunanlar.csv                 aramada çıkan bütün kayıtlar (indirilmeyenler dahil)

Sonra: Hoca 'kahle_metadata.csv'de figür olan sayfaları işaretler (figur_var = E),
levhadaki figürler tek tek kırpılır.
"""
import json, re, time
from pathlib import Path

import pandas as pd
import requests

try:                                   # ev internetindeki SSL filtresi için (önceki sorun)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

# ================================================================ AYARLAR
CIKTI = Path("kontrol_data") / "MA_kahle"
CONTACT = "eposta@gantep.edu.tr"       # kendi e-postanızı yazın
DPI = 300
BEKLEME = 1.0
# Zenodo'da aranacak ifadeler
ZENODO_SORGULAR = [
    'title:"Islamische Schattenspielfiguren"',
    '"islm.1910.1.3-4.264"',          # Der Islam 1 (1910) 264-299, figür 1-39
    '"islm.1911.2.1.143"',            # Der Islam 2 (1911) 143-195, figür 40-84
    'title:Schattenspiel AND creators.name:Kahle',
    'title:Schattentheater AND creators.name:Kahle',
]
# Elle bulunan PDF'ler: kontrol_data/MA_kahle/pdf/ klasörüne bırakın; betik bunları da sayfalara çevirir.
# Ör. DOI sayfası açık erişim PDF veriyorsa: https://doi.org/10.1515/islm.1910.1.3-4.264
# Internet Archive'da aranacak ifade
IA_SORGU = ('creator:(Kahle) AND (title:(Schattenspiel*) OR title:(Schattentheater) '
            'OR title:("shadow play") OR title:(Leuchtturm) OR title:(Krokodilspiel))')
# Der Islam ciltleri (Toronto Üniv. taraması, Internet Archive). 1910 ve 1911 ciltleri Kahle'nin
# 84 figürünü yayımladığı makaleyi içerir. Cilt PDF'i indirilir, makale sayfaları metin katmanından bulunur.
IA_CILTLER = ["derislam01berluoft", "derislam02berluoft", "derislam01berl", "derislam02berl"]
IA_CILT_SORGU = 'title:("Der Islam") AND (date:1910 OR date:1911 OR year:1910 OR year:1911)'
ARANAN_METIN = r"schattenspielfigur"     # makalenin sayfa başlıklarında ve metninde geçer
# Başlıkta bunlardan biri geçmeyen kayıt indirilmez (ilgisiz Kahle yayınlarını elemek için)
ILGILI = r"schatten|shadow|leuchtturm|krokodil|ibn d[aā]n"
# ================================================================

OTURUM = requests.Session()
OTURUM.headers["User-Agent"] = f"KaragozHittiteStudy/1.0 (academic research; {CONTACT})"


def getir(url, **kw):
    for deneme in range(3):
        try:
            r = OTURUM.get(url, timeout=60, **kw)
            if r.status_code == 400:                    # hatalı istek: tekrar denemenin anlamı yok
                print(f"  HTTP 400: {r.url}")
                return None
            if r.status_code in (403, 429, 503):
                bekle = (30, 120, 300)[deneme]
                print(f"  HTTP {r.status_code}, {bekle} sn bekleniyor...")
                time.sleep(bekle)
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            print(f"  hata ({deneme + 1}/3): {e}")
            time.sleep(5)
    return None


def zenodo_ara():
    bulunan = []
    for q in ZENODO_SORGULAR:
        for sayfa in range(1, 5):                     # misafir kullanıcıya sayfa başı en fazla 25 sonuç
            r = getir("https://zenodo.org/api/records", params={"q": q, "size": 25, "page": sayfa})
            if not r:
                break
            isabetler = r.json().get("hits", {}).get("hits", [])
            if not isabetler:
                break
            for h in isabetler:
                md = h.get("metadata", {})
                dosyalar = [f for f in h.get("files", []) if str(f.get("key", "")).lower().endswith(".pdf")]
                dergi = md.get("journal", {}) or {}
                bulunan.append({
                    "kaynak": "zenodo", "kimlik": str(h.get("id")),
                    "baslik": md.get("title", ""),
                    "yazar": "; ".join(c.get("name", "") for c in md.get("creators", [])),
                    "tarih": md.get("publication_date", ""),
                    "dergi": " ".join(filter(None, [dergi.get("title", ""), dergi.get("volume", ""),
                                                     dergi.get("pages", "")])),
                    "lisans": (md.get("license") or {}).get("id", "") if isinstance(md.get("license"), dict)
                              else str(md.get("license", "")),
                    "sayfa_url": h.get("links", {}).get("self_html", "") or f"https://zenodo.org/records/{h.get('id')}",
                    "pdf_url": (dosyalar[0].get("links", {}).get("self", "") if dosyalar else ""),
                    "sorgu": q,
                })
            time.sleep(BEKLEME)
            if len(isabetler) < 25:
                break
    return bulunan


def ia_ara():
    r = getir("https://archive.org/advancedsearch.php",
              params={"q": IA_SORGU, "fl[]": ["identifier", "title", "creator", "date", "licenseurl"],
                      "rows": 200, "output": "json"})
    if not r:
        return []
    bulunan = []
    for d in r.json().get("response", {}).get("docs", []):
        kimlik = d["identifier"]
        m = getir(f"https://archive.org/metadata/{kimlik}")
        pdf = ""
        if m:
            pdfler = [f["name"] for f in m.json().get("files", []) if f.get("name", "").lower().endswith(".pdf")]
            # "_text.pdf" yalnızca OCR katmanlı küçük kopya olabilir; varsa asıl PDF'i tercih et
            pdfler.sort(key=lambda ad: ("_text" in ad.lower(), len(ad)))
            if pdfler:
                pdf = f"https://archive.org/download/{kimlik}/{requests.utils.quote(pdfler[0])}"
            else:
                print(f"  {kimlik}: PDF yok; dosyalar: {[f.get('name') for f in m.json().get('files', [])][:15]}")
        yazar = d.get("creator", "")
        bulunan.append({
            "kaynak": "ia", "kimlik": kimlik, "baslik": d.get("title", ""),
            "yazar": "; ".join(yazar) if isinstance(yazar, list) else yazar,
            "tarih": d.get("date", ""), "dergi": "", "lisans": d.get("licenseurl", ""),
            "sayfa_url": f"https://archive.org/details/{kimlik}", "pdf_url": pdf, "sorgu": IA_SORGU,
        })
        time.sleep(BEKLEME)
    return bulunan


def cilt_bul():
    """Der Islam 1910/1911 ciltlerinin Internet Archive kimliklerini ve PDF adreslerini bulur."""
    kimlikler = list(IA_CILTLER)
    r = getir("https://archive.org/advancedsearch.php",
              params={"q": IA_CILT_SORGU, "fl[]": ["identifier", "title", "date", "volume"],
                      "rows": 50, "output": "json"})
    if r:
        # yalnızca 1. ve 2. cilt (1910, 1911); arama bütün ciltleri döndürebiliyor
        kimlikler += [d["identifier"] for d in r.json().get("response", {}).get("docs", [])
                      if re.search(r"derislam0?[12](?!\d)", d["identifier"]) or
                      re.search(r"(^|\D)(1|2)$", str(d.get("volume", "")))]
    bulunan = []
    for kimlik in dict.fromkeys(kimlikler):
        m = getir(f"https://archive.org/metadata/{kimlik}")
        if not m or not m.json().get("files"):
            continue
        js = m.json()
        pdfler = sorted([f["name"] for f in js["files"] if f.get("name", "").lower().endswith(".pdf")],
                        key=lambda ad: ("_text" in ad.lower(), len(ad)))
        if not pdfler:
            continue
        md = js.get("metadata", {})
        bulunan.append({"kaynak": "ia_cilt", "kimlik": kimlik, "baslik": str(md.get("title", "")),
                        "yazar": "Kahle, Paul (Der Islam cildi)", "tarih": str(md.get("date", "")),
                        "dergi": f"Der Islam {md.get('volume', '')}", "lisans": str(md.get("licenseurl", "")),
                        "sayfa_url": f"https://archive.org/details/{kimlik}",
                        "pdf_url": f"https://archive.org/download/{kimlik}/{requests.utils.quote(pdfler[0])}"})
        print(f"  cilt bulundu: {kimlik}  {md.get('title', '')} {md.get('date', '')}")
    return bulunan


def makale_sayfalari(pdf_yol, pay=2):
    """PDF'in metin katmanında ARANAN_METIN geçen sayfaları bulur; ilk ile son arasını (pay ile) döndürür."""
    import fitz
    with fitz.open(pdf_yol) as doc:
        isabet = [i for i, s in enumerate(doc, 1) if re.search(ARANAN_METIN, s.get_text(), re.I)]
        n = len(doc)
    if not isabet:
        return []
    # birbirinden 15 sayfadan fazla uzak isabet kümelerini ayır (içindekiler sayfası vb. elensin)
    kumeler, kume = [], [isabet[0]]
    for s in isabet[1:]:
        if s - kume[-1] > 15:
            kumeler.append(kume)
            kume = [s]
        else:
            kume.append(s)
    kumeler.append(kume)
    sayfalar = []
    for k in kumeler:
        if len(k) >= 3:                                  # makale gövdesi (tek tük atıflar değil)
            sayfalar += list(range(max(1, k[0] - pay), min(n, k[-1] + pay) + 1))
    return sayfalar


def sayfalari_kaydet(pdf_yol, onek, kayit, yalniz=None):
    import fitz                                    # PyMuPDF (Orthmann'da kullandığımız)
    satirlar = []
    hedef_klasor = CIKTI / "sayfalar"
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    with fitz.open(pdf_yol) as doc:
        for i, sayfa in enumerate(doc, 1):
            if yalniz is not None and i not in yalniz:
                continue
            hedef = hedef_klasor / f"{onek}_s{i:03d}.jpg"
            if not hedef.exists():
                sayfa.get_pixmap(dpi=DPI).save(hedef)
            satirlar.append({**{k: kayit[k] for k in ("kaynak", "kimlik", "baslik", "yazar", "tarih",
                                                       "dergi", "lisans", "sayfa_url")},
                             "pdf_sayfa": i, "local_path": str(hedef), "grup": "MA",
                             "figur_var": "", "not": ""})
    return satirlar


def main():
    CIKTI.mkdir(parents=True, exist_ok=True)
    (CIKTI / "pdf").mkdir(exist_ok=True)
    print("Zenodo aranıyor...")
    bulunan = zenodo_ara()
    print(f"  {len(bulunan)} kayıt")
    print("Internet Archive aranıyor...")
    ia = ia_ara()
    print(f"  {len(ia)} kayıt")
    bulunan += ia
    print("Der Islam 1910/1911 ciltleri aranıyor...")
    bulunan += cilt_bul()

    tablo = pd.DataFrame(bulunan).drop_duplicates(subset=["kaynak", "kimlik"]) if bulunan else pd.DataFrame(
        columns=["kaynak", "kimlik", "baslik", "yazar", "tarih", "dergi", "lisans", "sayfa_url", "pdf_url", "sorgu"])
    if tablo.empty:
        print("Aramada kayıt çıkmadı (internet/SSL?). Yalnızca pdf/ klasörüne elle bırakılanlar işlenecek.")
    tablo["ilgili"] = tablo["baslik"].astype(str).str.contains(ILGILI, case=False, regex=True)
    tablo["kahle"] = tablo["yazar"].astype(str).str.contains("kahle", case=False)
    tablo.to_csv(CIKTI / "kahle_bulunanlar.csv", index=False, encoding="utf-8-sig")
    print(f"\nBULUNANLAR (ilgili ve Kahle'ye ait olanlar; tüm liste kahle_bulunanlar.csv'de):")
    print(tablo[tablo["ilgili"] & tablo["kahle"]][["kaynak", "kimlik", "tarih", "dergi", "baslik"]]
          .to_string(max_colwidth=70))

    secilen = tablo[((tablo["ilgili"] & tablo["kahle"]) | (tablo["kaynak"] == "ia_cilt")) & (tablo["pdf_url"] != "")]
    satirlar = []
    for _, k in secilen.iterrows():
        onek = f"{k['kaynak']}_{re.sub(r'[^A-Za-z0-9_-]', '_', k['kimlik'])}"
        pdf_yol = CIKTI / "pdf" / f"{onek}.pdf"
        if not pdf_yol.exists():
            print(f"\nİndiriliyor: {k['baslik'][:70]}")
            print("  (cilt PDF'leri büyük olabilir, birkaç dakika sürebilir)")
            r = getir(k["pdf_url"])
            if not r:
                continue
            pdf_yol.write_bytes(r.content)
        if k["kaynak"] == "ia_cilt":
            secili = makale_sayfalari(pdf_yol)
            print(f"  {pdf_yol.name}: Kahle makalesi sayfaları {secili[:1]}..{secili[-1:]} ({len(secili)} sayfa)")
            if not secili:
                print("    makale bu ciltte bulunamadı (metin katmanı yok olabilir); cilt PDF'ine elle bakın")
                continue
            satirlar += sayfalari_kaydet(pdf_yol, onek, k, set(secili))
        else:
            satirlar += sayfalari_kaydet(pdf_yol, onek, k)
            print(f"  {pdf_yol.name}: sayfalar kaydedildi")

    # elle bırakılmış PDF'ler (yukarıda indirilenler dışında)
    islenen = {Path(r["local_path"]).name.rsplit("_s", 1)[0] for r in satirlar}
    for pdf_yol in sorted((CIKTI / "pdf").glob("*.pdf")):
        if pdf_yol.stem in islenen or pdf_yol.stem.startswith(("ia_cilt_", "zenodo_", "ia_")):
            continue                                   # betiğin kendi indirdikleri elle eklenmiş sayılmaz
        print(f"\nElle eklenen PDF: {pdf_yol.name}")
        k = {"kaynak": "elle", "kimlik": pdf_yol.stem, "baslik": pdf_yol.stem, "yazar": "Kahle, Paul",
             "tarih": "", "dergi": "", "lisans": "", "sayfa_url": ""}
        satirlar += sayfalari_kaydet(pdf_yol, pdf_yol.stem, k)

    if satirlar:
        pd.DataFrame(satirlar).to_csv(CIKTI / "kahle_metadata.csv", index=False, encoding="utf-8-sig")
    print(f"\n{len(secilen)} yayın, {len(satirlar)} sayfa. Klasör: {CIKTI.resolve()}")
    if len(secilen) == 0:
        print("Uygun PDF bulunamadı: 'kahle_bulunanlar.csv'yi buraya gönderin, elle bakalım.")


if __name__ == "__main__":
    main()
