# -*- coding: utf-8 -*-
"""
tekrar_bul.py  —  Betikle indirilen görsellerle Hoca'nın elle topladığı görseller arasındaki
tekrarları (aynı eser / aynı fotoğraf) bulur.

Spyder'da F5 ile çalışır. Hiçbir dosyayı SİLMEZ.
  MOD = "rapor" : yalnızca tekrar_raporu.xlsx yazar (önce bunu çalıştırın, Hoca kontrol etsin)
  MOD = "tasi"  : raporda 'sil_onay' sütununa E yazılan dosyaları _tekrarlar/ klasörüne taşır

Üç yolla eşleştirir:
  1. Aynı dosya (SHA-256 aynı)
  2. Aynı müze nesnesi (Hoca'nın Excel'indeki bağlantı / envanter no ile betik kaydı aynı)
  3. Görsel benzerlik (pHash): küçültülmüş, yeniden kaydedilmiş, hafif kırpılmış kopyaları yakalar.
     Hamming uzaklığı <= KESIN_ESIK  -> "kesin aynı"
                       <= OLASI_ESIK  -> "olası aynı" (göz kontrolü gerekli)

Hangisi tutulur? Önce betikle indirilen (lisans ve kaynak kaydı belgeli), sonra çözünürlüğü büyük olan.
Hoca'nın görseli daha büyükse raporda not düşülür; isterse onunkini tutar.

Gerekli paket (bir kez):  pip install imagehash
"""
import hashlib, re, shutil
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

import imagehash

# ================================================================ AYARLAR
MOD = "rapor"                                   # "rapor" ya da "tasi"
BETIK_KLASOR = Path("kontrol_data")             # kontrol_indir.py çıktısı
BETIK_META = BETIK_KLASOR / "metadata_kontrol.csv"
HOCA_KLASOR = Path("hoca_gorseller")            # Hoca'nın elle indirdiği görsellerin klasörü
HOCA_EXCEL = Path("hoca_liste.xlsx")            # Hoca'nın Excel'i (yoksa yalnızca görsel karşılaştırılır)
RAPOR = Path("tekrar_raporu.xlsx")
KESIN_ESIK = 4
OLASI_ESIK = 10
UZANTILAR = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
ATLA = {"ham_kayit", "_tekrarlar", "pdf"}       # bu alt klasörlere bakılmaz
# ================================================================


def dosyalari_topla(klasor, kaynak_tipi):
    if not klasor.exists():
        print(f"  (klasör yok, atlandı: {klasor})")
        return []
    liste = []
    for p in sorted(klasor.rglob("*")):
        if p.suffix.lower() in UZANTILAR and not (set(p.parts) & ATLA):
            liste.append({"yol": str(p), "dosya": p.name, "kaynak_tipi": kaynak_tipi,
                          "klasor": p.parent.name})
    return liste


def ozellik(yol):
    veri = Path(yol).read_bytes()
    sha = hashlib.sha256(veri).hexdigest()
    try:
        with Image.open(yol) as im:
            g, y = im.size
            ph = imagehash.phash(im.convert("L"), hash_size=8)
            ph_ayna = imagehash.phash(im.convert("L").transpose(Image.FLIP_LEFT_RIGHT), hash_size=8)
        return sha, g, y, int(str(ph), 16), int(str(ph_ayna), 16)
    except Exception as e:
        print(f"  açılamadı: {yol} ({e})")
        return sha, 0, 0, None, None


def popcount(x):
    x = x.astype(np.uint64)
    c = np.zeros_like(x, dtype=np.uint64)
    for _ in range(64):
        c += x & np.uint64(1)
        x >>= np.uint64(1)
    return c.astype(int)


def nesne_anahtarlari(metin):
    """Bir metindeki bağlantılardan / envanter numaralarından müze nesnesi anahtarları çıkarır."""
    m = str(metin)
    anahtar = set()
    for x in re.findall(r"metmuseum\.org/art/collection/search/(\d+)", m):
        anahtar.add(("met", x))
    for x in re.findall(r"collections\.vam\.ac\.uk/item/(O\d+)", m, re.I):
        anahtar.add(("vam", x.upper()))
    for x in re.findall(r"rijksmuseum\.nl/(?:\w+/)*collectie/([A-Z]{2,}-[\w.-]+)", m, re.I):
        anahtar.add(("rijks_no", x.upper()))
    for x in re.findall(r"\b([A-Z]{2,3}-[A-Z]?-?\d[\w.-]*)\b", m):         # Rijks envanter no ör. NG-1985-7-1
        anahtar.add(("rijks_no", x.upper()))
    return anahtar


def hoca_excel_oku():
    if not HOCA_EXCEL.exists():
        print(f"  (Hoca'nın Excel'i bulunamadı: {HOCA_EXCEL}; yalnızca görsel karşılaştırılacak)")
        return pd.DataFrame()
    sayfalar = pd.read_excel(HOCA_EXCEL, sheet_name=None, dtype=str)
    df = pd.concat([d.assign(_sayfa=ad) for ad, d in sayfalar.items()], ignore_index=True).fillna("")
    df["_satir_metni"] = df.astype(str).agg(" | ".join, axis=1)
    print(f"  Hoca'nın Excel'i: {len(df)} satır, sütunlar: {list(df.columns[:-2])}")
    return df


def tasi():
    if not RAPOR.exists():
        print("Önce MOD = 'rapor' ile çalıştırın.")
        return
    onay = pd.read_excel(RAPOR, sheet_name="Tekrarlar", dtype=str).fillna("")
    tasinacak = onay[onay["sil_onay"].str.upper().str.strip() == "E"]
    hedef_kok = Path("_tekrarlar")
    n = 0
    for _, r in tasinacak.iterrows():
        p = Path(r["yol"])
        if p.exists():
            hedef = hedef_kok / p.parent.name / p.name
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(hedef))
            n += 1
    print(f"{n} dosya {hedef_kok.resolve()} klasörüne taşındı (silinmedi; geri alınabilir).")


def main():
    if MOD == "tasi":
        tasi()
        return
    print("Görseller toplanıyor...")
    kayitlar = dosyalari_topla(BETIK_KLASOR, "betik") + dosyalari_topla(HOCA_KLASOR, "hoca")
    if not kayitlar:
        print("Hiç görsel bulunamadı; klasör adlarını AYARLAR'da kontrol edin.")
        return
    df = pd.DataFrame(kayitlar)
    print(f"  betik: {(df.kaynak_tipi == 'betik').sum()}, hoca: {(df.kaynak_tipi == 'hoca').sum()}")

    # betik metadata'sını ekle (eser adı, müze, nesne kimliği)
    if BETIK_META.exists():
        meta = pd.read_csv(BETIK_META, dtype=str, keep_default_na=False)
        meta["dosya"] = meta["local_path"].map(lambda p: Path(p.replace("\\", "/")).name if p else "")
        meta = meta[meta["dosya"] != ""][["dosya", "kaynak", "nesne_id", "envanter_no", "grup",
                                          "object_title", "page_url"]]
        df = df.merge(meta, on="dosya", how="left")
    for s in ("kaynak", "nesne_id", "envanter_no", "grup", "object_title", "page_url"):
        if s not in df:
            df[s] = ""
    df = df.fillna("")

    # Hoca'nın Excel satırlarını dosya adıyla eşle; satırdaki bağlantıdan nesne anahtarı çıkar
    hx = hoca_excel_oku()
    df["hoca_excel_satiri"] = ""
    df["nesne_anahtari"] = ""
    for i, r in df.iterrows():
        if r.kaynak_tipi == "betik":
            if r.kaynak == "met":
                df.at[i, "nesne_anahtari"] = f"met:{r.nesne_id}"
            elif r.kaynak == "vam":
                df.at[i, "nesne_anahtari"] = f"vam:{r.nesne_id.upper()}"
            elif r.kaynak == "rijks" and r.envanter_no:
                df.at[i, "nesne_anahtari"] = f"rijks_no:{r.envanter_no.upper()}"
        elif not hx.empty:
            kok = Path(r.dosya).stem.lower()
            eslesen = hx[hx["_satir_metni"].str.lower().str.contains(re.escape(kok), regex=True)]
            if len(eslesen):
                metin = eslesen.iloc[0]["_satir_metni"]
                df.at[i, "hoca_excel_satiri"] = metin[:300]
                ank = sorted(nesne_anahtarlari(metin))
                if ank:
                    df.at[i, "nesne_anahtari"] = f"{ank[0][0]}:{ank[0][1]}"

    print("Görsel parmak izleri hesaplanıyor (birkaç dakika sürebilir)...")
    oz = [ozellik(y) for y in df["yol"]]
    df["sha256"], df["genislik"], df["yukseklik"], ph, pha = zip(*oz)
    df["piksel"] = df["genislik"].astype(int) * df["yukseklik"].astype(int)

    # birleşim-bul (union-find) ile tekrar grupları
    ata = list(range(len(df)))
    def bul(a):
        while ata[a] != a:
            ata[a] = ata[ata[a]]
            a = ata[a]
        return a
    neden = {}
    def birlestir(a, b, n):
        ra, rb = bul(a), bul(b)
        if ra != rb:
            ata[rb] = ra
        neden[(min(a, b), max(a, b))] = n

    for _, idx in df.groupby("sha256").groups.items():
        idx = list(idx)
        for b in idx[1:]:
            birlestir(idx[0], b, "aynı dosya")
    for anahtar, idx in df[df["nesne_anahtari"] != ""].groupby("nesne_anahtari").groups.items():
        idx = list(idx)
        for b in idx[1:]:
            birlestir(idx[0], b, f"aynı müze nesnesi ({anahtar})")

    gecerli = np.array([h is not None for h in ph])
    H = np.array([h if h is not None else 0 for h in ph], dtype=np.uint64)
    HA = np.array([h if h is not None else 0 for h in pha], dtype=np.uint64)
    en_yakin = np.full(len(df), 99)
    for i in range(len(df)):
        if not gecerli[i]:
            continue
        d = np.minimum(popcount(H[i] ^ H), popcount(HA[i] ^ H))    # aynalanmış kopyayı da yakala
        d[i] = 99
        d[~gecerli] = 99
        en_yakin[i] = d.min()
        for j in np.where(d <= OLASI_ESIK)[0]:
            if j > i:
                birlestir(i, j, "kesin aynı (görsel)" if d[j] <= KESIN_ESIK else f"olası aynı (görsel, uzaklık {d[j]})")
    df["en_yakin_uzaklik"] = en_yakin

    df["grup_kok"] = [bul(i) for i in range(len(df))]
    boyut = df.groupby("grup_kok")["yol"].transform("count")
    tekrar = df[boyut > 1].copy()
    if tekrar.empty:
        print("Tekrar bulunmadı.")
        return

    # tutulacak dosyayı seç: önce betik, sonra büyük çözünürlük
    tekrar["_oncelik"] = (tekrar["kaynak_tipi"] == "betik").astype(int)
    tekrar = tekrar.sort_values(["grup_kok", "_oncelik", "piksel"], ascending=[True, False, False])
    tekrar["tekrar_grubu"] = tekrar.groupby("grup_kok").ngroup() + 1
    tekrar["oneri"] = np.where(tekrar.groupby("grup_kok").cumcount() == 0, "TUT", "sil")
    tekrar["neden"] = ""
    for i in tekrar.index:
        nn = [v for (a, b), v in neden.items() if i in (a, b)]
        tekrar.at[i, "neden"] = "; ".join(sorted(set(nn)))
    tekrar["not"] = ""
    for g, alt in tekrar.groupby("grup_kok"):
        tut = alt.index[0]
        if alt["piksel"].max() > alt.at[tut, "piksel"] * 1.5:
            tekrar.loc[alt.index, "not"] = "Hoca'nın kopyası daha büyük çözünürlüklü"
    tekrar["sil_onay"] = np.where(tekrar["oneri"] == "sil", "", "-")
    if MOD == "rapor":
        tekrar["sil_onay"] = np.where((tekrar["oneri"] == "sil") & tekrar["neden"].str.contains("kesin|aynı dosya|müze"),
                                      "E", tekrar["sil_onay"])

    sutunlar = ["tekrar_grubu", "oneri", "sil_onay", "neden", "not", "kaynak_tipi", "dosya", "grup",
                "kaynak", "nesne_id", "object_title", "genislik", "yukseklik", "page_url",
                "hoca_excel_satiri", "yol"]

    yaz_rapor(tekrar[sutunlar], df)


def yaz_rapor(tekrar, hepsi):
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Font, PatternFill
    onizleme = Path("_onizleme_tekrar")
    onizleme.mkdir(exist_ok=True)
    with pd.ExcelWriter(RAPOR, engine="openpyxl") as w:
        t = tekrar.copy()
        t.insert(1, "önizleme", "")
        t.to_excel(w, sheet_name="Tekrarlar", index=False)
        ozet = pd.DataFrame({
            "Ölçü": ["Toplam görsel", "Betik görselleri", "Hoca görselleri", "Tekrar grubu",
                     "Silinmesi önerilen", "Göz kontrolü gereken (olası)"],
            "Değer": [len(hepsi), (hepsi.kaynak_tipi == "betik").sum(), (hepsi.kaynak_tipi == "hoca").sum(),
                      t["tekrar_grubu"].nunique(), (t["oneri"] == "sil").sum(),
                      t["neden"].str.contains("olası").sum()]})
        ozet.to_excel(w, sheet_name="Özet", index=False)
        pd.DataFrame({"Açıklama": [
            "Her tekrar grubunda bir dosya TUT, diğerleri 'sil' önerisi alır.",
            "sil_onay = E olanlar MOD='tasi' ile _tekrarlar klasörüne taşınır (silinmez).",
            "Kesin aynı / aynı dosya / aynı müze nesnesi olanlarda E önceden yazıldı.",
            "'Olası aynı' satırlarında önizlemeye bakıp aynıysa E yazın; farklı eserse boş bırakın.",
            "Aynı eserin farklı açıdan iki fotoğrafı da tekrar sayılır (bir eser = bir figür).",
        ]}).to_excel(w, sheet_name="Nasıl", index=False)

        ws = w.sheets["Tekrarlar"]
        renk = [PatternFill("solid", fgColor="EEF3FA"), PatternFill("solid", fgColor="FFFFFF")]
        for c in ws[1]:
            c.font = Font(bold=True)
        ws.column_dimensions["B"].width = 16
        for n, (_, r) in enumerate(t.iterrows(), start=2):
            ws.row_dimensions[n].height = 80
            for c in ws[n]:
                c.fill = renk[int(r["tekrar_grubu"]) % 2]
            try:
                kucuk = onizleme / f"{n}.png"
                with Image.open(r["yol"]) as im:
                    im.thumbnail((100, 100))
                    im.convert("RGB").save(kucuk)
                ws.add_image(XLImage(str(kucuk)), f"B{n}")
            except Exception:
                pass
        ws.freeze_panes = "D2"
    print(f"Rapor yazıldı: {RAPOR.resolve()}")
    print(f"  {tekrar['tekrar_grubu'].nunique()} tekrar grubu, {(tekrar['oneri'] == 'sil').sum()} dosya silinmeye aday")


if __name__ == "__main__":
    main()
