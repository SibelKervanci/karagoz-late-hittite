# -*- coding: utf-8 -*-
"""
siluet_cikar.py  -  Dahil edilen görsellerdeki ayakta figürlerin siluetini (maskesini) çıkarır.

Çalıştırma (Spyder):  %runfile C:/kodlar/bayramHoca/siluet_cikar.py --wdir
İlk kurulum (bir kez, Anaconda Prompt'ta):
    pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
    pip install segment-anything opencv-python openpyxl

Her görsel ayrı bir pencerede açılır. Her figür için:
    1) Fareyle figürün çevresine KUTU çizin (sol tuşa basılı tutup sürükleyin).
       SAM figürü otomatik boyar (yeşil).
    2) Gerekirse düzeltin:  sol tık = buraya dahil et,  sağ tık = bunu çıkar
       (ör. elde tutulan nesne, arka plandaki taş).
    3) Kabul edin:   T = tam dış hat     E = eksik dış hat (kırık, üst üste binmiş, kadraj dışı)
Diğer tuşlar:
    1 2 3 4 = figür tipini değiştir (1 İnsan, 2 Kanatlı-insan başlı, 3 Kanatlı-kuş/hayvan başlı, 4 Kanatsız karışık)
    F = FIRÇA modu aç/kapa: sol tuşla boya = ekle, sağ tuşla boya = SİL (iki bacak arası, taş, bitki)
        Sağ tuşla bir bölgenin ÇEVRESİNE HALKA çizip başladığınız yere dönerseniz halkanın İÇİ tümüyle silinir
        + / - = fırçayı büyüt / küçült     (fırça SAM sonucunun üstüne uygulanır)
    D = DOLDUR: fırçayla çizdiğiniz kapalı dış hattın içini doldurur (çizgi her yerde kapalı olmalı)
    Z = son noktayı / son fırça darbesini geri al     R = bu figürü sıfırla
    P = elle çizim (poligon) moduna geç/çık
    U = bu görselde son kaydedilen figürü sil
    A = OTOMATİK KUTU: bütün görseli kutu alır (düz zeminde tek gölge figürü için; sonra T)
    N = bu görsel bitti, sonrakine geç     K = görseli atla (notla)     Q = kaydet ve çık
    B = bir önceki görsele geri dön (o görselin kayıtları silinir, baştan çizersiniz)
Daha eski bir görseli yeniden yapmak için: aşağıdaki YENIDEN_YAP listesine numarasını yazın, ör. ["HM0123"]
Kaldığınız yerden devam eder; Q ile çıkıp tekrar çalıştırabilirsiniz.

Kurallar (protokol; Hoca onayı bekleyen üç nokta varsayılan olarak):
  - Elde tutulan nesneler (asa, mızrak, kap) siluete DAHİL EDİLMEZ -> sağ tıkla çıkarın.
  - Kanatlar siluete DAHİLDİR.
  - Başka figürle üst üste binen ya da kırık figür -> E (eksik).
"""
import os, re, csv, sys, time, urllib.request
import numpy as np
import cv2
import openpyxl

KOK = os.getcwd()                                   # C:\kodlar\bayramHoca
# KAYNAK: "HITIT" = Geç Hitit (Tarama_HM_ANA.xlsx)  |  "KONTROL" = Karagöz ve kontrol grupları (Tarama_Kontrol_SON.xlsx)
KAYNAK = "KONTROL"
ANA = os.path.join(KOK, "Tarama_HM_ANA.xlsx")
KONTROL_XLSX = os.path.join(KOK, "Tarama_Kontrol_SON.xlsx")
GRUP_HEDEF = {"EG": 60}    # bu gruplarda rastgele sırada bu kadar TAM figüre ulaşınca o grubun görselleri atlanır
CIKTI = os.path.join(KOK, "siluet_data")
MASKE_DIR = os.path.join(CIKTI, "maske")
KONTROL_DIR = os.path.join(CIKTI, "kontrol")
FIGUR_CSV = os.path.join(CIKTI, "Figurler.csv")
GORSEL_CSV = os.path.join(CIKTI, "gorsel_durum.csv")
# MODEL: "vit_b" (küçük, hızlı)  |  "vit_l" (daha isabetli; önce on_hesapla.py ile gece hazırlanmalı)
MODEL = "vit_l"
SAM_DOSYA = {"vit_b": "sam_vit_b_01ec64.pth", "vit_l": "sam_vit_l_0b3195.pth", "vit_h": "sam_vit_h_4b8939.pth"}
SAM_PTH = os.path.join(KOK, SAM_DOSYA[MODEL])
SAM_URL = "https://dl.fbaipublicfiles.com/segment_anything/" + SAM_DOSYA[MODEL]
GOMME_DIR = os.path.join(KOK, "siluet_data", "gomme_" + MODEL)   # on_hesapla.py çıktısı
YENIDEN_YAP = []   # figure numbers to redo, e.g. ["IN0014"]
RASTGELE_TOHUM = 2026      # görseller bu tohumla rastgele sırada açılır (protokol 1.2)
HEDEF_TAM = None           # None = bütün figürler yapılır; sayı yazılırsa (ör. 150) o kadar TAM figürde durulur
MAKS_KENAR = 1600          # SAM ve ekran için en uzun kenar (piksel)
EKRAN_MAKS = (1500, 900)   # pencere en fazla bu boyutta gösterilir
TIPLER = {ord('1'): "İnsan", ord('2'): "Kanatlı - insan başlı",
          ord('3'): "Kanatlı - kuş/hayvan başlı", ord('4'): "Kanatsız karışık (boğa/aslan adam)"}
TIP_KISA = {"İnsan": "Insan", "Kanatlı - insan başlı": "Kanatli-insan bas",
            "Kanatlı - kuş/hayvan başlı": "Kanatli-kus/hayvan bas",
            "Kanatsız karışık (boğa/aslan adam)": "Kanatsiz karisik"}
FIGUR_ALAN = ["figur_id", "no", "sira", "figur_tipi", "dis_hat", "yontem", "x0", "y0", "x1", "y1",
              "alan_px", "olcek", "maske", "zaman"]
GORSEL_ALAN = ["no", "beklenen", "kaydedilen", "durum", "not", "zaman"]


# ----------------------------------------------------------------- yardımcılar
def csv_oku(yol):
    if not os.path.exists(yol):
        return []
    with open(yol, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def csv_ekle(yol, alanlar, satirlar):
    yeni = not os.path.exists(yol)
    with open(yol, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=alanlar)
        if yeni:
            w.writeheader()
        w.writerows(satirlar)


def gorsel_kayitlarini_sil(no):
    """Bir görselin Figurler.csv ve gorsel_durum.csv satırlarını ve maskelerini siler."""
    for yol, alanlar in ((FIGUR_CSV, FIGUR_ALAN), (GORSEL_CSV, GORSEL_ALAN)):
        satirlar = csv_oku(yol)
        kalan = [r for r in satirlar if r["no"] != no]
        if len(kalan) != len(satirlar):
            with open(yol, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=alanlar); w.writeheader(); w.writerows(kalan)
    for ad in os.listdir(MASKE_DIR):
        if ad.startswith(no + "_f"):
            os.remove(os.path.join(MASKE_DIR, ad))
    k = os.path.join(KONTROL_DIR, no + ".jpg")
    if os.path.exists(k):
        os.remove(k)


def imread_tr(yol):
    """Türkçe karakterli Windows yollarında da çalışır."""
    data = np.fromfile(yol, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def imwrite_tr(yol, img):
    ok, buf = cv2.imencode(os.path.splitext(yol)[1], img)
    buf.tofile(yol)


def dahil_listesi():
    if KAYNAK == "KONTROL":
        wb = openpyxl.load_workbook(KONTROL_XLSX, read_only=True)
        liste = []
        for sayfa in ["KG", "MA", "CN", "IN", "NA", "EG"]:
            for r in wb[sayfa].iter_rows(min_row=2, values_only=True):
                if r and r[0] and r[8] == "Dahil":
                    liste.append({"no": r[0], "tip": r[10] or "İnsan", "sayi": int(r[11] or 1),
                                  "yol": os.path.join(KOK, str(r[16]).replace("\\", os.sep))})
        return liste
    ws = openpyxl.load_workbook(ANA, read_only=True)["Tarama"]
    liste = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[13] == "Dahil":
            liste.append({"no": r[0], "tip": r[15] or "İnsan", "sayi": int(r[16] or 1),
                          "yol": os.path.join(KOK, str(r[19]))})
    return liste


def sam_yukle():
    try:
        import torch
        from segment_anything import sam_model_registry, SamPredictor
    except ImportError:
        print("UYARI: segment-anything/torch kurulu değil; yalnızca elle çizim (P) kullanılabilir.")
        return None
    if not os.path.exists(SAM_PTH):
        print(f"SAM modeli ({MODEL}) indiriliyor, bir kez (vit_b 375 MB, vit_l 1,2 GB)...")
        urllib.request.urlretrieve(SAM_URL, SAM_PTH)
    sam = sam_model_registry[MODEL](checkpoint=SAM_PTH)
    sam.to("cuda" if torch.cuda.is_available() else "cpu")
    return SamPredictor(sam)


def calisma_gorseli(yol):
    img0 = imread_tr(yol) if os.path.exists(yol) else None
    if img0 is None:
        return None, None
    olcek = min(1.0, MAKS_KENAR / max(img0.shape[:2]))
    img = cv2.resize(img0, None, fx=olcek, fy=olcek, interpolation=cv2.INTER_AREA) if olcek < 1 else img0
    return img, olcek


def rastgele_sira(liste):
    """Görsellerin sabit rastgele sırası; ilk çalıştırmada rastgele_sira.csv'ye yazılır, sonra hep o kullanılır."""
    import random
    yol = os.path.join(CIKTI, "rastgele_sira.csv" if KAYNAK == "HITIT" else "rastgele_sira_kontrol.csv")
    gore = {g["no"]: g for g in liste}
    if os.path.exists(yol):
        sira = [gore[r["no"]] for r in csv_oku(yol) if r["no"] in gore]
        sira += [g for g in liste if g["no"] not in {x["no"] for x in sira}]
        return sira
    sira = sorted(liste, key=lambda g: g["no"])
    random.Random(RASTGELE_TOHUM).shuffle(sira)
    os.makedirs(CIKTI, exist_ok=True)
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["sira", "no", "tohum"])
        for i, g in enumerate(sira, 1):
            w.writerow([i, g["no"], RASTGELE_TOHUM])
    return sira


def tam_sayisi(sira, kadar):
    """Rastgele sıradaki ilk `kadar` görselde, bitmiş olanlardaki T figür sayısı."""
    onek = {g["no"] for g in sira[:kadar]}
    biten = {r["no"] for r in csv_oku(GORSEL_CSV)}
    return sum(1 for f in csv_oku(FIGUR_CSV)
               if f["no"] in onek and f["no"] in biten and f["dis_hat"] == "tam")


def gomme_yukle(tahminci, no):
    """on_hesapla.py'nin kaydettiği görüntü özelliklerini yükler (SAM'in uzun hesabı atlanır)."""
    yol = os.path.join(GOMME_DIR, no + ".npz")
    if not os.path.exists(yol):
        return False
    import torch
    z = np.load(yol)
    tahminci.reset_image()
    tahminci.features = torch.from_numpy(z["features"]).to(tahminci.device)
    tahminci.original_size = tuple(int(v) for v in z["original_size"])
    tahminci.input_size = tuple(int(v) for v in z["input_size"])
    tahminci.is_image_set = True
    return True


# ----------------------------------------------------------------- arayüz
class Durum:
    def __init__(self):
        self.sifirla()

    def sifirla(self):
        self.kutu = None          # (x0,y0,x1,y1) çalışma çözünürlüğünde
        self.surukle = None
        self.noktalar = []        # [(x,y,etiket)]
        self.poligon = []
        self.poligon_modu = False
        self.taban = None         # SAM ya da poligon sonucu
        self.ekle = None          # fırçayla eklenen pikseller
        self.sil = None           # fırçayla silinen pikseller
        self.firca_gecmis = []    # geri alma için
        self.maske = None

    def birlestir(self, H, W):
        if self.taban is None and self.ekle is None:
            self.maske = None; return
        m = self.taban.copy() if self.taban is not None else np.zeros((H, W), bool)
        if self.ekle is not None: m |= self.ekle
        if self.sil is not None: m &= ~self.sil
        self.maske = m if m.any() else None


def fare(olay, x, y, bayrak, p):
    d, olcek_ekran = p["durum"], p["olcek_ekran"]
    x, y = int(x / olcek_ekran), int(y / olcek_ekran)
    p["imlec"] = (x, y)
    if p["firca"]:
        H, W = p["boyut"]
        if olay in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_RBUTTONDOWN):
            if d.ekle is None: d.ekle = np.zeros((H, W), bool)
            if d.sil is None: d.sil = np.zeros((H, W), bool)
            d.firca_gecmis = (d.firca_gecmis + [(d.ekle.copy(), d.sil.copy())])[-20:]
            p["boya"] = 1 if olay == cv2.EVENT_LBUTTONDOWN else 0
            p["iz"] = [(x, y)]
        elif olay in (cv2.EVENT_LBUTTONUP, cv2.EVENT_RBUTTONUP):
            iz = p.get("iz") or []
            # sağ tuşla çizilen KAPALI halka: içi tümüyle silinir
            if (olay == cv2.EVENT_RBUTTONUP and len(iz) > 8 and
                    np.hypot(iz[0][0] - x, iz[0][1] - y) < max(25, 4 * p["yaricap"])):
                halka = np.zeros((H, W), np.uint8)
                cv2.fillPoly(halka, [np.array(iz + [(x, y)], np.int32)], 1)
                halka = halka.astype(bool)
                d.sil |= halka; d.ekle &= ~halka
                p["birlestir"] = True
            p["boya"] = None; p["son"] = None; p["iz"] = []
        if p.get("boya") is not None and olay in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_RBUTTONDOWN, cv2.EVENT_MOUSEMOVE):
            daire = np.zeros((H, W), np.uint8)
            onceki = p.get("son") if olay == cv2.EVENT_MOUSEMOVE and p.get("son") else (x, y)
            cv2.line(daire, onceki, (x, y), 1, 2 * p["yaricap"])
            cv2.circle(daire, (x, y), p["yaricap"], 1, -1)
            p["son"] = (x, y)
            if p.get("iz") is not None and olay == cv2.EVENT_MOUSEMOVE:
                p["iz"].append((x, y))
            daire = daire.astype(bool)
            if p["boya"] == 1:
                d.ekle |= daire; d.sil &= ~daire
            else:
                d.sil |= daire; d.ekle &= ~daire
            p["birlestir"] = True
        return
    if d.poligon_modu:
        if olay == cv2.EVENT_LBUTTONDOWN:
            d.poligon.append((x, y))
            p["degisti"] = True
        return
    if olay == cv2.EVENT_LBUTTONDOWN:
        d.surukle = (x, y)
    elif olay == cv2.EVENT_MOUSEMOVE and d.surukle is not None:
        p["gecici_kutu"] = (*d.surukle, x, y)
    elif olay == cv2.EVENT_LBUTTONUP and d.surukle is not None:
        x0, y0 = d.surukle
        d.surukle, p["gecici_kutu"] = None, None
        if abs(x - x0) > 8 and abs(y - y0) > 8:          # sürükleme = kutu
            d.kutu = (min(x0, x), min(y0, y), max(x0, x), max(y0, y))
            d.noktalar = []
        elif d.kutu is not None:                          # tık = dahil et noktası
            d.noktalar.append((x, y, 1))
        p["degisti"] = True
    elif olay == cv2.EVENT_RBUTTONDOWN and d.kutu is not None:
        d.noktalar.append((x, y, 0))
        p["degisti"] = True


def maske_hesapla(tahminci, d, H, W):
    if d.poligon_modu:
        if len(d.poligon) < 3:
            return None
        m = np.zeros((H, W), np.uint8)
        cv2.fillPoly(m, [np.array(d.poligon, np.int32)], 1)
        return m.astype(bool)
    if d.kutu is None or tahminci is None:
        return None
    kw = {"box": np.array(d.kutu), "multimask_output": False}
    if d.noktalar:
        kw["point_coords"] = np.array([(x, y) for x, y, _ in d.noktalar], float)
        kw["point_labels"] = np.array([e for _, _, e in d.noktalar])
    m, _, _ = tahminci.predict(**kw)
    m = m[0]
    # en büyük parçayı ve sol tıkla işaretlenen parçaları (ör. ayrık kanat) tut
    n, et, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    if n > 1:
        tut = {1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))}
        tut |= {int(et[y, x]) for x, y, e in d.noktalar if e == 1 and et[y, x] > 0}
        m = np.isin(et, list(tut))
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(bool)
    return m


def ciz(img, d, kayitlilar, bilgi, gecici_kutu, firca=None):
    g = img.copy()
    for m in kayitlilar:                                   # kaydedilenler mavi
        g[m] = (0.55 * g[m] + 0.45 * np.array([255, 120, 0])).astype(np.uint8)
    if d.maske is not None:                                # şimdiki yeşil
        g[d.maske] = (0.5 * g[d.maske] + 0.5 * np.array([0, 220, 0])).astype(np.uint8)
        kont, _ = cv2.findContours(d.maske.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(g, kont, -1, (0, 255, 0), 2)
    if d.kutu:
        cv2.rectangle(g, d.kutu[:2], d.kutu[2:], (0, 200, 255), 2)
    if gecici_kutu:
        cv2.rectangle(g, gecici_kutu[:2], gecici_kutu[2:], (0, 200, 255), 1)
    for x, y, e in d.noktalar:
        cv2.circle(g, (x, y), 6, (0, 255, 0) if e else (0, 0, 255), -1)
    if d.poligon:
        cv2.polylines(g, [np.array(d.poligon, np.int32)], False, (255, 0, 255), 2)
        for pt in d.poligon:
            cv2.circle(g, pt, 4, (255, 0, 255), -1)
    if firca:                                              # fırça imleci
        (fx, fy), r = firca
        cv2.circle(g, (fx, fy), max(r, 1), (0, 255, 255), 1)
    y = 28
    for satir in bilgi:
        cv2.putText(g, satir, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(g, satir, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1, cv2.LINE_AA)
        y += 28
    return g


# ----------------------------------------------------------------- ana döngü
def main():
    os.makedirs(MASKE_DIR, exist_ok=True)
    os.makedirs(KONTROL_DIR, exist_ok=True)
    liste = dahil_listesi()
    for no in YENIDEN_YAP:
        gorsel_kayitlarini_sil(no); print(f"{no}: kayıtları silindi, yeniden sorulacak")
    rsira = rastgele_sira(liste)
    konum = {g["no"]: i for i, g in enumerate(rsira)}
    bitti = {r["no"] for r in csv_oku(GORSEL_CSV)}
    kalan = [g for g in rsira if g["no"] not in bitti]
    print(f"Dahil görsel: {len(liste)}  |  biten: {len(bitti)}  |  rastgele sırada kalan: {len(kalan)}")
    if not kalan:
        print("Hepsi bitti."); return
    if HEDEF_TAM and kalan and tam_sayisi(rsira, konum[kalan[0]["no"]]) >= HEDEF_TAM:
        print(f"Hedefe ulaşıldı: {HEDEF_TAM} tam figür. Siluet çıkarma bitti."); return
    tahminci = sam_yukle()

    PENCERE = "Siluet"
    cv2.namedWindow(PENCERE, cv2.WINDOW_AUTOSIZE)
    gecmis = [r["no"] for r in csv_oku(GORSEL_CSV)]   # bitirilen sırayla
    sira_no = {g["no"]: g for g in liste}
    gi = 0
    while gi < len(kalan):
        g = kalan[gi]
        tam_simdi = tam_sayisi(rsira, konum[g["no"]])
        if HEDEF_TAM and tam_simdi >= HEDEF_TAM:
            print(f"\nHEDEFE ULAŞILDI: rastgele sırada {HEDEF_TAM} tam figür tamamlandı. Durabilirsiniz.")
            break
        grp = re.match(r"[A-Z]+", g["no"]).group(0)
        if grp in GRUP_HEDEF:
            biten = {r["no"] for r in csv_oku(GORSEL_CSV)}
            n_tam = sum(1 for f in csv_oku(FIGUR_CSV) if f["no"].startswith(grp) and f["no"] in biten and f["dis_hat"] == "tam")
            if n_tam >= GRUP_HEDEF[grp]:
                gi += 1
                continue
        img0 = imread_tr(g["yol"]) if os.path.exists(g["yol"]) else None
        if img0 is None:
            print(f"{g['no']}: görsel bulunamadı -> {g['yol']}")
            gi += 1
            csv_ekle(GORSEL_CSV, GORSEL_ALAN, [{"no": g["no"], "beklenen": g["sayi"], "kaydedilen": 0,
                     "durum": "görsel yok", "not": "", "zaman": time.strftime("%Y-%m-%d %H:%M")}])
            continue
        olcek = min(1.0, MAKS_KENAR / max(img0.shape[:2]))
        img = cv2.resize(img0, None, fx=olcek, fy=olcek, interpolation=cv2.INTER_AREA) if olcek < 1 else img0
        H, W = img.shape[:2]
        olcek_ekran = min(3.0, EKRAN_MAKS[0] / W, EKRAN_MAKS[1] / H)   # küçük görseller büyütülerek gösterilir
        print(f"[{gi+1}/{len(kalan)}] {g['no']}  beklenen figür: {g['sayi']}  ({g['tip']})")
        if tahminci is not None:
            if not gomme_yukle(tahminci, g["no"]):
                if MODEL != "vit_b":
                    print("  (ön hesap yok, bekleyin; vit_l işlemcide 20-60 sn sürebilir)")
                tahminci.set_image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))

        d = Durum()
        p = {"durum": d, "olcek_ekran": olcek_ekran, "degisti": True, "gecici_kutu": None,
             "firca": False, "yaricap": max(2, int(min(H, W) / 200)), "boyut": (H, W),
             "imlec": None, "boya": None, "birlestir": True}
        cv2.setMouseCallback(PENCERE, fare, p)
        try: cv2.setWindowProperty(PENCERE, cv2.WND_PROP_TOPMOST, 1)
        except cv2.error: pass
        kayit, kayit_maske = [], []
        tip = g["tip"]
        sonuc = None
        nonlocal_holder = ["", 0.0]
        onay = [0.0]
        def uyar(m, h=nonlocal_holder):
            h[0] = m; h[1] = time.time(); print("  " + m)
        while True:
            if p["degisti"]:
                d.taban = maske_hesapla(tahminci, d, H, W)
                p["degisti"] = False; p["birlestir"] = True
            if p["birlestir"]:
                d.birlestir(H, W); p["birlestir"] = False
            bilgi = [f"{g['no']}   figur {len(kayit)+1} / {g['sayi']}   tip: {TIP_KISA.get(tip, tip)}"
                     + f"   | TAM: {tam_simdi + sum(k['dis_hat']=='tam' for k in kayit)}"
                     + (f"/{HEDEF_TAM}" if HEDEF_TAM else f"   gorsel {konum[g['no']]+1}/{len(rsira)}")
                     + ("   [ELLE CIZIM]" if d.poligon_modu else "")
                     + (f"   [FIRCA r={p['yaricap']}: sol=ekle sag=sil, F=kapat]" if p["firca"] else ""),
                     "kutu ciz | sol tik=ekle sag tik=cikar | T=tam E=eksik | N=sonraki gorsel | Q=cik"]
            if len(kayit) >= g["sayi"]:
                bilgi.append("Beklenen sayiya ulasildi: N ile gecin (fazla figur varsa devam edin)")
            elif d.maske is not None:
                bilgi.append("Secim hazir: kaydetmek icin T (tam) veya E (eksik) basin")
            if nonlocal_holder[0] and time.time() - nonlocal_holder[1] < 4:
                bilgi.append(">> " + nonlocal_holder[0])
            ekr = ciz(img, d, kayit_maske, bilgi, p["gecici_kutu"],
                      (p["imlec"], p["yaricap"]) if p["firca"] and p["imlec"] else None)
            if olcek_ekran != 1:
                ekr = cv2.resize(ekr, None, fx=olcek_ekran, fy=olcek_ekran,
                                 interpolation=cv2.INTER_AREA if olcek_ekran < 1 else cv2.INTER_LINEAR)
            cv2.imshow(PENCERE, ekr)
            t = cv2.waitKey(30) & 0xFF
            if t == 255:
                continue
            if t in TIPLER:
                tip = TIPLER[t]
            elif t in (ord('t'), ord('T'), ord('e'), ord('E')):
                if d.maske is None or d.maske.sum() < 50:
                    uyar("Once figuru secin (kutu cizin)"); continue
                if len(kayit) >= g["sayi"] and time.time() - onay[0] > 3:
                    onay[0] = time.time()
                    uyar(f"Beklenen {g['sayi']} figur zaten kayitli. Parca mi? Yine de kaydetmek icin tekrar basin"); continue
                buyuk = max([m.sum() for m in kayit_maske], default=0)
                if buyuk and d.maske.sum() < 0.15 * buyuk and time.time() - onay[0] > 3:
                    onay[0] = time.time()
                    uyar("Secim cok kucuk (figur parcasi olabilir). Ayri figurse tekrar basin"); continue
                onay[0] = 0.0
                sira = len(kayit) + 1
                fid = f"{g['no']}_f{sira}"
                ys, xs = np.where(d.maske)
                x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.max()
                kes = (d.maske[y0:y1 + 1, x0:x1 + 1] * 255).astype(np.uint8)
                imwrite_tr(os.path.join(MASKE_DIR, fid + ".png"), np.pad(kes, 10))
                kayit.append({"figur_id": fid, "no": g["no"], "sira": sira, "figur_tipi": tip,
                              "dis_hat": "tam" if t in (ord('t'), ord('T')) else "eksik",
                              "yontem": ("poligon" if d.poligon_modu else ("sam+nokta" if d.noktalar else
                                         ("sam" if d.taban is not None else "firca")))
                                        + ("+firca" if d.firca_gecmis and d.taban is not None else ""),
                              "x0": int(x0 / olcek), "y0": int(y0 / olcek), "x1": int(x1 / olcek),
                              "y1": int(y1 / olcek), "alan_px": int(d.maske.sum()), "olcek": round(olcek, 4),
                              "maske": f"maske/{fid}.png", "zaman": time.strftime("%Y-%m-%d %H:%M")})
                kayit_maske.append(d.maske.copy())
                uyar(f"kaydedildi: {fid} ({kayit[-1]['dis_hat']})")
                d.sifirla(); tip = g["tip"]; p["degisti"] = True; p["firca"] = False
            elif t in (ord('f'), ord('F')):
                p["firca"] = not p["firca"]; p["boya"] = None
            elif t in (ord('+'), ord('=')):
                p["yaricap"] = min(200, int(p["yaricap"] * 1.3) + 1)
            elif t == ord('-'):
                p["yaricap"] = max(1, int(p["yaricap"] / 1.3))
            elif t in (ord('d'), ord('D')):
                if d.maske is None:
                    uyar("Doldurulacak cizgi yok"); continue
                m8 = d.maske.astype(np.uint8)
                dis = np.zeros((H + 2, W + 2), np.uint8)
                dis[1:-1, 1:-1] = m8
                cv2.floodFill(dis, None, (0, 0), 2)          # dışarıdan erişilen boşluk = 2
                delik = dis[1:-1, 1:-1] == 0                  # kapalı çizginin içi
                if not delik.any():
                    uyar("Ic bulunamadi: cizgide bosluk var, ucları birlestirin"); continue
                if d.ekle is None: d.ekle = np.zeros((H, W), bool)
                if d.sil is None: d.sil = np.zeros((H, W), bool)
                d.firca_gecmis = (d.firca_gecmis + [(d.ekle.copy(), d.sil.copy())])[-20:]
                d.ekle |= delik; d.sil &= ~delik; p["birlestir"] = True
                uyar("Ici dolduruldu (Z ile geri alinir)")
            elif t in (ord('z'), ord('Z')) and d.firca_gecmis and (p["firca"] or not d.noktalar):
                d.ekle, d.sil = d.firca_gecmis.pop(); p["birlestir"] = True
            elif t in (ord('z'), ord('Z')):
                if d.poligon_modu and d.poligon: d.poligon.pop()
                elif d.noktalar: d.noktalar.pop()
                p["degisti"] = True
            elif t in (ord('r'), ord('R')):
                d.sifirla(); p["degisti"] = True
            elif t in (ord('p'), ord('P')):
                mod = not d.poligon_modu
                d.sifirla(); d.poligon_modu = mod; p["degisti"] = True
            elif t in (13, 10) and d.poligon_modu:
                p["degisti"] = True
            elif t in (ord('u'), ord('U')) and kayit:
                s = kayit.pop(); kayit_maske.pop()
                try: os.remove(os.path.join(MASKE_DIR, s["figur_id"] + ".png"))
                except OSError: pass
                print(f"  silindi: {s['figur_id']}")
            elif t in (ord('n'), ord('N')):
                if d.maske is not None and d.maske.sum() >= 50:
                    uyar("Secili figur kaydedilmedi: once T veya E, sonra N"); continue
                if not kayit:
                    uyar("Hic figur kaydedilmedi: once T/E ile kaydedin (atlamak icin K)"); continue
                sonuc = "tamam" if len(kayit) == g["sayi"] else f"sayı farklı ({len(kayit)}/{g['sayi']})"
                break
            elif t in (ord('a'), ord('A')) and not d.poligon_modu:
                m_ = int(0.02 * max(H, W))                     # düz zeminli tek figür: bütün görsel kutu
                d.kutu = (m_, m_, W - m_, H - m_); d.noktalar = []; p["degisti"] = True
            elif t in (ord('k'), ord('K')):
                sonuc = "atlandı"; break
            elif t in (ord('q'), ord('Q')):
                sonuc = "çık"; break
            elif t in (ord('b'), ord('B')):
                if not gecmis:
                    uyar("Geri donulecek gorsel yok"); continue
                sonuc = "geri"; break

        if sonuc in ("çık", "geri"):
            for s in kayit:       # yarım kalan görselin maskelerini temizle, tekrar açılınca baştan yapılır
                try: os.remove(os.path.join(MASKE_DIR, s["figur_id"] + ".png"))
                except OSError: pass
            if sonuc == "çık":
                break
            onceki = gecmis.pop()
            gorsel_kayitlarini_sil(onceki)
            print(f"  {onceki}: kayıtları silindi, yeniden çizin")
            kalan.insert(gi, sira_no[onceki])
            continue
        gecmis.append(g["no"])
        csv_ekle(FIGUR_CSV, FIGUR_ALAN, kayit)
        notu = ""   # atlanan görsellerin nedenini gorsel_durum.csv "not" sütununa elle yazın
        csv_ekle(GORSEL_CSV, GORSEL_ALAN, [{"no": g["no"], "beklenen": g["sayi"], "kaydedilen": len(kayit),
                 "durum": sonuc, "not": notu, "zaman": time.strftime("%Y-%m-%d %H:%M")}])
        if kayit_maske:           # kontrol görseli: tüm figürler mavi
            kg = ciz(img, Durum(), kayit_maske, [g["no"]], None)
            imwrite_tr(os.path.join(KONTROL_DIR, f"{g['no']}.jpg"), kg)
        gi += 1
    cv2.destroyAllWindows()
    biten = csv_oku(GORSEL_CSV)
    fig = csv_oku(FIGUR_CSV)
    print(f"\nBiten görsel: {len(biten)}/{len(liste)}   kaydedilen figür: {len(fig)}"
          f"  (tam: {sum(f['dis_hat']=='tam' for f in fig)}, eksik: {sum(f['dis_hat']=='eksik' for f in fig)})")


if __name__ == "__main__":
    main()
