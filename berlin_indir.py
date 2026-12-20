# -*- coding: utf-8 -*-
"""
berlin_indir.py  —  Berlin Devlet Müzeleri (SMB) gölge oyunu figürlerini museum-digital
platformundan indirir: Etnoloji Müzesi (Karagöz) ve Avrupa Kültürleri Müzesi (Yunan Karagiozis).

Spyder'da F5.
  MOD = "kesif" : aramaları yapar, kaç sonuç çıktığını ve İLK nesnenin yapısını gösterir,
                  hiçbir görsel indirmez. ÖNCE BUNU çalıştırıp çıktıyı Claude'a yapıştırın.
  MOD = "indir" : nesne kayıtlarını ve görselleri indirir, metadata_kontrol.csv'ye EKLER
                  (var olan satırlara dokunmaz; aynı nesne ikinci kez eklenmez).

Görseller: kontrol_data/<grup>/smb_<nesne_id>.jpg
Ham kayıtlar: kontrol_data/ham_kayit/smb_<nesne_id>.json
Lisans: museum-digital'de her görselin hakları ayrı yazılır (çoğu CC BY-NC-SA); 'lisans' sütununa
kayıttaki metin aynen yazılır, yayın öncesi kontrol edilir.
"""
import hashlib, json, re, time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

# ================================================================ AYARLAR
MOD = "kesif"                         # "kesif" ya da "indir"
BASE = "https://smb.museum-digital.de"
SORGULAR = ["Karagöz", "Hacivat", "Karagiosis", "Karagiozis", "Schattenspielfigur Türkei",
            "Schattenspielfigur Griechenland", "Schattenspielfigur"]
CIKTI = Path("kontrol_data")
CONTACT = "skervanci@gantep.edu.tr"
BEKLEME = 0.7
SAYFA = 100
# ================================================================

# GR önce: Yunan Karagiozis açıklamaları "türkische Fremdherrschaft" gibi ifadeler içeriyor
GRUPLAR = [
    ("GR", r"griech|greek|greece|karagio[sz]is|athen"),
    ("KG", r"türk|turk|osman|ottoman|istanbul|ankara|bursa|karag[öo]z|hacivat"),
    ("MA", r"ägypt|aegypt|egypt|kairo|cairo|mamluk"),
    ("CN", r"china|chines|peking|beijing|shaanxi|sichuan"),
    ("IN", r"indien|indisch|india|andhra|karnataka|kerala"),
    ("ME", r"syrien|syri|iran|persi|arab|tunes|tunis|libanon|algeri|marokk"),
    ("DIGER_GOLGE", r"indones|java|bali|malay|thai|siam|kambod|burma|myanmar|wayang|japan|korea"),
    ("AVRUPA_ABD", r"deutschland|germany|frankreich|france|england|österreich|tschech|europa|usa"),
]

OTURUM = requests.Session()
OTURUM.headers["User-Agent"] = f"KaragozHittiteStudy/1.0 (academic research; {CONTACT})"


def getir(url, json_mu=True, **kw):
    for deneme in range(3):
        try:
            r = OTURUM.get(url, timeout=60, **kw)
            if r.status_code == 404:
                return None
            if r.status_code in (403, 429, 503):
                time.sleep((30, 120, 300)[deneme])
                continue
            r.raise_for_status()
            time.sleep(BEKLEME)
            return r.json() if json_mu else r.content
        except (requests.RequestException, ValueError) as e:
            print(f"  hata ({deneme + 1}/3): {str(e)[:120]}")
            time.sleep(5)
    return None


def kimlikleri_bul(js):
    """Arama yanıtından nesne kimliklerini çıkarır (alan adı ne olursa olsun)."""
    liste = js if isinstance(js, list) else next((v for v in js.values() if isinstance(v, list)), []) \
        if isinstance(js, dict) else []
    ids = []
    for o in liste:
        if isinstance(o, dict):
            for k in ("objekt_id", "object_id", "id", "objectId"):
                if str(o.get(k, "")).isdigit():
                    ids.append(str(o[k]))
                    break
        elif str(o).isdigit():
            ids.append(str(o))
    return ids


def ara(q):
    ids, offset, ilk = [], 0, None
    while True:
        js = getir(f"{BASE}/json/objects", params={"s": q, "limit": SAYFA, "offset": offset})
        if js is None:
            break
        if ilk is None:
            ilk = js
        yeni = [i for i in kimlikleri_bul(js) if i not in ids]
        ids += yeni
        if len(yeni) < SAYFA:
            break
        offset += SAYFA
    return ids, ilk


def dolas(o, yol=""):
    """JSON içindeki bütün (anahtar yolu, metin) çiftlerini döndürür."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from dolas(v, f"{yol}.{k}" if yol else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from dolas(v, f"{yol}[{i}]")
    elif isinstance(o, (str, int, float)):
        yield yol, str(o)


def gorselleri_bul(js):
    adaylar = []
    for yol, deger in dolas(js):
        if re.search(r"\.(jpe?g|png|tiff?)(\?|$)", deger, re.I) and "logo" not in deger.lower():
            adaylar.append((yol, deger if deger.startswith("http") else urljoin(BASE + "/", deger.lstrip("/"))))
    # önizleme/küçük boyutları sona at
    adaylar.sort(key=lambda a: bool(re.search(r"thumb|preview|_?klein|small|/200|/500", a[1], re.I)))
    return adaylar


GORSEL_IMZA = (b"\xff\xd8", b"\x89PNG", b"II*\x00", b"MM\x00*")


def gorsel_adaylari(js):
    """museum-digital görsel adresleri: önce büyük boyutlar, en son 200 px önizleme."""
    alt = js.get("md_subset", "smb")
    adaylar = []
    for g in sorted(js.get("object_images", []) or [], key=lambda g: (g.get("is_main") != "j", str(g.get("order")))):
        if g.get("type", "image") != "image":
            continue
        klasor = str(g.get("folder", "")).strip("/")
        onizleme = str(g.get("preview", ""))
        kok = re.sub(r"^\d+w_", "", onizleme)
        if klasor and kok:
            for on in ("", "1200w_", "800w_", "500w_"):
                adaylar.append(f"{BASE}/data/{alt}/{klasor}/{on}{kok}")
        if str(g.get("filename_loc", "")).startswith("http"):
            adaylar.append(g["filename_loc"])
        if klasor and onizleme:
            adaylar.append(f"{BASE}/data/{alt}/{klasor}/{onizleme}")
        break                                            # yalnızca ana görsel
    return adaylar


def gorsel_indir(js):
    for url in gorsel_adaylari(js):
        try:
            r = OTURUM.get(url, timeout=60, allow_redirects=True)
            time.sleep(BEKLEME)
        except requests.RequestException:
            continue
        if r.status_code == 200 and r.content[:4].startswith(GORSEL_IMZA) and len(r.content) > 5000:
            return url, r.content
    return "", None


def uretim_yeri(js):
    yerler, zaman = [], ""
    for e in js.get("object_events", []) or []:
        ad = (e.get("place") or {}).get("place_name", "")
        if ad:
            yerler.append(ad)
        if e.get("event_type_name") == "Hergestellt" and (e.get("time") or {}).get("time_name"):
            zaman = e["time"]["time_name"]
    return "; ".join(dict.fromkeys(yerler)), zaman


def alan(js, *anahtarlar):
    for yol, deger in dolas(js):
        son = yol.split(".")[-1].split("[")[0].lower()
        if son in anahtarlar and deger.strip():
            return deger.strip()
    return ""


def grup_bul(metin):
    m = metin.lower()
    for g, rx in GRUPLAR:
        if re.search(rx, m):
            return g
    return "BELIRSIZ"


def main():
    (CIKTI / "ham_kayit").mkdir(parents=True, exist_ok=True)
    tum_ids, ornek = [], None
    for q in SORGULAR:
        ids, ilk = ara(q)
        print(f"  '{q}': {len(ids)} nesne")
        tum_ids += [i for i in ids if i not in tum_ids]
        if ornek is None and ids:
            ornek = ilk
    print(f"Toplam farklı nesne: {len(tum_ids)}")
    if not tum_ids:
        print("Hiç nesne çıkmadı. Tarayıcıda şunu açıp ilk satırları buraya yapıştırın:")
        print(f"  {BASE}/json/objects?s=Karagöz")
        return

    if MOD == "kesif":
        print("\nARAMA YANITININ İLK KISMI:")
        print(json.dumps(ornek, ensure_ascii=False)[:800])
        js = getir(f"{BASE}/json/object/{tum_ids[0]}")
        print(f"\nİLK NESNE ({BASE}/object/{tum_ids[0]}) ALANLARI:")
        for yol, deger in list(dolas(js or {}))[:60]:
            print(f"  {yol[:60]:60s} {deger[:80]}")
        print("\nGÖRSEL DENEMESİ:")
        for u in gorsel_adaylari(js or {}):
            print(f"  aday: {u}")
        url, veri = gorsel_indir(js or {})
        print(f"  -> indirilebilen: {url or 'YOK'}  ({len(veri) // 1024 if veri else 0} KB)")
        return

    meta_yol = CIKTI / "metadata_kontrol.csv"
    df = pd.read_csv(meta_yol, dtype=str, keep_default_na=False) if meta_yol.exists() else pd.DataFrame()
    var = set(df.loc[df.get("kaynak", pd.Series(dtype=str)) == "smb", "nesne_id"]) if len(df) else set()
    zaman = datetime.now().isoformat(timespec="seconds")
    yeni_satirlar = []
    for n, oid in enumerate(tum_ids, 1):
        if oid in var:
            continue
        ham = CIKTI / "ham_kayit" / f"smb_{oid}.json"
        js = json.loads(ham.read_text(encoding="utf-8")) if ham.exists() else getir(f"{BASE}/json/object/{oid}")
        if not js:
            continue
        ham.write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")
        metin = " ".join(d for _, d in dolas(js))
        baslik = alan(js, "object_name", "objektname", "name", "title")
        yer, zaman_adi = uretim_yeri(js)
        grup = grup_bul(yer) if grup_bul(yer) != "BELIRSIZ" else grup_bul(baslik + " " + metin)
        hedef = None
        url, veri = "", None
        lisans = alan(js, "rights")
        sahip = alan(js, "owner") or alan(js, "institution_name")
        kayit = {
            "kaynak": "smb", "nesne_id": oid, "envanter_no": alan(js, "inventory_number", "inventarnummer",
                                                                 "object_inventory_number", "inventory"),
            "object_title": baslik, "nesne_turu": "Schattenspielfigur", "kultur": "", "donem": "",
            "tarih": zaman_adi, "tarih_bas": alan(js, "time_start"), "tarih_son": alan(js, "time_end"),
            "yer": yer, "malzeme": alan(js, "object_material_technique"),
            "page_url": f"{BASE}/object/{oid}", "image_url": "", "image_url_buyuk": "",
            "license_ok": True, "lisans": lisans or "museum-digital: hak bilgisi kayıtta - kontrol edin",
            "credit": f"{sahip}; foto: {alan(js, 'creator')}",
            "site": grup, "grup": grup, "sorgu_id": "smb_golge", "indirme_tarihi": zaman,
            "local_path": "", "sha256": "", "orneklemde": True,
        }
        hedef = CIKTI / grup / f"smb_{oid}.jpg"
        if hedef.exists():
            veri = hedef.read_bytes()
        else:
            url, veri = gorsel_indir(js)
        if veri:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_bytes(veri)
            kayit.update({"local_path": str(hedef), "sha256": hashlib.sha256(veri).hexdigest(),
                          "image_url": url, "image_url_buyuk": url})
        else:
            print(f"  görsel yok/indirilemedi: {BASE}/object/{oid}")
        yeni_satirlar.append(kayit)
        if n % 25 == 0:
            print(f"  {n}/{len(tum_ids)}")

    if yeni_satirlar:
        df = pd.concat([df, pd.DataFrame(yeni_satirlar)], ignore_index=True)
        df.to_csv(meta_yol, index=False, encoding="utf-8")
    smb = df[df["kaynak"] == "smb"]
    print(f"\n{len(yeni_satirlar)} yeni SMB kaydı eklendi. SMB kayıtları:")
    print(smb[["nesne_id", "grup", "yer", "object_title"]].to_string(max_colwidth=50))
    print("\nGruplara göre:")
    print(smb.groupby("grup").agg(nesne=("nesne_id", "count"),
                                  gorsel=("local_path", lambda x: (x != "").sum())).to_string())


if __name__ == "__main__":
    main()
