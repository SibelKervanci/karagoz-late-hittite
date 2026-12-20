# -*- coding: utf-8 -*-
"""
vam_yeniden_grupla.py  —  V&A kayıtlarını tam nesne kaydındaki yapım yerine göre yeniden gruplar.

Sorun: V&A arama sonucunda yer (_primaryPlace) çoğu zaman boş geldiği için kontrol_indir.py
yüzlerce figürü 'DIGER_GOLGE'ye attı. Bu betik her V&A nesnesinin TAM kaydını
(placesOfOrigin, başlık, açıklama, kategori) indirir, grubu yeniden belirler ve
görseli doğru grup klasörüne TAŞIR (silmez). metadata_kontrol.csv güncellenir;
eskisi metadata_kontrol_yedek.csv olarak saklanır.

Yer bulunamayanlar 'BELIRSIZ' grubuna gider (elle bakılır).
Spyder'da F5. Tam kayıtlar ham_kayit/vamtam_*.json olarak önbelleğe alınır;
yarıda kalırsa tekrar çalıştırın, kaldığı yerden devam eder.
"""
import json, re, shutil, time
from collections import Counter
from pathlib import Path

import pandas as pd
import requests

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

# ================================================================ AYARLAR
CIKTI = Path("kontrol_data")
CONTACT = "skervanci@gantep.edu.tr"
BEKLEME = 0.5
# ================================================================

GRUPLAR = [
    ("KG", r"turk|ottoman|osmanl|istanbul|karag[oö]z|hacivat|hacivad"),
    ("GR", r"greek|greece|karagiozis|karaghiozis|athens|yunan"),
    ("MA", r"egypt|mamluk|cairo"),
    ("CN", r"china|chinese|qing|beijing|peking|shaanxi|sichuan|hebei|shanxi|gansu|canton|guangdong|hong kong|taiwan"),
    ("IN", r"india|indian|andhra|karnataka|kerala|tamil|orissa|odisha|maharashtra|rajasthan|tholu|togalu"),
    ("ME", r"syria|syrian|damascus|aleppo|iran|persia|persian|lebanon|tunisia|tunis|algeria|morocco|arab"),
    ("DIGER_GOLGE", r"indonesia|java|bali|lombok|malay|kelantan|thai|siam|cambodia|khmer|burma|myanmar|"
                    r"mandalay|wayang|wajang|nang|japan|korea"),
    # Avrupa/ABD yapımı (oyuncak tiyatro, kabare gölge oyunu vb.): çalışmanın gruplarından hiçbiri değil
    ("AVRUPA_ABD", r"britain|united kingdom|england|scotland|wales|london|edinburgh|cardiff|lincolnshire|"
                   r"marlborough|germany|german|czech|prague|romania|poland|italy|hungary|france|french|"
                   r"austria|vienna|netherlands|belgium|spain|russia|europe|united states|america"),
]

# Yer hiç yazılmamışsa V&A envanter numarasının ön eki bölümü gösterir (TAHMİN; taramada doğrulanır)
ENVANTER_TAHMIN = [
    (r"^(IS|IM)\.", "IN_tahmini"),      # Güney ve Güneydoğu Asya bölümü
    (r"^FE\.", "CN_tahmini"),           # Uzak Doğu bölümü (Japon/Kore de olabilir)
    (r"^S\.", "AVRUPA_ABD_tahmini"),    # Tiyatro ve Performans bölümü (çoğu İngiliz)
]

OTURUM = requests.Session()
OTURUM.headers["User-Agent"] = f"KaragozHittiteStudy/1.0 (academic research; {CONTACT})"


def tam_kayit(sn):
    yol = CIKTI / "ham_kayit" / f"vamtam_{sn}.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    for url in (f"https://api.vam.ac.uk/v2/museumobject/{sn}", f"https://api.vam.ac.uk/v2/object/{sn}"):
        for deneme in range(3):
            try:
                r = OTURUM.get(url, timeout=60)
                if r.status_code == 404:
                    break
                if r.status_code in (403, 429, 503):
                    time.sleep((30, 120, 300)[deneme])
                    continue
                r.raise_for_status()
                js = r.json()
                yol.write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")
                time.sleep(BEKLEME)
                return js
            except requests.RequestException as e:
                print(f"  {sn}: hata ({deneme + 1}/3) {e}")
                time.sleep(5)
    return {}


def metin_ve_yer(js):
    k = js.get("record", js) or {}
    yerler = [p.get("place", {}).get("text", "") for p in k.get("placesOfOrigin", []) or []]
    parcalar = yerler + [t.get("title", "") for t in k.get("titles", []) or []]
    parcalar += [k.get("briefDescription", ""), k.get("summaryDescription", ""), k.get("objectType", ""),
                 k.get("physicalDescription", "")[:500] if k.get("physicalDescription") else ""]
    parcalar += [c.get("text", "") for c in k.get("categories", []) or []]
    parcalar += [s.get("text", "") for s in k.get("styles", []) or []]
    return " ".join(filter(None, parcalar)), "; ".join(filter(None, yerler))


def grup_bul(yer, metin, envanter=""):
    # önce yapım yerine bak (en güvenilir), bulamazsan bütün metne, en son envanter ön ekine
    for kaynak in (yer, metin):
        m = kaynak.lower()
        for grup, rx in GRUPLAR:
            if re.search(rx, m):
                return grup
    for rx, grup in ENVANTER_TAHMIN:
        if re.search(rx, envanter.strip(), re.I):
            return grup
    return "BELIRSIZ"


def main():
    meta_yol = CIKTI / "metadata_kontrol.csv"
    df = pd.read_csv(meta_yol, dtype=str, keep_default_na=False)
    yedek = CIKTI / "metadata_kontrol_yedek.csv"
    if not yedek.exists():
        shutil.copy(meta_yol, yedek)
    vam = df.index[df["kaynak"] == "vam"]
    print(f"{len(vam)} V&A kaydı yeniden gruplanacak")
    if "yer_tam" not in df:
        df["yer_tam"] = ""
    gecis = Counter()
    for n, i in enumerate(vam, 1):
        sn = df.at[i, "nesne_id"]
        metin, yer = metin_ve_yer(tam_kayit(sn))
        yer = yer or df.at[i, "yer"]
        yeni = grup_bul(yer, metin + " " + df.at[i, "object_title"], df.at[i, "envanter_no"])
        eski = df.at[i, "grup"]
        df.at[i, "yer_tam"] = yer
        if yeni != eski:
            yol = df.at[i, "local_path"]
            if yol:
                p = Path(yol.replace("\\", "/"))
                hedef = CIKTI / yeni / p.name
                if p.exists():
                    hedef.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), str(hedef))
                if hedef.exists():
                    df.at[i, "local_path"] = str(hedef)
            df.at[i, "grup"] = df.at[i, "site"] = yeni
        gecis[(eski, yeni)] += 1
        if n % 100 == 0:
            print(f"  {n}/{len(vam)}")
            df.to_csv(meta_yol, index=False, encoding="utf-8")
    df.to_csv(meta_yol, index=False, encoding="utf-8")

    print("\nESKİ -> YENİ GRUP:")
    for (e, y), c in sorted(gecis.items(), key=lambda x: -x[1]):
        print(f"  {e:12s} -> {y:12s} {c}")
    print("\nTÜM GRUPLAR (bütün kaynaklar):")
    print(df.groupby("grup").agg(nesne=("nesne_id", "count"),
                                 gorsel=("local_path", lambda x: (x != "").sum())).to_string())
    bel = df[(df["kaynak"] == "vam") & (df["grup"] == "BELIRSIZ")]
    print(f"\nBELIRSIZ kalan: {len(bel)}; en sık yerler ve envanter ön ekleri:")
    print(bel["envanter_no"].str.extract(r"^([A-Z]+)\.", expand=False).fillna("(yok)").value_counts().head(10).to_string())
    print(bel["yer_tam"].replace("", "(boş)").value_counts().head(25).to_string())


if __name__ == "__main__":
    main()
