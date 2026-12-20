#!/usr/bin/env python3
"""
hm_data/metadata.csv içinde satırı olup indirilmemiş (local_path boş) görselleri indirir
ve CSV'yi günceller. hm_scraper.py --licensed-only ile çalıştırıldıktan sonra kullanılır.

Ayrıca 'license_ok' sütununu yeniden değerlendirir:
  - başlıkta (credit) Bilgin ekibinden bir ad varsa              -> True
  - başlıkta ad yok ama sayfanın "Image sources" kısmı
    yalnızca Bilgin ekibini sayıyorsa                             -> True
  - aksi halde                                                    -> False
ve 'license_check' sütununa "kontrol" yazar (başlıkta fotoğrafçı adı yoksa).

Kullanım:
  python eksikleri_indir.py                 # hm_data/metadata.csv
  python eksikleri_indir.py --dry-run       # sadece sayıları göster
"""
import argparse
import hashlib
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests

CONTACT = "name.surname@university.edu.tr"   # <-- kendi e-postanız
HEADERS = {"User-Agent": f"AcademicResearchBot/1.0 (non-commercial; contact: {CONTACT})"}
TEAM = re.compile(r"(Bilgin|An[ıiý]l|S[üu]er|Yaz[ıiý]c[ıiý]|Akp[ıiý]nar)", re.I)
TEXT_COLS = ["object_title", "credit", "description", "image_sources", "location_text"]


def fix_turkish(s):
    """Site Windows-1254 kullanıyor; 1252 olarak okunan metni düzeltir (Anýl -> Anıl, Kulakoðlu -> Kulakoğlu)."""
    s = str(s or "")
    if not re.search(r"[ýðþÝÐÞ]", s):
        return s
    try:
        return s.encode("cp1252").decode("cp1254")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
# Başka kaynak göstergeleri: bilinen yazar/kurum adları ya da başlıkta tek başına bir yıl
OTHER = re.compile(r"(Orthmann|Delaporte|Hawkins|Louvre|Mora|Museum|Müze|Woolley|Hogarth|"
                   r"Luschan|Gonnet|Bossert|Garstang|RMN|British|Berlin|Google|\b1[89]\d\d\b|\b20\d\d\b)",
                   re.I)


def reassess(credit, sources):
    """(license_ok, license_check) döndürür."""
    credit, sources = str(credit or ""), str(sources or "")
    if TEAM.search(credit):
        return True, ""                      # başlıkta ekip üyesi var
    if OTHER.search(credit):
        return False, ""                     # başlıkta başka bir kaynak var
    # Başlıkta fotoğrafçı yok -> sayfanın kaynak listesine bak, elle kontrol işaretle
    names = re.sub(r"\b\d{4}\b|[,.;]", " ", sources)
    only_team = bool(TEAM.search(names)) and not OTHER.search(names)
    return only_team, "kontrol"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="hm_data/metadata.csv")
    ap.add_argument("--out", default="hm_data")
    ap.add_argument("--delay", type=float, default=2.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    csv_path = Path(a.csv)
    df = pd.read_csv(csv_path, dtype=str).fillna("")
    for c in TEXT_COLS:
        if c in df.columns:
            df[c] = df[c].map(fix_turkish)
    lic =df.apply(lambda r: reassess(r["credit"], r["image_sources"]), axis=1)
    df["license_ok"] = [x[0] for x in lic]
    df["license_check"] = [x[1] for x in lic]

    missing = df.index[df["local_path"].str.len() == 0].tolist()
    print(f"Toplam satır: {len(df)} | indirilmemiş: {len(missing)}")
    print(f"İzinli (yeniden değerlendirme): {df['license_ok'].sum()} | "
          f"'kontrol' işaretli: {(df['license_check'] == 'kontrol').sum()}")
    if a.dry_run:
        return

    backup = csv_path.with_name(f"metadata_yedek_{datetime.now():%Y%m%d_%H%M}.csv")
    shutil.copy(csv_path, backup)
    print(f"Yedek: {backup}")

    s = requests.Session()
    s.headers.update(HEADERS)
    out = Path(a.out)
    for n, i in enumerate(missing, 1):
        r = df.loc[i]
        url = r["image_url"]
        dest = out / r["site"] / Path(urlparse(url).path).name
        try:
            if not dest.exists():
                resp = s.get(url, timeout=30)
                time.sleep(max(a.delay, 1.0))
                if resp.status_code != 200:
                    print(f"  [{resp.status_code}] {url}")
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(resp.content)
            df.at[i, "local_path"] = str(dest)
            df.at[i, "sha256"] = hashlib.sha256(dest.read_bytes()).hexdigest()
            print(f"  ({n}/{len(missing)}) {r['site']}/{dest.name}")
        except requests.RequestException as e:
            print(f"  hata: {url} -> {e}")
        if n % 25 == 0:
            df.to_csv(csv_path, index=False, encoding="utf-8")   # ara kayıt

    df.to_csv(csv_path, index=False, encoding="utf-8")
    print(f"\nBitti. Güncellenen: {csv_path}")


if __name__ == "__main__":
    main()
