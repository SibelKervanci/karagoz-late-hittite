#!/usr/bin/env python3
"""
Kontrol grupları için Met ve Rijksmuseum'dan görsel + metadata indirici.

İki aşamalı çalışır:
  1) KEŞİF   : her sorgunun kaç sonuç verdiğini gösterir, hiçbir şey indirmez.
               Örneklem çerçevesini sabitlemeden önce sorguları gözden geçirmek için.
  2) İNDİRME : sorguların sonuçlarını indirir, metadata'yı ve sorgu kaydını yazar.

Spyder'da F5 ile çalışır: aşağıdaki AYARLAR bölümünden MOD'u seçin.
Kurulum: pip install requests pandas

Çıktılar (kontrol_data/ altında):
  <grup>/<kaynak>_<nesne_id>.jpg        görseller
  metadata_kontrol.csv                  görsel başına bir satır (hm_data/metadata.csv ile uyumlu sütunlar + ekler)
  sorgu_kaydi.json                      çalıştırılan sorgular, tarih ve sonuç sayıları (örneklem çerçevesinin kanıtı)
  ham_kayit/<kaynak>_<nesne_id>.json    müzenin döndürdüğü ham kayıt (sonradan tekrar ayrıştırmak için)

Grup kısaltmaları (makaledeki Tablo 1 ile aynı):
  EG Mısır kabartmaları, NA Yeni Asur kabartmaları,
  CN Çin, MA Mısır/Memlük, IN Hindistan, ME Orta Doğu, GR Yunan Karagiozis gölge figürleri,
  KG Karagöz, DIGER_GOLGE eşleşmeyen gölge figürleri (elle atanacak)

UYARI: metadata_kontrol.csv'yi pandas ile okurken keep_default_na=False kullanın;
aksi halde "NA" (Yeni Asur) grup kodu boş değer olarak okunur.
"""
import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

# Kurum ağı ya da antivirüs HTTPS trafiğini denetliyorsa Python'un sertifika listesi yetmez
# ("CERTIFICATE_VERIFY_FAILED ... self-signed certificate in certificate chain").
# truststore kuruluysa Windows'un kendi sertifika deposu kullanılır: pip install truststore
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

# ============================== AYARLAR ==============================
MOD = "indir"                 # "kesif" (yalnızca say) ya da "indir"
GRUPLAR = None                # None = hepsi; ör. ["EG", "NA"] yalnızca bu sorgular
EN_FAZLA = None               # sorgu başına en fazla nesne (deneme için ör. 20); None = sınırsız
YALNIZ_ACIK_ERISIM = True     # True: yalnızca kamu malı / açık lisanslı görselleri indir
GORSEL_BOYUTU = "kucuk"       # "kucuk": tarama için web boyutu; "buyuk": tam çözünürlük (siluet aşaması)
TOHUM = 2026                  # rastgele tarama sırası için sabit tohum (protokolde raporlanır)
# "orneklem" tanımlı sorgularda kayıtlar sabit tohumla rastgele sıraya konur (tarama_sirasi) ve
# sıradaki ilk "orneklem" kaydın görseli indirilir. Tarama bu sırayla, siluet kümesinde 150 uygun
# figüre ulaşılana kadar sürer. Yetmezse "orneklem" sayısını artırıp betiği yeniden çalıştırın:
# sıra değişmez, yalnızca sıradaki yeni kayıtların görselleri iner.
CIKTI = Path("kontrol_data")
CONTACT = "name.surname@gantep.edu.tr"   # <-- kendi e-postanız
BEKLEME_MET = 1.0             # Met istekleri arası saniye (Met hızlı istekleri geçici olarak engelliyor)
BEKLEME_RIJKS = 0.3           # Rijksmuseum istekleri arası saniye
BEKLEME_VAM = 0.5             # V&A istekleri arası saniye
# ====================================================================

HEADERS = {"User-Agent": f"AcademicResearchBot/1.0 (non-commercial; contact: {CONTACT})"}
MET = "https://collectionapi.metmuseum.org/public/collection/v1"
RIJKS_SEARCH = "https://data.rijksmuseum.nl/search/collection"
RIJKS_DATA = "https://data.rijksmuseum.nl"
VAM_ARAMA = "https://api.vam.ac.uk/v2/objects/search"

# Sorgular. "grup": "otomatik" olanlar, nesnenin kültür/yer bilgisine göre bir gruba atanır.
# Keşif çıktısına bakarak bu listeyi daraltıp genişletebilirsiniz; son hali makalede raporlanır.
SORGULAR = [
    {"id": "met_eg_relief", "kaynak": "met", "grup": "EG",
     "bolum": "Egyptian Art", "q": "relief", "filtre": r"relief|stela|stele", "orneklem": 1200},
    {"id": "met_na_relief", "kaynak": "met", "grup": "NA",
     "bolum": ["Ancient West Asian Art", "Ancient Near Eastern Art"], "q": "relief", "filtre": r"assyrian"},
    {"id": "met_golge", "kaynak": "met", "grup": "otomatik",
     "bolum": None, "q": "shadow puppet", "filtre": None},
    {"id": "met_karagoz", "kaynak": "met", "grup": "otomatik",
     "bolum": None, "q": "Karagoz", "filtre": None},
    {"id": "rijks_golge_en", "kaynak": "rijks", "grup": "otomatik",
     "params": {"description": "shadow puppet"}},
    {"id": "rijks_golge_nl", "kaynak": "rijks", "grup": "otomatik",
     "params": {"title": "schimpop"}},
    {"id": "rijks_golge_nl2", "kaynak": "rijks", "grup": "otomatik",
     "params": {"type": "schimpop"}},
    {"id": "rijks_golge_nl3", "kaynak": "rijks", "grup": "otomatik",
     "params": {"description": "schimmenspel"}},
    {"id": "rijks_wajang", "kaynak": "rijks", "grup": "otomatik",
     "params": {"type": "wajangpop"}},
    # V&A: nesne türü "shadow puppet" olan bütün kayıtlar; grup, yapım yerine göre atanır
    {"id": "vam_golge", "kaynak": "vam", "grup": "otomatik",
     "params": {"q_object_type": "shadow puppet"}},
    {"id": "vam_karagoz", "kaynak": "vam", "grup": "otomatik",
     "params": {"q": "Karagoz"}},
]

# Otomatik grup atama: nesnenin kültür / yer / başlık metninde aranan sözcükler
OTOMATIK_GRUP = [
    ("KG", r"turk|ottoman|osmanl|karag[oö]z|hacivat"),
    ("GR", r"greek|greece|karagiozis|yunan"),
    ("MA", r"egypt|mamluk|cairo"),
    ("CN", r"china|chinese|qing|beijing|shaanxi|sichuan"),
    ("IN", r"india|indian|andhra|karnataka|kerala|tamil"),
    ("ME", r"syria|syrian|iran|persia|persian|lebanon|tunisia|arab"),
    ("DIGER_GOLGE", r"indonesia|java|bali|malay|thai|cambodia|burma|myanmar"),
]


# ------------------------------------------------------------------ yardımcılar
class Istemci:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    def get(self, url, params=None, bekle=0.1, json_mu=True, headers=None):
        for deneme in range(4):
            try:
                r = self.s.get(url, params=params, timeout=60, headers=headers)
                time.sleep(bekle)
                if r.status_code == 200:
                    return r.json() if json_mu else r.content
                if r.status_code in (404, 410):
                    return None
                print(f"    HTTP {r.status_code}: {r.url[:110]}  yanıt: {r.text[:80]!r}")
                if r.status_code in (403, 429):
                    if deneme == 3:
                        break
                    bekle_sn = (60, 180, 600)[deneme]
                    print(f"    Sunucu istekleri geçici olarak engelledi; {bekle_sn // 60} dakika bekleniyor "
                          f"(Ctrl+C ile durdurup sonra devam edebilirsiniz)...")
                    time.sleep(bekle_sn)
                    continue
                if r.status_code in (500, 502, 503):
                    time.sleep(10 * (deneme + 1))
                    continue
                return None
            except (requests.RequestException, ValueError) as e:
                print(f"    hata ({deneme + 1}/4): {e}")
                time.sleep(3 * (deneme + 1))
        return None


def grup_bul(metin):
    m = metin.lower()
    for grup, rx in OTOMATIK_GRUP:
        if re.search(rx, m):
            return grup
    return "BELIRSIZ"


def kaydet(ist, url, hedef, bekle):
    if hedef.exists():
        return hashlib.sha256(hedef.read_bytes()).hexdigest()
    veri = ist.get(url, bekle=bekle, json_mu=False)
    if not veri:
        return ""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_bytes(veri)
    return hashlib.sha256(veri).hexdigest()


# ------------------------------------------------------------------ Met
def met_bolum_id(ist, adlar, onbellek={}):
    """adlar: bir ad ya da olası adların listesi (Met bazı bölümlerin adını değiştirdi)."""
    if not onbellek:
        js = ist.get(f"{MET}/departments", bekle=BEKLEME_MET) or {}
        for d in js.get("departments", []):
            onbellek[d["displayName"].lower()] = d["departmentId"]
        if not onbellek:
            print("  UYARI: Met bölüm listesi alınamadı (bağlantı sorunu olabilir).")
    if not adlar:
        return None
    for ad in ([adlar] if isinstance(adlar, str) else adlar):
        if ad.lower() in onbellek:
            return onbellek[ad.lower()]
    print(f"  UYARI: Met bölümü bulunamadı: {adlar}. Mevcut bölümler: {sorted(onbellek)}")
    return None


MET_ARAMA = "https://collectionapi.metmuseum.org/public/collection/v1.1/search"   # v1/search 1 Ekim 2026'da kaldırıldı
MET_SAYFA = 500            # v1.1 sayfa başına en fazla 500 sonuç veriyor
MET_TAVAN = 10000          # v1.1 bir sorgunun yalnızca ilk 10.000 sonucuna erişim veriyor


def _met_kimlikler(js):
    """v1.1 yanıtındaki nesne kimliklerini, alan adı ne olursa olsun çıkarır."""
    if not isinstance(js, dict):
        return []
    if js.get("objectIDs"):
        return list(js["objectIDs"])
    for anahtar in ("results", "data", "items", "objects", "hits"):
        liste = js.get(anahtar)
        if isinstance(liste, list) and liste:
            if isinstance(liste[0], dict):
                return [x.get("objectID") or x.get("id") for x in liste if x.get("objectID") or x.get("id")]
            return list(liste)
    return []


def met_ara(ist, s):
    params = {"q": s["q"], "hasImages": "true"}
    if s.get("bolum"):
        bid = met_bolum_id(ist, s["bolum"])
        if bid is None:
            return 0, [], None
        params["departmentId"] = bid
    url = requests.Request("GET", MET_ARAMA, params=params).prepare().url
    ilk = ist.get(MET_ARAMA, params=dict(params, offset=0, limit=MET_SAYFA if MOD == "indir" else 1),
                  bekle=BEKLEME_MET)
    if ilk is None:
        print("  UYARI: Met arama isteği başarısız (yukarıdaki HTTP koduna bakın).")
        return 0, [], url
    toplam = ilk.get("total", 0)
    if MOD != "indir":
        return toplam, [], url
    ids = _met_kimlikler(ilk)
    if not ids and toplam:
        print(f"  UYARI: yanıtta nesne kimliği bulunamadı. Alanlar: {list(ilk)[:10]}")
    hedef = min(toplam, MET_TAVAN, EN_FAZLA or MET_TAVAN)
    offset = len(ids)
    while offset < hedef:
        js = ist.get(MET_ARAMA, params=dict(params, offset=offset, limit=MET_SAYFA), bekle=BEKLEME_MET)
        yeni = _met_kimlikler(js)
        if not yeni:
            break
        ids += yeni
        offset += len(yeni)
    if toplam > MET_TAVAN:
        print(f"  UYARI: {toplam} sonuç var ama Met yalnızca ilk {MET_TAVAN} sonuca izin veriyor; sorguyu daraltın.")
    return toplam, ids, url


def met_nesne(ist, oid):
    onbellek = CIKTI / "ham_kayit" / f"met_{oid}.json"
    if onbellek.exists():                      # daha önce okunduysa Met'e tekrar sorma
        try:
            o = json.loads(onbellek.read_text(encoding="utf-8"))
        except ValueError:
            o = None
    else:
        o = None
    if o is None:
        o = ist.get(f"{MET}/objects/{oid}", bekle=BEKLEME_MET)
        if o:
            onbellek.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
    if not o:
        return None, None
    metin = " ".join(str(o.get(k, "")) for k in
                     ["culture", "period", "dynasty", "country", "region", "city", "title", "objectName", "classification"])
    kayit = {
        "kaynak": "met", "nesne_id": str(oid), "envanter_no": o.get("accessionNumber", ""),
        "object_title": o.get("title", ""), "nesne_turu": o.get("objectName", "") or o.get("classification", ""),
        "kultur": o.get("culture", ""), "donem": " ".join(filter(None, [o.get("period", ""), o.get("dynasty", "")])),
        "tarih": o.get("objectDate", ""), "tarih_bas": o.get("objectBeginDate", ""), "tarih_son": o.get("objectEndDate", ""),
        "yer": ", ".join(filter(None, [o.get("city", ""), o.get("region", ""), o.get("country", "")])),
        "malzeme": o.get("medium", ""), "page_url": o.get("objectURL", ""),
        "image_url": (o.get("primaryImageSmall") or o.get("primaryImage", "")) if GORSEL_BOYUTU == "kucuk"
                     else (o.get("primaryImage") or o.get("primaryImageSmall", "")),
        "image_url_buyuk": o.get("primaryImage", ""),
        "license_ok": bool(o.get("isPublicDomain")), "lisans": "CC0 (Met Open Access)" if o.get("isPublicDomain") else "telifli/izin gerekli",
        "credit": f"The Metropolitan Museum of Art, {o.get('accessionNumber', '')}; {o.get('creditLine', '')}",
    }
    return kayit, (o, metin)


# ------------------------------------------------------------------ Rijksmuseum
def r_veri(uri):
    return uri.replace("https://id.rijksmuseum.nl", RIJKS_DATA)


def rijks_ara(ist, s, en_fazla=None):
    params = dict(s["params"], imageAvailable="true")
    url = requests.Request("GET", RIJKS_SEARCH, params=params).prepare().url
    js = ist.get(RIJKS_SEARCH, params=params, bekle=BEKLEME_RIJKS) or {}
    toplam = (js.get("partOf") or {}).get("totalItems", 0)
    ids = [i["id"] for i in js.get("orderedItems", [])]
    while js.get("next") and (en_fazla is None or len(ids) < en_fazla) and MOD == "indir":
        js = ist.get(js["next"]["id"], bekle=BEKLEME_RIJKS) or {}
        ids += [i["id"] for i in js.get("orderedItems", [])]
    return toplam, ids, url


def _icerik(liste, aat=None, tur=None):
    for it in liste or []:
        if tur and it.get("type") != tur:
            continue
        if aat and not any(c.get("id") == aat for c in it.get("classified_as", [])):
            continue
        if it.get("content"):
            return it["content"]
    return ""


def _yazilar(kayit):
    """referred_to_by içindeki İngilizce/Hollandaca açıklamaları birleştirir."""
    parcalar = []
    for it in kayit.get("referred_to_by", []) or []:
        if isinstance(it.get("content"), str):
            parcalar.append(it["content"])
    return " | ".join(parcalar)[:1500]


def rijks_nesne(ist, uri):
    o = ist.get(f"{r_veri(uri)}?_profile=la-framed", bekle=BEKLEME_RIJKS)
    if not o:
        return None, None
    baslik = _icerik(o.get("identified_by"), aat="http://vocab.getty.edu/aat/300417200", tur="Name") \
        or _icerik(o.get("identified_by"), tur="Name")
    env = _icerik(o.get("identified_by"), aat="https://id.rijksmuseum.nl/22015218", tur="Identifier")
    uretim = o.get("produced_by") or {}
    ts = uretim.get("timespan") or {}
    tarih = _icerik(ts.get("identified_by")) if isinstance(ts, dict) else ""
    yerler = [p.get("_label", "") or _icerik(p.get("identified_by")) for p in (uretim.get("took_place_at") or [])]
    turler = [c.get("_label", "") for c in o.get("classified_as", []) if c.get("_label")]
    aciklama = _yazilar(o)

    # görsel: shows -> digitally_shown_by -> access_point (IIIF)
    goruntu = ""
    try:
        vi = ist.get(f"{r_veri(o['shows'][0]['id'])}?_profile=la-framed", bekle=BEKLEME_RIJKS)
        do = ist.get(f"{r_veri(vi['digitally_shown_by'][0]['id'])}?_profile=la-framed", bekle=BEKLEME_RIJKS)
        for ap in do.get("access_point", []):
            if "iiif.micr.io/" in ap.get("id", ""):
                kimlik = ap["id"].split("iiif.micr.io/")[1].split("/")[0]
                boyut = "!1200,1200" if GORSEL_BOYUTU == "kucuk" else "max"
                goruntu = f"https://iiif.micr.io/{kimlik}/full/{boyut}/0/default.jpg"
                break
    except (KeyError, IndexError, TypeError):
        pass

    nid = uri.rstrip("/").split("/")[-1]
    metin = " ".join([baslik, aciklama, " ".join(yerler), " ".join(turler)])
    kayit = {
        "kaynak": "rijks", "nesne_id": nid, "envanter_no": env, "object_title": baslik,
        "nesne_turu": "; ".join(turler), "kultur": "", "donem": "", "tarih": tarih, "tarih_bas": "", "tarih_son": "",
        "yer": "; ".join(filter(None, yerler)), "malzeme": "", "page_url": uri, "image_url": goruntu,
        "image_url_buyuk": goruntu.replace("/full/!1200,1200/", "/full/max/"),
        "license_ok": bool(goruntu), "lisans": "CC0 (Rijksmuseum açık veri politikası) - kontrol edin" if goruntu else "görsel yok",
        "credit": f"Rijksmuseum, Amsterdam, {env}",
    }
    return kayit, (o, metin)


def tabloya_yaz(satirlar, yol):
    df = pd.DataFrame(satirlar)
    if "tarama_sirasi" in df:
        df["tarama_sirasi"] = pd.to_numeric(df["tarama_sirasi"], errors="coerce").astype("Int64")
    df.to_csv(yol, index=False, encoding="utf-8")
    return df



# ------------------------------------------------------------------ V&A
def vam_ara(ist, s, en_fazla=None):
    params = dict(s["params"], images_exist=1, page_size=100, page=1)
    url = requests.Request("GET", VAM_ARAMA, params={k: v for k, v in params.items() if k != "page"}).prepare().url
    js = ist.get(VAM_ARAMA, params=params, bekle=BEKLEME_VAM) or {}
    bilgi = js.get("info", {})
    toplam = bilgi.get("record_count", 0)
    kayitlar = list(js.get("records", []))
    sayfa_sayisi = bilgi.get("pages", 1) or 1
    while MOD == "indir" and params["page"] < sayfa_sayisi and (en_fazla is None or len(kayitlar) < en_fazla):
        params["page"] += 1
        js = ist.get(VAM_ARAMA, params=params, bekle=BEKLEME_VAM) or {}
        if not js.get("records"):
            break
        kayitlar += js["records"]
    return toplam, kayitlar, url


def vam_nesne(ist, r):
    """V&A arama kaydı zaten gereken alanları içerir; ek istek gerekmez."""
    gorsel = (r.get("_images") or {}).get("_iiif_image_base_url") or ""
    if gorsel:
        boyut = "!1200,1200" if GORSEL_BOYUTU == "kucuk" else "max"
        gorsel_url = f"{gorsel.rstrip('/')}/full/{boyut}/0/default.jpg"
        buyuk = f"{gorsel.rstrip('/')}/full/max/0/default.jpg"
    else:
        gorsel_url = buyuk = ""
    sn = r.get("systemNumber", "")
    yer = r.get("_primaryPlace", "") or ""
    baslik = r.get("_primaryTitle", "") or r.get("objectType", "")
    kayit = {
        "kaynak": "vam", "nesne_id": sn, "envanter_no": r.get("accessionNumber", ""),
        "object_title": baslik, "nesne_turu": r.get("objectType", ""), "kultur": "", "donem": "",
        "tarih": r.get("_primaryDate", ""), "tarih_bas": "", "tarih_son": "", "yer": yer, "malzeme": "",
        "page_url": f"https://collections.vam.ac.uk/item/{sn}/", "image_url": gorsel_url, "image_url_buyuk": buyuk,
        "license_ok": bool(gorsel_url),
        "lisans": "V&A: ticari olmayan akademik kullanım; yayın için izin - kontrol edin" if gorsel_url else "görsel yok",
        "credit": f"Victoria and Albert Museum, London, {r.get('accessionNumber', '')}",
    }
    metin = " ".join([baslik, yer, r.get("objectType", "")])
    return kayit, (r, metin)

# ------------------------------------------------------------------ ana akış
def main():
    ist = Istemci()
    CIKTI.mkdir(exist_ok=True)
    (CIKTI / "ham_kayit").mkdir(exist_ok=True)
    sorgular = [s for s in SORGULAR if GRUPLAR is None or s["grup"] in GRUPLAR or s["grup"] == "otomatik"]
    zaman = datetime.now().isoformat(timespec="seconds")
    kayit_log, satirlar = [], []

    meta_yol = CIKTI / "metadata_kontrol.csv"
    yapilan = set()
    if meta_yol.exists() and MOD == "indir":
        eski = pd.read_csv(meta_yol, dtype=str, keep_default_na=False)   # "NA" (Yeni Asur) eksik veri sayılmasın
        satirlar = eski.to_dict("records")
        for r in satirlar:                    # CSV'den metin olarak gelen mantıksal alanları düzelt
            for alan in ("license_ok", "orneklemde"):
                if alan in r:
                    r[alan] = str(r[alan]).strip().lower() == "true"
        yapilan = {(r["kaynak"], r["nesne_id"]) for r in satirlar}

    for s in sorgular:
        print(f"\n== {s['id']} ({s['kaynak']}, grup: {s['grup']})")
        if s["kaynak"] == "met":
            toplam, ids, url = met_ara(ist, s)
        elif s["kaynak"] == "vam":
            toplam, ids, url = vam_ara(ist, s, EN_FAZLA)
        else:
            toplam, ids, url = rijks_ara(ist, s, EN_FAZLA)
        print(f"  sonuç: {toplam}   sorgu: {url}")
        log = {"sorgu_id": s["id"], "kaynak": s["kaynak"], "grup": s["grup"], "url": url,
               "tarih": zaman, "toplam_sonuc": toplam, "filtre": s.get("filtre")}
        if MOD != "indir":
            kayit_log.append(log)
            continue

        hedefler = ids[:EN_FAZLA] if EN_FAZLA else ids
        adaylar = []                                      # 1. geçiş: metadata + filtre
        for n, oid in enumerate(hedefler, 1):
            nid = oid.get("systemNumber", "") if isinstance(oid, dict) else str(oid).rstrip("/").split("/")[-1]
            if (s["kaynak"], nid) in yapilan:
                continue
            isleyici = {"met": met_nesne, "rijks": rijks_nesne, "vam": vam_nesne}[s["kaynak"]]
            kayit, ham = isleyici(ist, oid)
            if not kayit:
                continue
            o, metin = ham
            if s.get("filtre") and not re.search(s["filtre"], metin, re.I):
                continue                                   # sorgunun filtresine uymayan nesne
            grup = s["grup"] if s["grup"] != "otomatik" else grup_bul(metin)
            (CIKTI / "ham_kayit" / f"{s['kaynak']}_{nid}.json").write_text(
                json.dumps(o, ensure_ascii=False)[:2_000_000], encoding="utf-8")
            kayit.update({"site": grup, "grup": grup, "sorgu_id": s["id"], "indirme_tarihi": zaman,
                          "local_path": "", "sha256": "", "orthmann_ref": "", "hawkins_ref": "",
                          "location_text": "", "description": "", "image_sources": kayit["credit"],
                          "orneklemde": True})
            adaylar.append(kayit)
            if n % 100 == 0:
                print(f"  metadata: {n}/{len(hedefler)} nesne okundu, {len(adaylar)} filtreden geçti")

        # Rastgele tarama sırası (yalnızca "orneklem" tanımlı sorgularda). Sıra, sorgunun TÜM
        # kayıtlarına (önceki çalıştırmalarda kaydedilenler dahil) nesne kimliğine göre sabit
        # tohumla verilir; böylece sayı artırılınca sıra değişmez.
        if s.get("orneklem"):
            hepsi = [r for r in satirlar if r.get("sorgu_id") == s["id"]] + adaylar
            kimlikler = sorted({str(r["nesne_id"]) for r in hepsi}, key=lambda x: (len(x), x))
            karisik = pd.Series(kimlikler).sample(frac=1, random_state=TOHUM).tolist()
            sira = {nid: i + 1 for i, nid in enumerate(karisik)}
            for r in hepsi:
                r["tarama_sirasi"] = sira[str(r["nesne_id"])]
                r["orneklemde"] = sira[str(r["nesne_id"])] <= s["orneklem"]
            yeniden = [r for r in satirlar if r.get("sorgu_id") == s["id"] and r["orneklemde"]
                       and not r.get("local_path")]
            adaylar = adaylar + yeniden                    # sayı artırıldıysa eskilerden de indir
            satirlar[:] = [r for r in satirlar if r not in yeniden]
            print(f"  tarama sırası: {len(kimlikler)} kayıt rastgele sıralandı (tohum {TOHUM}); "
                  f"ilk {s['orneklem']} kaydın görseli indirilecek")

        tutulan = indirilen = 0                           # 2. geçiş: görselleri indir
        for kayit in adaylar:
            grup, nid = kayit["grup"], kayit["nesne_id"]
            if kayit["orneklemde"] and kayit["image_url"] and (kayit["license_ok"] or not YALNIZ_ACIK_ERISIM):
                hedef = CIKTI / grup / f"{s['kaynak']}_{nid}.jpg"
                h = kaydet(ist, kayit["image_url"], hedef,
                           {"met": BEKLEME_MET, "vam": BEKLEME_VAM}.get(s["kaynak"], BEKLEME_RIJKS))
                if h:
                    kayit["local_path"], kayit["sha256"] = str(hedef), h
                    indirilen += 1
            satirlar.append(kayit)
            yapilan.add((s["kaynak"], nid))
            tutulan += 1
            if tutulan % 50 == 0:
                print(f"  görsel: {tutulan}/{len(adaylar)} işlendi, {indirilen} indirildi")
                tabloya_yaz(satirlar, meta_yol)
        log.update({"filtreden_gecen": len(adaylar),
                    "orneklem_sayisi": s.get("orneklem"),
                    "tohum": TOHUM if s.get("orneklem") else None})
        log.update({"islenen": len(hedefler), "tutulan": tutulan, "indirilen": indirilen})
        kayit_log.append(log)
        print(f"  bitti: {tutulan} nesne tutuldu, {indirilen} görsel indirildi")

    # sorgu kaydı: önceki kayıtları silmeden ekle
    log_yol = CIKTI / "sorgu_kaydi.json"
    eski_log = json.loads(log_yol.read_text(encoding="utf-8")) if log_yol.exists() else []
    log_yol.write_text(json.dumps(eski_log + [{"mod": MOD, "sorgular": kayit_log}], ensure_ascii=False, indent=2),
                       encoding="utf-8")

    if MOD == "indir" and satirlar:
        df = tabloya_yaz(satirlar, meta_yol)
        print("\nGRUPLARA GÖRE:")
        print(df.groupby("grup").agg(nesne=("nesne_id", "count"),
                                     gorsel=("local_path", lambda x: (x != "").sum())).to_string())
        print(f"\nMetadata: {meta_yol.resolve()}")
    print(f"Sorgu kaydı: {log_yol.resolve()}")


if __name__ == "__main__":
    main()
