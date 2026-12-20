#!/usr/bin/env python3
"""metadata.csv -> ön elemeli tarama Excel'i (Tarama_HM.xlsx)."""
import re
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "metadata.csv")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "Tarama_HM.xlsx")
SEED, ORAN = 2026, 0.20

d = pd.read_csv(SRC, dtype=str).fillna("")
d["dosya"] = d["image_url"].map(lambda u: Path(u).name)
d["indirildi"] = d["local_path"].str.len() > 0
d["detay"] = d["page_url"].str.endswith(".htm")
d["eser_grubu"] = d.apply(lambda r: Path(r.page_url).stem if r.detay else "", axis=1)
grp_n = d[d.eser_grubu != ""].groupby("eser_grubu").size()

HUMAN = r"\b(gods?|goddess|deity|deities|kings?|queens?|ruler|prince|princess|warriors?|soldiers?|hunters?|archers?|man|men|woman|women|priests?|priestess|kubaba|tarhunza|storm[- ]god|moon[- ]god|sun[- ]god|figures?|procession|musicians?|libation|servants?|attendants?|dancers?|wrestlers?|offering|worship\w*|tribute|spear\w*)\b"
ANIMAL = r"\b(lions?|lioness|sphinx\w*|griff\w*|bulls?|horses?|birds?|eagles?|stags?|deer|goats?|animals?|chimera|monsters?|dogs?|camel)\b"
RULES = [  # (regex, kod, güven, gerekçe, insan sözcüğü varsa da uygulansın mı)
    (r"\b(views?|plans?|satellite|google|aerial|map|panorama|landscape|location|in situ view)\b", "G", "yüksek", "genel görünüm / plan", True),
    (r"\b(drawings?|sketch\w*|reconstruct\w*|copy of)\b", "Ç", "yüksek", "çizim / rekonstrüksiyon", True),
    (r"\b(statues?|statuette|colossal|in the round|bust)\b|\bhead of\b", "S", "orta", "heykel olabilir", False),
    (r"\b(seated|enthroned|chariot\w*|riders?|horsem[ae]n|mounted|banquet|feast\w*|meal|at table)\b", "O", "orta", "oturan / atlı / arabalı olabilir", True),
    (r"\b(column base|bases?|podium|plinth|rosettes?|palmettes?|ornament\w*|guilloche|lintel|threshold|architectural|block with)\b", "M", "orta", "mimari öğe / motif", False),
    (r"\b(inscriptions?|inscribed|hieroglyph\w*|text|fragment of an inscription)\b", "Y", "orta", "yazıt olabilir", False),
]
WINGED = r"\b(winged|genie|genies|genien|geflügelt\w*)\b"
DONEM_KONTROL = {"aindara", "aleppo", "calapverdi"}


def oner(r):
    # Kurallar yalnızca görselin kendi başlığına ve altyazısına uygulanır; sayfa açıklaması
    # aynı sayfadaki tüm görsellerde ortak olduğu için yalnızca ipucu olarak kullanılır.
    t = " ".join([r.object_title, r.credit]).lower()
    t = re.sub(r"\blion\s+gate\b", "gate", t)              # "Lion Gate" bir yer adıdır ("gate lion" ise aslandır)
    t = re.sub(r"\b(front|side|back|rear|top|detail|close-up)\s+views?\b", "", t)   # nesne fotoğrafı, genel görünüm değil
    melez = re.search(r"\b(bull|lion|bird|scorpion|fish|goat)[- ]?(man|men)\b|\b(lion|bird|eagle)[- ]headed\b", t)
    t_insan = re.sub(r"\b(bull|lion|bird|scorpion|fish|goat)[- ]?(man|men)\b", "", t)
    td = r.description.lower()
    insan = bool(re.search(HUMAN, t_insan))
    if re.search(r"\b(griff\w*|sphinx\w*|winged (lions?|bulls?|horses?))\b", t) and not insan:
        return "Dışla", "H", "orta", "dört ayaklı karışık yaratık (sfenks, griffon, kanatlı aslan/boğa)"
    if melez:
        return "Dahil?", "", "orta", "dik duran karışık figür (boğa/aslan/kuş adam): dahil kuralı; Figür tipi'ni doldurun"
    if re.search(WINGED, t):
        return "Dahil?", "", "orta", "kanatlı figür: dahil kuralı; Figür tipi'ni doldurun"
    if re.search(r"\bbase\b.*\breliefs?\b|\breliefs?\b.*\bbase\b", t):
        return "?", "", "düşük", "kabartmalı kaide: üzerinde ayakta figür olabilir"
    if re.search(r"\bstatue\b|\bstatuette\b|\bstatue head\b", t) and not re.search(r"\bstatue base\b|\bbase\b", t):
        return "Dışla", "S", "orta", "heykel"
    for rx, kod, guven, ger, her_durumda in RULES:
        if re.search(rx, t) and (her_durumda or not insan):
            if kod == "O" and insan:
                return "?", "O", "orta", ger + "; insan figürü de geçiyor (ayakta figür var mı?)"
            return "Dışla", kod, guven, ger
    if re.search(ANIMAL, t) and not insan:
        return "Dışla", "H", "orta", "hayvan / karışık yaratık"
    if "funerary" in t:
        return "?", "", "düşük", "Maraş tipi mezar steli: genelde oturan figür"
    if insan:
        return "Dahil?", "", "orta", "insan/tanrı figürü geçiyor"
    if re.search(HUMAN, td):
        return "?", "", "düşük", "sayfa açıklamasında insan/tanrı figürü geçiyor"
    return "?", "", "düşük", "metinde bilgi yok: görsele bakın"


d[["oneri", "oneri_kod", "guven", "oneri_gerekce"]] = d.apply(lambda r: pd.Series(oner(r)), axis=1)
d.loc[d.site.isin(DONEM_KONTROL), "oneri_gerekce"] += "; DÖNEM: İmparatorluk/Geç Hitit kontrol edin"
d.loc[~d.indirildi, "oneri_gerekce"] = "GÖRSEL İNDİRİLMEMİŞ; " + d.loc[~d.indirildi, "oneri_gerekce"]
d["baslik"] = d.apply(lambda r: r.object_title or (r.description[:120] + ("…" if len(r.description) > 120 else "")), axis=1)
d = d.sort_values(["site", "eser_grubu", "dosya"]).reset_index(drop=True)
d["no"] = [f"HM{i:04d}" for i in range(1, len(d) + 1)]

# ------------------------------------------------------------------ Excel
wb = Workbook()
BOLD, WRAP = Font(bold=True), Alignment(wrap_text=True, vertical="top")
HDR = PatternFill("solid", fgColor="D9E1F2")
KARARLAR = '"Dahil,Dışla,?"'
KODLAR = '"Y,H,M,G,Ç,S,O,K,D,T"'
TIPLER = '"İnsan,Kanatlı - insan başlı,Kanatlı - kuş/hayvan başlı,Kanatsız karışık (boğa/aslan adam)"'


def baslik_yaz(ws, cols):
    for j, (ad, gen) in enumerate(cols, 1):
        c = ws.cell(1, j, ad)
        c.font, c.fill, c.alignment = BOLD, HDR, Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(j)].width = gen
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}1"
    ws.row_dimensions[1].height = 32


def link(c, r):
    if r.indirildi:
        c.value, c.hyperlink = r.dosya, r.local_path.replace("\\", "/")
        c.font = Font(color="0563C1", underline="single")
    else:
        c.value = r.dosya + " (yok)"


# --- 1) Tarama
ws = wb.active
ws.title = "Tarama"
cols = [("No", 8), ("Görsel (tıkla)", 22), ("Önizleme", 24), ("Yer", 12), ("Eser grubu", 14),
        ("Gruptaki görsel", 9), ("Başlık / açıklama", 38), ("Altyazı / fotoğrafçı", 34), ("Orthmann", 12),
        ("Otomatik öneri", 10), ("Öneri kodu", 8), ("Güven", 8), ("Öneri gerekçesi", 32),
        ("KARAR", 10), ("Gerekçe kodu", 9), ("Figür tipi", 16), ("Ayakta figür sayısı", 9),
        ("Korunmuşluk %", 9), ("Not", 36), ("yol", 4)]
baslik_yaz(ws, cols)
for i, r in d.iterrows():
    row = i + 2
    vals = [r.no, None, None, r.site, r.eser_grubu, int(grp_n.get(r.eser_grubu, 0)) or "",
            r.baslik, r.credit, r.orthmann_ref, r.oneri, r.oneri_kod, r.guven, r.oneri_gerekce,
            None, None, None, None, None, None, r.local_path]
    for j, v in enumerate(vals, 1):
        c = ws.cell(row, j, v)
        c.alignment = WRAP
    link(ws.cell(row, 2), r)
    if r.guven == "yüksek":                          # yalnızca yüksek güvenli dışlamalar önceden doldurulur
        ws.cell(row, 14, "Dışla").font = Font(italic=True, color="7F7F7F")
        ws.cell(row, 15, r.oneri_kod).font = Font(italic=True, color="7F7F7F")
n = len(d) + 1
ws.column_dimensions["T"].hidden = True
dv1, dv2 = DataValidation(type="list", formula1=KARARLAR, allow_blank=True), \
    DataValidation(type="list", formula1=KODLAR, allow_blank=True)
ws.add_data_validation(dv1); ws.add_data_validation(dv2)
dv1.add(f"N2:N{n}"); dv2.add(f"O2:O{n}")
dv5 = DataValidation(type="list", formula1=TIPLER, allow_blank=True)
ws.add_data_validation(dv5); dv5.add(f"P2:P{n}")
for color, f in [("C6EFCE", '$N2="Dahil"'), ("F8CBAD", '$N2="Dışla"'), ("FFF2CC", '$N2="?"')]:
    ws.conditional_formatting.add(f"A2:S{n}", FormulaRule(formula=[f], fill=PatternFill("solid", fgColor=color)))

# --- 2) İkinci kodlayıcı (öneriler ve 1. kodlayıcının kararları gizli)
ik = d[d.indirildi].sample(frac=ORAN, random_state=SEED).sort_values("no")
ws2 = wb.create_sheet("İkinci kodlayıcı")
cols2 = [("No", 8), ("Görsel (tıkla)", 22), ("Önizleme", 24), ("Yer", 12), ("Altyazı / fotoğrafçı", 34),
         ("KARAR", 10), ("Gerekçe kodu", 9), ("Figür tipi", 16), ("Ayakta figür sayısı", 9), ("Korunmuşluk %", 9),
         ("Not", 36), ("yol", 4)]
baslik_yaz(ws2, cols2)
for i, (_, r) in enumerate(ik.iterrows(), 2):
    for j, v in enumerate([r.no, None, None, r.site, r.credit, None, None, None, None, None, None, r.local_path], 1):
        ws2.cell(i, j, v).alignment = WRAP
    link(ws2.cell(i, 2), r)
m = len(ik) + 1
ws2.column_dimensions["L"].hidden = True
dv3, dv4 = DataValidation(type="list", formula1=KARARLAR, allow_blank=True), \
    DataValidation(type="list", formula1=KODLAR, allow_blank=True)
ws2.add_data_validation(dv3); ws2.add_data_validation(dv4)
dv3.add(f"F2:F{m}"); dv4.add(f"G2:G{m}")
dv6 = DataValidation(type="list", formula1=TIPLER, allow_blank=True)
ws2.add_data_validation(dv6); dv6.add(f"H2:H{m}")

# --- 3) Kodlar ve kurallar
k = wb.create_sheet("Kodlar ve kurallar")
satirlar = [
    ("NASIL KULLANILIR", ""),
    ("1", "Her satırda görsele bakın (Görsel sütununa tıklayın ya da önizlemeye bakın)."),
    ("2", "KARAR sütununa Dahil / Dışla / ? seçin. Dışla ise Gerekçe kodu seçin."),
    ("3", "Gri italik önceden doldurulmuş kararlar otomatik önerilerdir (plan, görünüm, çizim). Yanlışsa değiştirin."),
    ("4", "Otomatik öneri sütunu yalnızca yardım içindir; karar sizindir."),
    ("5", "Dahil ettiğiniz görselde Figür tipi'ni seçin; kaç ayakta figür olduğunu ve korunmuşluğu (%) yazın."),
    ("6", "Aynı eserin birden fazla fotoğrafı varsa (Eser grubu sütunu aynı), en iyisini Dahil, diğerlerini Dışla – T yapın."),
    ("7", "Dosya adlarını değiştirmeyin, dosyaları taşımayın veya silmeyin. Satır silmeyin."),
    ("8", "İkinci kodlayıcı sayfası, birinci kodlayıcının kararlarına bakılmadan doldurulur."),
    ("", ""),
    ("GEREKÇE KODLARI", ""),
    ("Y", "Yalnızca yazıt, figür yok"), ("H", "Hayvan veya dört ayaklı karışık yaratık (aslan, boğa, sfenks, griffon)"),
    ("M", "Motif, bitki, mimari parça"), ("G", "Genel görünüm, plan, kazı/ören yeri fotoğrafı"),
    ("Ç", "Çizim veya rekonstrüksiyon (fotoğraf değil)"), ("S", "Heykel (kabartma değil)"),
    ("O", "Oturan, atlı, araba üstündeki figür (siluet kümesinden dışlanır; özellik kümesine girebilir)"),
    ("K", "Figür çok kırık, silueti okunmuyor"), ("D", "İmparatorluk Dönemi veya dönemi belirsiz"),
    ("T", "Aynı eserin başka bir fotoğrafı (tekrar)"),
    ("", ""),
    ("ANALİZ KÜMELERİ", ""),
    ("Siluet kümesi", "Yalnızca ayakta insan/insan biçimli figürler (H1, H2)."),
    ("Özellik kümesi", "Başı ve giysisi görülebilen tüm insan figürleri, oturanlar dahil (H3). Kural tüm gruplara aynı uygulanır."),
    ("", ""),
    ("KANATLI VE KARIŞIK FİGÜRLER", ""),
    ("Kural (26.11.2026)", "İki ayak üzerinde dik duran insan bedenli figürler DAHİLDİR; başı (insan, kuş, hayvan) ve kanadı olup olmaması fark etmez."),
    ("", "Örnekler: kanatlı cinler, kanatlı tanrılar, kuş başlı kanatlı figürler, aslan adam, kuş adam, boğa adam (dik duruyorsa)."),
    ("", "Dört ayaklı karışık yaratıklar (sfenks, griffon) ve hayvanlar dışlanır (H). Kural tüm gruplara aynı uygulanır."),
    ("Figür tipi", "Dahil edilen her görselde seçilir. Analiz kanatlı/karışık figürlerle ve onlarsız ayrıca tekrarlanacaktır."),
]
for i, (a, b) in enumerate(satirlar, 1):
    k.cell(i, 1, a); k.cell(i, 2, b)
    if a.isupper() and len(a) > 2:
        k.cell(i, 1).font = BOLD
k.column_dimensions["A"].width = 18; k.column_dimensions["B"].width = 110

# --- 4) Özet (akış şeması sayıları)
o = wb.create_sheet("Özet")
o["A1"], o["A1"].font = "AKIŞ ŞEMASI SAYILARI (otomatik güncellenir)", BOLD
oz = [("Taranan görsel", f"=COUNTA(Tarama!A2:A{n})"),
      ("Karar verilmiş", f"=COUNTA(Tarama!N2:N{n})"),
      ("Dahil", f'=COUNTIF(Tarama!N2:N{n},"Dahil")'),
      ("Dışla", f'=COUNTIF(Tarama!N2:N{n},"Dışla")'),
      ("Kararsız (?)", f'=COUNTIF(Tarama!N2:N{n},"?")'),
      ("Dahil edilen görsellerdeki ayakta figür toplamı", f'=SUMIF(Tarama!N2:N{n},"Dahil",Tarama!Q2:Q{n})')]
for i, (a, f) in enumerate(oz, 3):
    o.cell(i, 1, a); o.cell(i, 2, f)
o.cell(10, 1, "Dışlama gerekçeleri").font = BOLD
for i, kod in enumerate("YHMGÇSOKDT", 11):
    o.cell(i, 1, kod); o.cell(i, 2, f'=COUNTIFS(Tarama!N2:N{n},"Dışla",Tarama!O2:O{n},"{kod}")')
o.column_dimensions["A"].width = 46

wb.save(OUT)
print(f"{OUT}: {len(d)} satır, ikinci kodlayıcı {len(ik)} satır")
print(d.oneri.value_counts().to_string())
print(d.groupby(["oneri", "oneri_kod"]).size().to_string())
print("önceden doldurulan:", (d.guven == "yüksek").sum(), "| indirilmemiş:", (~d.indirildi).sum())
