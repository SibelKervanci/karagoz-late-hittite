# -*- coding: utf-8 -*-
"""
europeana_indir.py  —  Avrupa müzelerindeki Karagöz tasvirlerini Europeana üzerinden indirir
(Linden-Museum Stuttgart dahil; Europeana, Alman Dijital Kütüphanesi ve yüzlerce müzenin
verisini tek yerde toplar).

Spyder'da F5.
  MOD = "kesif" : aramaları yapar; kaç kayıt çıktığını, hangi müzelerden geldiğini ve örnek
                  kayıtları gösterir; hiçbir şey indirmez. ÖNCE BUNU çalıştırın.
  MOD = "indir" : görselleri indirir, metadata_kontrol.csv'ye EKLER (var olan satırlara dokunmaz;
                  aynı kayıt ikinci kez eklenmez). Berlin'den gelen kayıtlar Europeana'da da
                  olabilir; bu tekrarları sonra tekrar_bul.py ayıklar.

API anahtarı: "api2demo" Europeana'nın herkese açık deneme anahtarıdır. Sınıra takılırsanız
https://pro.europeana.eu/page/get-api adresinden ücretsiz kişisel anahtar alıp WSKEY'e yazın.
"""
import hashlib, json, re, time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

# ================================================================ AYARLAR
MOD = "kesif"                         # "kesif" ya da "indir"
WSKEY = "api2demo"
SORGULAR = [
    'Karagöz', 'Karagoz', 'Karagös', 'Hacivat', 'Hacivad', 'Hadschi Ewad',
    '"türkische Schattenspielfigur"', '"türkisches Schattenspiel"',
    '"Turkish shadow puppet"', '"Turkish shadow play"', '"théâtre d\'ombres turc"',
]
CIKTI = Path("kontrol_data")
CONTACT = "skervanci@gantep.edu.tr"
BEKLEME = 0.5
SAYFA = 100
# Süzgeç: "karagöz" aynı zamanda bir balık adı (Diplodus vulgaris); doğa tarihi kayıtları elenir
DISLA_SAGLAYICI = r"natural history|histoire naturelle|ciències naturals|naturkunde|museon|omniversum"
DISLA_BASLIK = r"linnaeus|diplodus|trachurus|sparidae|pisces"              # büyük/küçük harf fark etmez
TUR_ADI = r"^[A-Z][a-z]+ (?:\([A-Z][a-z]+\) )?[a-z]{3,} \(?[A-Z][A-Za-z.\-' &]+,? \d{4}\)?"  # "Cins tür Yazar, 1758"
TUTULACAK_TUR = {"IMAGE", "3D"}           # TEXT (kitap), VIDEO (film), SOUND elenir
# ================================================================

API = "https://api.europeana.eu/record/v2/search.json"
GRUPLAR = [   # GR önce: Yunan Karagiozis açıklamaları sık sık "Türk" kelimesi içerir
    ("GR", r"griech|greek|greece|grèce|karagio[sz]is|karaghiozis|athen"),
    ("KG", r"türk|turk|osman|ottoman|istanbul|ankara|bursa|karag[öo]z|karagös|hacivat|hacivad|ewad|ivaz"),
    ("MA", r"ägypt|aegypt|egypt|égypt|kairo|cairo|mamluk"),
    ("CN", r"china|chines|chinois|peking|beijing|sichuan|shaanxi"),
    ("IN", r"indien|indisch|india|inde\b|andhra|karnataka|kerala|tamil|thanjavur"),
    ("ME", r"syri|iran|persi|arab|tunes|tunis|libanon|algeri|marokk|maroc"),
    ("DIGER_GOLGE", r"indones|java|bali|malay|thai|siam|kambod|burma|myanmar|wayang|japan|ōsaka|osaka|korea"),
]

OTURUM = requests.Session()
OTURUM.headers["User-Agent"] = f"KaragozHittiteStudy/1.0 (academic research; {CONTACT})"


def getir(params=None, url=API, json_mu=True):
    for deneme in range(3):
        try:
            r = OTURUM.get(url, params=params, timeout=60)
            if r.status_code in (401, 403) and json_mu:
                print(f"  HTTP {r.status_code}: API anahtarı reddedildi. WSKEY'i kontrol edin.")
                return None
            if r.status_code in (429, 503):
                time.sleep((30, 120, 300)[deneme])
                continue
            r.raise_for_status()
            time.sleep(BEKLEME)
            return r.json() if json_mu else r.content
        except (requests.RequestException, ValueError) as e:
            print(f"  hata ({deneme + 1}/3): {str(e)[:120]}")
            time.sleep(5)
    return None


def ara(q):
    kayitlar, imlec, toplam = [], "*", None
    while imlec:
        js = getir({"wskey": WSKEY, "query": q, "media": "true", "rows": SAYFA, "cursor": imlec,
                    "profile": "rich"})
        if not js or not js.get("success", True):
            break
        toplam = js.get("totalResults", 0)
        kayitlar += js.get("items", [])
        imlec = js.get("nextCursor")
        if len(kayitlar) >= 2000:
            break
    return kayitlar, toplam


def ilk(x):
    if isinstance(x, list):
        return str(x[0]) if x else ""
    if isinstance(x, dict):
        for k in ("def", "en", "de", "tr", "fr"):
            if x.get(k):
                return ilk(x[k])
        return ilk(next(iter(x.values()), ""))
    return str(x or "")


def hepsi(x):
    if isinstance(x, list):
        return " ".join(map(str, x))
    if isinstance(x, dict):
        return " ".join(hepsi(v) for v in x.values())
    return str(x or "")


def grup_bul(metin):
    m = metin.lower()
    for g, rx in GRUPLAR:
        if re.search(rx, m):
            return g
    return "BELIRSIZ"


def kayit_yap(it, zaman):
    oid = it.get("id", "").strip("/").replace("/", "__")
    baslik = ilk(it.get("title"))
    aciklama = ilk(it.get("dcDescriptionLangAware") or it.get("dcDescription"))
    yer = hepsi(it.get("edmPlaceLabelLangAware") or it.get("edmPlaceLabel") or "")
    saglayici = ilk(it.get("dataProvider"))
    metin = " ".join([baslik, aciklama, yer, hepsi(it.get("dcCreator", "")), hepsi(it.get("edmConceptLabel", ""))])
    url = ilk(it.get("edmIsShownBy")) or ilk(it.get("edmPreview"))
    onizleme = ilk(it.get("edmPreview"))
    return {
        "kaynak": "europeana", "nesne_id": oid, "envanter_no": "",
        "object_title": baslik[:300], "nesne_turu": ilk(it.get("type")), "kultur": "", "donem": "",
        "tarih": ilk(it.get("year")), "tarih_bas": "", "tarih_son": "", "yer": yer[:200], "malzeme": "",
        "page_url": ilk(it.get("guid")), "image_url": url, "image_url_buyuk": url,
        "license_ok": True, "lisans": ilk(it.get("rights")), "credit": saglayici,
        "site": grup_bul(metin), "grup": grup_bul(metin), "sorgu_id": "europeana_karagoz",
        "indirme_tarihi": zaman, "local_path": "", "sha256": "", "orneklemde": True,
        "_aciklama": aciklama[:300], "_onizleme": onizleme,
    }


def main():
    tum = {}
    for q in SORGULAR:
        items, toplam = ara(q)
        yeni = 0
        for it in items:
            if it.get("id") and it["id"] not in tum:
                tum[it["id"]] = it
                yeni += 1
        print(f"  {q:38s} toplam {toplam}, görselli alınan {len(items)}, yeni {yeni}")
    print(f"Farklı kayıt: {len(tum)}")
    if not tum:
        return
    zaman = datetime.now().isoformat(timespec="seconds")
    kay = pd.DataFrame([kayit_yap(it, zaman) for it in tum.values()])
    elenen = (kay["credit"].str.contains(DISLA_SAGLAYICI, case=False, regex=True)
              | kay["object_title"].str.contains(DISLA_BASLIK, case=False, regex=True)
              | kay["object_title"].str.contains(TUR_ADI, case=True, regex=True)
              | ~kay["nesne_turu"].isin(TUTULACAK_TUR))
    print(f"Süzgeç: {elenen.sum()} kayıt elendi (doğa tarihi / tür adı / kitap-film), {(~elenen).sum()} kaldı")
    kay = kay[~elenen].reset_index(drop=True)

    if MOD == "kesif":
        print("\nMÜZELERE GÖRE:")
        print(kay["credit"].value_counts().head(25).to_string())
        print("\nGRUPLARA GÖRE:")
        print(kay["grup"].value_counts().to_string())
        print("\nLİSANSLARA GÖRE:")
        print(kay["lisans"].str.replace("http://", "").value_counts().head(10).to_string())
        print("\nKALAN TÜM KAYITLAR:")
        print(kay[["grup", "object_title", "credit", "tarih"]].to_string(max_colwidth=45))
        (CIKTI / "ham_kayit").mkdir(parents=True, exist_ok=True)
        kay.to_csv(CIKTI / "europeana_kesif.csv", index=False, encoding="utf-8-sig")
        print(f"\nTüm liste: {(CIKTI / 'europeana_kesif.csv').resolve()}")
        return

    meta_yol = CIKTI / "metadata_kontrol.csv"
    df = pd.read_csv(meta_yol, dtype=str, keep_default_na=False) if meta_yol.exists() else pd.DataFrame()
    var = set(df.loc[df["kaynak"] == "europeana", "nesne_id"]) if len(df) else set()
    yeni = []
    for n, (_, k) in enumerate(kay.iterrows(), 1):
        if k.nesne_id in var:
            continue
        k = k.to_dict()
        if k["image_url"]:
            hedef = CIKTI / k["grup"] / f"europeana_{k['nesne_id'][:80]}.jpg"
            veri = hedef.read_bytes() if hedef.exists() else None
            for u in ([] if veri else [k["image_url"], k["_onizleme"]]):
                if not u:
                    continue
                v = getir(url=u, json_mu=False)
                if v and (v[:2] == b"\xff\xd8" or v[:4] == b"\x89PNG"):
                    veri = v
                    if u != k["image_url"]:
                        k["image_url"] = k["image_url_buyuk"] = u
                        print(f"  yalnızca önizleme boyutu alınabildi: {k['page_url']}")
                    break
            if veri:
                hedef.parent.mkdir(parents=True, exist_ok=True)
                hedef.write_bytes(veri)
                k["local_path"], k["sha256"] = str(hedef), hashlib.sha256(veri).hexdigest()
            else:
                print(f"  görsel indirilemedi: {k['page_url']}")
        k.pop("_aciklama", None); k.pop("_onizleme", None)
        yeni.append(k)
        if n % 25 == 0:
            print(f"  {n}/{len(kay)}")
    if yeni:
        df = pd.concat([df, pd.DataFrame(yeni)], ignore_index=True)
        df.to_csv(meta_yol, index=False, encoding="utf-8")
    e = df[df["kaynak"] == "europeana"]
    print(f"\n{len(yeni)} yeni Europeana kaydı eklendi. Gruplara göre:")
    print(e.groupby("grup").agg(nesne=("nesne_id", "count"),
                                gorsel=("local_path", lambda x: (x != "").sum())).to_string())
    print("\nMüzelere göre (KG):")
    print(e[e.grup == "KG"]["credit"].value_counts().to_string())


if __name__ == "__main__":
    main()
