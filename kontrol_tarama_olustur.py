# -*- coding: utf-8 -*-
"""
kontrol_tarama_olustur.py  —  Karagöz ve kontrol grupları için TARAMA dosyasını oluşturur
(Hitit tarama dosyasıyla aynı mantık; protokol 1.1'e göre).

Spyder'da F5. Çıktı: Tarama_Kontrol.xlsx (çalışma klasöründe, kontrol_data'nın yanında).

Okuduğu kaynaklar:
  kontrol_data/metadata_kontrol.csv          Met, Rijks, V&A, Berlin, Europeana kayıtları
  kontrol_data/MA_kahle/kahle_metadata.csv   Kahle'nin Der Islam sayfaları (Mısır/Memlük)
  hoca_gorseller/  (varsa)                   Hoca'nın elle topladığı Karagöz görselleri

Çerçeve kuralları (protokol 11.1):
  NA  : yalnızca dönemi "Neo-Assyrian" ve türü kabartma (relief) olanlar
  EG  : hepsi, tohum 2026 ile belirlenmiş rastgele sırada; 150 Dahil figüre ulaşınca durulur
  KG, CN, IN, MA ve "tahmini/belirsiz" kayıtlar: hepsi taranır
  GR, Avrupa/ABD yapımı, Güneydoğu Asya: taranmaz (sayıları Özet'te)

TEKRAR ÇALIŞTIRILABİLİR: Dosya zaten varsa önce yedeklenir ve içindeki bütün kararlar
(KARAR, kod, tip, sayı, karakter, H3, not) yeni dosyaya taşınır. Hoca'nın görselleri
sonradan gelince betiği tekrar çalıştırmak yeterli; yapılan iş kaybolmaz.
"""
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd
from PIL import Image
from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

# ================================================================ AYARLAR
CIKTI = Path("Tarama_Kontrol.xlsx")
META = Path("kontrol_data") / "metadata_kontrol.csv"
KAHLE = Path("kontrol_data") / "MA_kahle" / "kahle_metadata.csv"
# Elle eklenen Karagöz kaynakları: (klasör, kaynak etiketi, lisans/kullanım notu)
EK_KLASORLER = [
    (Path("hoca_gorseller"), "Bayram Bozhüyük'ün derlemesi", "kaynağa bakılacak"),
    (Path("kontrol_data") / "KG_ritter", "Ritter, Karagös: türkische Schattenspiele (1924/1941/1953), levha",
     "Public Domain Mark 1.0 (ULB Halle) – kaynak gösterilerek yayımlanabilir"),
    (Path("kontrol_data") / "KG_yapikredi", "Yapı Kredi Müzesi, Tuğtekin tasvirleri (sergi kataloğu taraması)",
     "YALNIZCA ANALİZ – yayımlanmaz, paylaşılmaz"),
]
ONIZLEME = Path("kontrol_data") / "_onizleme"
ONIZLEME_BOY = 150
EG_HEDEF = 150
# ================================================================

SAYFALAR = [  # (sayfa adı, gruplar, açıklama)
    ("KG", ["KG"], "Karagöz"),
    ("MA", ["MA", "MA_kahle"], "Mısır/Memlük gölge oyunu (Kahle sayfaları dahil)"),
    ("CN", ["CN"], "Çin gölge oyunu"),
    ("IN", ["IN", "IN_tahmini"], "Hint gölge oyunu"),
    ("BELIRSIZ", ["BELIRSIZ", "CN_tahmini"], "Yeri belirsiz gölge figürleri"),
    ("NA", ["NA"], "Yeni Asur kabartmaları"),
    ("EG", ["EG"], "Mısır kabartmaları (rastgele sıra)"),
]
TARANMAYAN = ["GR", "AVRUPA_ABD", "AVRUPA_ABD_tahmini", "DIGER_GOLGE", "ME"]

KODLAR = ["Ç", "G", "S", "Y", "M", "H", "O", "K", "T", "N", "F", "D"]
TIPLER = ["İnsan", "Kanatlı - insan başlı", "Kanatlı - kuş/hayvan başlı",
          "Kanatsız karışık (boğa/aslan adam)", "Diğer doğaüstü (cin, peri, dev)"]
KARAKTERLER = ["Karagöz", "Hacivat", "Çelebi", "Zenne", "Tiryaki", "Beberuhi", "Tuzsuz Deli Bekir",
               "Yöre/etnik tip", "Diğer klasik karakter", "Bilinmiyor"]

SUTUNLAR = ["No", "Önizleme", "Görsel (tıkla)", "Kaynak / müze", "Başlık", "Yer", "Tarih", "Lisans",
            "KARAR", "Gerekçe kodu", "Figür tipi", "Ayakta figür sayısı", "Karakter (yalnız KG)",
            "Özellik kümesi (H3)", "Not", "anahtar", "yol"]
GEN = [9, 22, 14, 22, 34, 14, 10, 12, 9, 9, 24, 11, 18, 12, 26, 6, 6]
C = {s: get_column_letter(i + 1) for i, s in enumerate(SUTUNLAR)}
KARAR_SUTUNLARI = ["KARAR", "Gerekçe kodu", "Figür tipi", "Ayakta figür sayısı",
                   "Karakter (yalnız KG)", "Özellik kümesi (H3)", "Not"]


def kayitlari_oku():
    df = pd.read_csv(META, dtype=str, keep_default_na=False)
    df["anahtar"] = df["kaynak"] + "|" + df["nesne_id"]
    sayim = {"çerçeve dışı NA": 0, "görsel yok": 0}
    for g in TARANMAYAN:
        sayim[f"taranmayan grup {g}"] = int((df["grup"] == g).sum())
    df = df[~df["grup"].isin(TARANMAYAN)]
    yok = df["local_path"].str.strip() == ""
    sayim["görsel yok"] = int(yok.sum())
    df = df[~yok]
    na = df["grup"] == "NA"
    cerceve = df["donem"].str.contains("Neo-Assyrian", case=False) & df["nesne_turu"].str.contains("relief", case=False)
    sayim["çerçeve dışı NA"] = int((na & ~cerceve).sum())
    df = df[~na | cerceve].copy()
    df["baslik"] = df["object_title"]
    df["tarih_g"] = df["tarih"]
    parcalar = [df]
    if KAHLE.exists():
        k = pd.read_csv(KAHLE, dtype=str, keep_default_na=False)
        k = pd.DataFrame({
            "anahtar": "kahle|" + k["kimlik"] + "|s" + k["pdf_sayfa"],
            "grup": "MA_kahle", "credit": "Kahle, " + k["dergi"].where(k["dergi"] != "", k["baslik"].str[:40]),
            "baslik": k["baslik"].str[:60] + " – PDF sayfa " + k["pdf_sayfa"],
            "yer": "Mısır", "tarih_g": k["tarih"].str[:4], "lisans": "kamu malı (1910-1912 yayını)",
            "local_path": k["local_path"], "tarama_sirasi": ""})
        parcalar.append(k)
    for klasor, etiket, lisans in EK_KLASORLER:
        if not klasor.exists():
            continue
        dosyalar = sorted(p for p in klasor.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"})
        basliklar = {p.name: p.stem for p in dosyalar}
        altyazi_csv = klasor / "ritter_levhalar.csv"
        if altyazi_csv.exists():   # Ritter levhalarının alt yazıları (PDF metin katmanından)
            ay = pd.read_csv(altyazi_csv, dtype=str, keep_default_na=False)
            if "altyazi" in ay:
                for _, a in ay.iterrows():
                    ad = Path(a["local_path"].replace("\\", "/")).name
                    if ad in basliklar and a["altyazi"].strip():
                        basliklar[ad] = f"{a['altyazi'].strip()}  [{a['pdf']} s.{a['pdf_sayfa']}]"
        h = pd.DataFrame({"anahtar": [f"{klasor.name}|" + str(p.relative_to(klasor)) for p in dosyalar],
                          "grup": "KG", "credit": etiket, "baslik": [basliklar[p.name] for p in dosyalar],
                          "yer": "", "tarih_g": "", "lisans": lisans, "local_path": [str(p) for p in dosyalar],
                          "tarama_sirasi": ""})
        parcalar.append(h)
        print(f"  {klasor}: {len(h)} görsel eklendi")
    tum = pd.concat(parcalar, ignore_index=True).fillna("")
    return tum, sayim


def onizleme(yol):
    p = Path(yol.replace("\\", "/"))
    hedef = ONIZLEME / (p.parent.name + "_" + p.stem + ".png")
    if not hedef.exists():
        try:
            with Image.open(p) as im:
                im.thumbnail((ONIZLEME_BOY, ONIZLEME_BOY))
                im.convert("RGB").save(hedef)
        except Exception:
            return None
    return hedef


def eski_kararlar():
    if not CIKTI.exists():
        return {}
    yedek = CIKTI.with_name(CIKTI.stem + "_yedek_" + datetime.now().strftime("%Y%m%d_%H%M") + ".xlsx")
    shutil.copy(CIKTI, yedek)
    print(f"  Eski dosya yedeklendi: {yedek.name}")
    wb = load_workbook(CIKTI, read_only=True)
    kararlar = {}
    for ws in wb.worksheets:
        satirlar = list(ws.iter_rows(values_only=True))
        if not satirlar or satirlar[0][0] != "No":
            continue
        bas = list(satirlar[0])
        if "anahtar" not in bas:
            continue
        for s in satirlar[1:]:
            d = dict(zip(bas, s))
            if d.get("anahtar"):
                kararlar[d["anahtar"]] = {k: d.get(k) for k in KARAR_SUTUNLARI}
    print(f"  {sum(any(v.values()) for v in kararlar.values())} satırdaki kararlar taşınacak")
    return kararlar


def sayfa_yaz(wb, ad, aciklama, kay, kararlar, listeler):
    ws = wb.create_sheet(ad)
    ince = Side(style="thin", color="BFBFBF")
    for j, (s, g) in enumerate(zip(SUTUNLAR, GEN), 1):
        c = ws.cell(1, j, s)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(j)].width = g
    ws.row_dimensions[1].height = 34
    for i, (_, r) in enumerate(kay.iterrows(), 2):
        no = f"{ad}{i - 1:04d}"
        yol = r["local_path"]
        degerler = [no, None, "Aç ↗", r.get("credit", ""), r.get("baslik", ""), r.get("yer", ""),
                    r.get("tarih_g", ""), str(r.get("lisans", "")).replace("http://", "").replace("https://", "")[:40]]
        for j, v in enumerate(degerler, 1):
            ws.cell(i, j, v)
        eski = kararlar.get(r["anahtar"], {})
        for s in KARAR_SUTUNLARI:
            if eski.get(s) not in (None, ""):
                ws[f"{C[s]}{i}"] = eski[s]
        ws[f"{C['anahtar']}{i}"] = r["anahtar"]
        ws[f"{C['yol']}{i}"] = yol
        link = ws[f"{C['Görsel (tıkla)']}{i}"]
        link.hyperlink = yol.replace("\\", "/")
        link.font = Font(color="0563C1", underline="single")
        for j in range(1, len(SUTUNLAR) + 1):
            ws.cell(i, j).alignment = Alignment(wrap_text=True, vertical="center")
            ws.cell(i, j).border = Border(bottom=ince)
        ws.row_dimensions[i].height = 118
        on = onizleme(yol)
        if on:
            ws.add_image(XLImage(str(on)), f"B{i}")
    son = max(len(kay) + 1, 2)
    ws.column_dimensions[C["anahtar"]].hidden = True
    ws.column_dimensions[C["yol"]].hidden = True
    if ad != "KG":
        ws.column_dimensions[C["Karakter (yalnız KG)"]].hidden = True
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{C['Not']}{son}"

    def liste(sutun, kaynak):
        dv = DataValidation(type="list", formula1=kaynak, allow_blank=True, showErrorMessage=True,
                            errorTitle="Geçersiz", error="Lütfen listeden seçin.")
        ws.add_data_validation(dv)
        dv.add(f"{C[sutun]}2:{C[sutun]}{son}")
    liste("KARAR", '"Dahil,Dışla,?"')
    liste("Gerekçe kodu", f"=Listeler!$A$1:$A${len(KODLAR)}")
    liste("Figür tipi", f"=Listeler!$B$1:$B${len(TIPLER)}")
    liste("Karakter (yalnız KG)", f"=Listeler!$C$1:$C${len(KARAKTERLER)}")
    liste("Özellik kümesi (H3)", '"Evet,Hayır"')
    dvs = DataValidation(type="whole", operator="between", formula1="1", formula2="30", allow_blank=True,
                         showErrorMessage=True, error="1 ile 30 arasında tam sayı yazın.")
    ws.add_data_validation(dvs)
    dvs.add(f"{C['Ayakta figür sayısı']}2:{C['Ayakta figür sayısı']}{son}")

    sari = PatternFill("solid", fgColor="FFEB9C")
    kirmizi = PatternFill("solid", fgColor="FFC7CE")
    K, G, T, S, R, H = (C[x] for x in ["KARAR", "Gerekçe kodu", "Figür tipi", "Ayakta figür sayısı",
                                         "Karakter (yalnız KG)", "Özellik kümesi (H3)"])
    kurallar = [
        (f"{K}2:{K}{son}", f'{K}2=""', sari),
        (f"{G}2:{G}{son}", f'AND(${K}2="Dışla",{G}2="")', sari),
        (f"{G}2:{G}{son}", f'AND(${K}2="Dahil",{G}2<>"")', kirmizi),
        (f"{T}2:{S}{son}", f'AND(${K}2="Dahil",{T}2="")', sari),
        (f"{T}2:{S}{son}", f'AND(${K}2<>"Dahil",{T}2<>"")', kirmizi),
        (f"{H}2:{H}{son}", f'AND(OR(${K}2="Dahil",${G}2="O"),{H}2="")', sari),
        (f"{H}2:{H}{son}", f'AND({H}2<>"",${K}2<>"Dahil",${G}2<>"O")', kirmizi),
    ]
    if ad == "KG":
        kurallar += [(f"{R}2:{R}{son}", f'AND(${K}2="Dahil",{R}2="")', sari)]
    for alan, formul, dolgu in kurallar:
        ws.conditional_formatting.add(alan, FormulaRule(formula=[formul], fill=dolgu))
    if ad == "EG":
        j = len(SUTUNLAR) + 1
        ws.cell(1, j, "Toplam Dahil figür (durma: 150)").font = Font(bold=True)
        ws.column_dimensions[get_column_letter(j)].width = 14
        for i in range(2, son + 1):
            ws.cell(i, j, f'=SUMIFS(${S}$2:${S}{i},${K}$2:${K}{i},"Dahil")')
        ws.conditional_formatting.add(f"{get_column_letter(j)}2:{get_column_letter(j)}{son}",
                                      FormulaRule(formula=[f"{get_column_letter(j)}2>={EG_HEDEF}"],
                                                  fill=PatternFill("solid", fgColor="C6EFCE")))
    print(f"  {ad}: {len(kay)} satır  ({aciklama})")
    return son


def main():
    ONIZLEME.mkdir(parents=True, exist_ok=True)
    print("Kayıtlar okunuyor...")
    tum, sayim = kayitlari_oku()
    kararlar = eski_kararlar()
    wb = Workbook()
    wb.remove(wb.active)
    kur = wb.create_sheet("Kurallar")
    l = wb.create_sheet("Listeler")
    for i, v in enumerate(KODLAR, 1):
        l.cell(i, 1, v)
    for i, v in enumerate(TIPLER, 1):
        l.cell(i, 2, v)
    for i, v in enumerate(KARAKTERLER, 1):
        l.cell(i, 3, v)
    l.sheet_state = "hidden"
    sonlar = {}
    for ad, gruplar, aciklama in SAYFALAR:
        kay = tum[tum["grup"].isin(gruplar)].copy()
        if ad == "EG":
            kay["_s"] = pd.to_numeric(kay["tarama_sirasi"], errors="coerce")
            kay = kay.sort_values("_s")
        else:
            kay = kay.sort_values(["grup", "credit", "baslik"])
        sonlar[ad] = sayfa_yaz(wb, ad, aciklama, kay, kararlar, None)

    metin = [
        ("KARAGÖZ VE KONTROL GRUPLARI – TARAMA KURALLARI (protokol 1.1)", True),
        ("Her sayfa bir grup. Her satırda fotoğrafa bakın ve fotoğrafta GÖRÜNENE göre karar verin.", False),
        ("Sarı hücre = doldurulması gereken. Kırmızı hücre = kurala aykırı (örn. Dahil + gerekçe kodu). Satır SİLMEYİN.", False),
        ("", False),
        ("1) KARAR: Dahil / Dışla. En az bir figür İKİ AYAK ÜSTÜNDE DİK duruyorsa Dahil.", True),
        ("2) Dışla ise Gerekçe kodu (ilk uyan kod):", True),
        ("Ç  Çizim veya rekonstrüksiyon (fotoğraf değil)", False),
        ("G  Genel görünüm, plan, salon/vitrin fotoğrafı, birçok nesne uzaktan", False),
        ("S  Heykel / üç boyutlu nesne (kabartma ya da düz figür değil)", False),
        ("Y  Yalnızca yazı", False),
        ("M  Motif, bitki, mimari parça; Karagöz'de göstermelik, dekor, eşya (ev, ağaç, kayık)", False),
        ("H  Hayvan veya dört ayaklı yaratık (insan başlı olsa da)", False),
        ("O  Figür oturuyor, ata/hayvana binmiş veya araba/gemi üstünde", False),
        ("K  Figür çok kırık/eksik, silueti okunmuyor (örn. yalnız baş ya da yalnız gövde parçası)", False),
        ("T  Aynı nesnenin başka bir fotoğrafı (en iyi fotoğraf Dahil, diğerleri T)", False),
        ("N  (Karagöz) 20. yüzyılda yeni oyunlar için yaratılmış, klasik repertuvarda olmayan karakter", False),
        ("F  Çalışma dışı: Yunan Karagiozis, Avrupa/ABD yapımı, başka gelenekten figür, modern uyarlama", False),
        ("D  (Kabartmalar) dönem dışı ya da belirsiz", False),
        ("", False),
        ("3) Dahil ise: Figür tipi (listeden), Ayakta figür sayısı (rakam), KG sayfasında Karakter (listeden).", True),
        ("Figür tipi: önce kanat var mı, sonra baş insan mı hayvan mı. Cin, peri, dev gibi insan gövdeli doğaüstü figürler: 'Diğer doğaüstü'.", False),
        ("Birden fazla tip varsa çoğunluktaki tip; diğerleri Not'a (örn. '+1 Zenne'). Karakter de aynı şekilde.", False),
        ("Karagöz eklemli figürlerdir: parçalar (kol, bacak) ayrı duruyorsa ama figür bütünse Dahil.", False),
        ("", False),
        ("4) Özellik kümesi (H3): Dahil ve Dışla–O satırlarında. Baş (başlığıyla) ve giysinin en az bir kısmı görünüyorsa Evet; baş yoksa Hayır.", True),
        ("Görünmeyen özellik sonradan 'görünmüyor' diye kodlanır. 'Karagöz'e/Hitit'e benziyor mu' hiç düşünülmez.", False),
        ("", False),
        ("ÖZEL DURUMLAR", True),
        ("MA sayfası: Kahle'nin dergi sayfaları. Figür levhası olan sayfa Dahil (figür sayısını yazın, Not'a Kahle'nin figür numaralarını yazın, örn. 'Abb. 11–14'). Yalnız metin olan sayfa: Dışla – Y.", False),
        ("Çin/Hint figürleri: kafa ayrı parça olarak gösterilmişse (yalnız baş) K; tam figür Dahil.", False),
        (f"EG sayfası: satırlar rastgele sırada. Yukarıdan aşağı tarayın; sağdaki 'Toplam Dahil figür' {EG_HEDEF}'e ulaşıp yeşil olunca DURUN. Kalan satırlar boş kalır.", False),
        ("Ritter levhaları (KG): bir levhada birden fazla figür olabilir. Ayakta insan figürü olan levha Dahil; figür sayısını yazın, levhanın alt yazısı (numara, karakter adı, müze) Başlık sütununda otomatik yazılıdır; Not'a ayrıca bir şey yazmak gerekmez. Metin sayfası karışmışsa Dışla – Y.", False),
        ("Yapı Kredi katalog sayfaları (KG): bir sayfada birden fazla tasvir olabilir. Ayakta insan figürü olan sayfa Dahil; figür sayısını yazın, Not'a katalog numaralarını/karakter adlarını yazın. Bu görseller yalnızca analizde kullanılır, makalede gösterilmez.", False),
        ("BELIRSIZ sayfası: yeri bilinmeyen gölge figürleri. Karagöz ise Not'a 'KG' yazın; başka gelenekse F.", False),
    ]
    kur.column_dimensions["A"].width = 130
    for i, (m, kalin) in enumerate(metin, 1):
        c = kur.cell(i, 1, m)
        c.font = Font(bold=kalin, size=13 if i == 1 else 11)
        c.alignment = Alignment(wrap_text=True)

    oz = wb.create_sheet("Özet", 1)
    oz.append(["Sayfa", "Satır", "Karar verilen", "Dahil", "Ayakta figür", "Kalan (boş KARAR)"])
    for ad, son in sonlar.items():
        K, S = C["KARAR"], C["Ayakta figür sayısı"]
        oz.append([ad, son - 1, f"=COUNTA('{ad}'!{K}2:{K}{son})", f"=COUNTIF('{ad}'!{K}2:{K}{son},\"Dahil\")",
                   f"=SUM('{ad}'!{S}2:{S}{son})", f"=B{oz.max_row + 1}-C{oz.max_row + 1}"])
    oz.append([])
    oz.append(["Taranmayan / çerçeve dışı kayıtlar"])
    for k, v in sayim.items():
        oz.append([k, v])
    for c in oz[1]:
        c.font = Font(bold=True)
    oz.column_dimensions["A"].width = 34
    wb.active = 1
    wb.save(CIKTI)
    print(f"\nKaydedildi: {CIKTI.resolve()}")
    print("Taranmayanlar:", sayim)


if __name__ == "__main__":
    main()
