#!/usr/bin/env python3
"""
hittitemonuments.com görsel + metadata indirici (akademik, ticari olmayan kullanım için).

Sitenin API'si yoktur; statik HTML sayfalarından oluşur:
  ana sayfa  ->  /<yer>/            (ör. /arslantepe/)
  yer sayfası ->  /<yer>/<eser>.htm  (detay sayfası, büyük görsel + açıklama + kaynaklar)
              ->  /<yer>/<görsel>.jpg (bazı küçük görseller doğrudan jpg'ye bağlanır)

Lisans (site altbilgisi): Bilgin ve ekibinin (Bilgin, Anıl, Süer, Yazıcı, Akpınar)
çektiği fotoğraflar, siteye atıf yapılarak ticari olmayan ve akademik amaçlarla
kullanılabilir. Orthmann, Delaporte, Louvre vb. kaynaklı görseller bu izne GİRMEZ;
betik bunları 'license_ok=False' olarak işaretler.

Kurulum:  pip install requests beautifulsoup4
Kullanım:
  python hm_scraper.py --sites arslantepe karkamis zincirli sakcagozu tellahmar ivriz
  python hm_scraper.py --all                # tüm yerler (uzun sürer)
  python hm_scraper.py --sites arslantepe --dry-run   # indirmeden sadece listele
"""
import argparse
import csv
import hashlib
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib import robotparser

import requests
from bs4 import BeautifulSoup

BASE = "https://hittitemonuments.com/"
CONTACT = "name.surname@university.edu.tr"   # <-- kendi e-postanızı yazın
HEADERS = {"User-Agent": f"AcademicResearchBot/1.0 (non-commercial; contact: {CONTACT})"}
LICENSED = re.compile(r"\b(Bilgin|An[iıý]l|S[uü]er|Yaz[iıý]c[iıý]|Akp[iıý]nar)\b", re.I)
IMG_EXT = (".jpg", ".jpeg", ".png", ".gif")
FIELDS = ["site", "page_url", "object_title", "image_url", "local_path", "credit",
          "license_ok", "orthmann_ref", "hawkins_ref", "location_text",
          "description", "image_sources", "sha256"]


# ---------------------------------------------------------------- HTTP
class Fetcher:
    def __init__(self, delay):
        self.delay = delay
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.rp = robotparser.RobotFileParser(urljoin(BASE, "robots.txt"))
        try:
            self.rp.read()
        except Exception:
            self.rp = None  # robots.txt okunamazsa varsayılan: izinli, ama yavaş git

    def allowed(self, url):
        return self.rp is None or self.rp.can_fetch(HEADERS["User-Agent"], url)

    def get(self, url, binary=False):
        if not self.allowed(url):
            print(f"  robots.txt engelliyor: {url}")
            return None
        for attempt in range(3):
            try:
                r = self.s.get(url, timeout=30)
                time.sleep(self.delay)
                if r.status_code == 200:
                    if binary:
                        return r.content
                    enc = (r.apparent_encoding or "utf-8").lower()
                    # Site Türkçe Windows-1254 kullanıyor; Batı Avrupa olarak algılanırsa düzelt
                    r.encoding = "windows-1254" if enc in ("windows-1252", "iso-8859-1",
                                                           "iso-8859-9", "ascii") else enc
                    return r.text
                if r.status_code == 404:
                    return None
            except requests.RequestException as e:
                print(f"  hata ({attempt + 1}/3): {e}")
                time.sleep(self.delay * 3)
        return None


# ---------------------------------------------------------------- PARSE
def same_site(url):
    return urlparse(url).netloc.replace("www.", "") == urlparse(BASE).netloc


def parse_index(html):
    """Ana sayfadaki yer klasörlerini döndürür: {'arslantepe': 'https://.../arslantepe/'}"""
    soup = BeautifulSoup(html, "html.parser")
    sites = {}
    for a in soup.find_all("a", href=True):
        url = urljoin(BASE, a["href"])
        path = urlparse(url).path.strip("/")
        if same_site(url) and path and "/" not in path and "." not in path:
            sites[path] = urljoin(BASE, path + "/")
    return sites


def parse_site_page(html, site_url):
    """Yer sayfasından detay sayfalarını ve doğrudan jpg bağlantılarını çıkarır."""
    soup = BeautifulSoup(html, "html.parser")
    detail_pages, direct_imgs = {}, {}
    for a in soup.find_all("a", href=True):
        url = urljoin(site_url, a["href"])
        if not same_site(url) or not url.startswith(site_url):
            continue
        low = url.lower()
        label = a.get_text(" ", strip=True)
        img = a.find("img")
        if img is not None:
            label = img.get("title") or img.get("alt") or label
        if low.endswith(".htm") and not low.endswith("-t.htm") and "index" not in low:
            detail_pages.setdefault(url, label)
        elif low.endswith(IMG_EXT):
            direct_imgs.setdefault(url, label)
    return detail_pages, direct_imgs


def _section_after(text, heading):
    m = re.search(heading + r"\s*:?\s*(.+?)(?:\n\s*\n|Literature:|Image sources:|$)", text, re.S | re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def parse_detail_page(html, page_url):
    """Detay sayfasından başlık, açıklama, kaynaklar ve görselleri çıkarır."""
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n")

    title_tag = soup.find(["b", "strong", "h1", "h2"],
                          string=lambda s: s and s.strip() and s.strip().upper() not in ("HOME",))
    title = title_tag.get_text(strip=True) if title_tag else ""

    # İlk uzun paragraf = açıklama
    desc = ""
    for chunk in re.split(r"\n\s*\n", text):
        c = re.sub(r"\s+", " ", chunk).strip()
        if len(c) > 120 and not c.startswith(("Literature", "Image sources")):
            desc = c
            break

    lit = _section_after(text, "Literature")
    orthmann = re.search(r"Orthmann[^()\n]*?\(([^)]+)\)", lit)
    hawkins = re.search(r"Hawkins[^()\n]*?\(([A-ZÇĞİÖŞÜ][^)]+)\)", lit)
    location = re.search(r"(currently (?:in|at|displayed)[^.]+|is (?:now )?in the [^.]+Museum[^.]*)", desc)

    images = {}
    for a in soup.find_all("a", href=True):
        url = urljoin(page_url, a["href"])
        if same_site(url) and url.lower().endswith(IMG_EXT):
            img = a.find("img")
            credit = (img.get("title") or img.get("alt")) if img else a.get_text(" ", strip=True)
            images.setdefault(url, credit or "")
    # Bağlantısız gömülü büyük görseller
    for img in soup.find_all("img", src=True):
        url = urljoin(page_url, img["src"])
        if same_site(url) and url.lower().endswith(IMG_EXT) and url.startswith(page_url.rsplit("/", 1)[0]):
            images.setdefault(url, img.get("title") or img.get("alt") or "")

    return {
        "object_title": title,
        "description": desc,
        "orthmann_ref": orthmann.group(1).strip() if orthmann else "",
        "hawkins_ref": hawkins.group(1).strip() if hawkins else "",
        "location_text": location.group(1).strip() if location else "",
        "image_sources": _section_after(text, "Image sources"),
        "images": images,
    }


# ---------------------------------------------------------------- MAIN
def license_ok(credit, sources):
    probe = credit if credit else sources
    return bool(LICENSED.search(probe or ""))


def save_image(f, url, out_dir, site):
    dest = out_dir / site / Path(urlparse(url).path).name
    if dest.exists():
        return dest, hashlib.sha256(dest.read_bytes()).hexdigest()
    data = f.get(url, binary=True)
    if not data:
        return None, ""
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest, hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sites", nargs="+", help="klasör adları, ör. arslantepe karkamis")
    g.add_argument("--all", action="store_true")
    ap.add_argument("--out", default="hm_data")
    ap.add_argument("--delay", type=float, default=2.0, help="istekler arası saniye (>=1 önerilir)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--licensed-only", action="store_true",
                    help="yalnızca Bilgin ve ekibine ait fotoğrafları indir")
    args = ap.parse_args()

    f = Fetcher(max(args.delay, 1.0))
    out = Path(args.out)
    out.mkdir(exist_ok=True)

    index_html = f.get(BASE)
    if not index_html:
        sys.exit("Ana sayfa alınamadı.")
    all_sites = parse_index(index_html)
    sites = all_sites if args.all else {s: all_sites.get(s, urljoin(BASE, s + "/")) for s in args.sites}
    print(f"{len(sites)} yer işlenecek.")

    csv_path = out / "metadata.csv"
    done = set()
    if csv_path.exists():
        with open(csv_path, encoding="utf-8") as fh:
            done = {r["image_url"] for r in csv.DictReader(fh)}
    new_file = not csv_path.exists()

    with open(csv_path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            w.writeheader()

        for site, site_url in sites.items():
            print(f"\n== {site}")
            html = f.get(site_url)
            if not html:
                print("  sayfa yok, atlanıyor")
                continue
            details, direct = parse_site_page(html, site_url)
            print(f"  {len(details)} detay sayfası, {len(direct)} doğrudan görsel")

            records = []
            for page_url in details:
                dhtml = f.get(page_url)
                if not dhtml:
                    continue
                d = parse_detail_page(dhtml, page_url)
                for img_url, credit in d["images"].items():
                    records.append(dict(site=site, page_url=page_url, image_url=img_url, credit=credit,
                                        **{k: v for k, v in d.items() if k != "images"}))
            for img_url, label in direct.items():
                records.append(dict(site=site, page_url=site_url, image_url=img_url, credit=label,
                                    object_title="", description="", orthmann_ref="",
                                    hawkins_ref="", location_text="", image_sources=""))

            for r in records:
                if r["image_url"] in done:
                    continue
                r["license_ok"] = license_ok(r["credit"], r["image_sources"])
                r["local_path"], r["sha256"] = "", ""
                if not args.dry_run and (r["license_ok"] or not args.licensed_only):
                    p, h = save_image(f, r["image_url"], out, site)
                    r["local_path"], r["sha256"] = (str(p) if p else ""), h
                w.writerow({k: r.get(k, "") for k in FIELDS})
                fh.flush()
                done.add(r["image_url"])
                flag = "OK " if r["license_ok"] else "İZİN?"
                print(f"  [{flag}] {Path(urlparse(r['image_url']).path).name}  {r['credit'][:50]}"
                      f"  {('Orthmann ' + r['orthmann_ref']) if r['orthmann_ref'] else ''}")

    print(f"\nBitti. Metadata: {csv_path}")


if __name__ == "__main__":
    main()
