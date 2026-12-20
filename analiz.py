# -*- coding: utf-8 -*-
"""
analiz.py  -  Siluet biçim analizi (makale: Karagöz ve Geç Hitit, JCH)

Çalıştırma (Spyder):   %runfile C:/kodlar/bayramHoca/analiz.py --wdir
Ek kurulum (bir kez):  pip install scipy pandas matplotlib
                       (DINOv2 için torch zaten kurulu; ilk çalıştırmada model GitHub'dan iner)

Girdi (C:\\kodlar\\bayramHoca altında):
    siluet_data\\maske\\*.png        siluet maskeleri (beyaz figür, siyah zemin)
    siluet_data\\Figurler.csv        siluet aracının kayıtları
    Tarama_HM_ANA.xlsx              Geç Hitit tarama dosyası (Dahil görseller, eser grubu)
    Tarama_Kontrol_SON.xlsx          kontrol grupları (varsa; yoksa yalnız Hitit analiz edilir)
Çıktı:  analiz_cikti\\  (rapor.txt, tablolar .csv, şekiller .png, önbellek .npz)

Yöntem (makale, Bölüm "Contour descriptors" ve "Statistical analysis"):
  - Dış hat K=512 noktaya yeniden örneklenir; eliptik Fourier tanımlayıcıları (Kuhl & Giardina),
    başlangıç noktası/dönme/boyut için normalleştirilir; harmonik sayısı N, birleşik derlemde
    kümülatif gücün %99'unu veren en küçük değer.
  - Yön (sağa/sola bakma): her figürün ayna görüntüsü de hesaplanır; uzaklık iki yönelimin
    küçüğüdür (aynaya göre değişmez uzaklık). Böylece yön etiketi gerekmez.
  - İkincil uzaylar: Hu momentleri, shape context (Hungarian eşleştirme), DINOv2 siluet gömmesi (torch varsa).
  - GÖRÜNÜM: siluet kalıbıyla fotoğraftan kesilen figürün iç ayrıntısı (yüz, sakal, başlık, giysi)
    gri ton + CLAHE ile malzeme farkı azaltılarak DINOv2 ile gömülür (hm_data ve kontrol_data gerekli).
  - Testler: PERMANOVA; H1 uzaklık oranı R_j = d(KG,LH)/d(KG,C_j), eser düzeyinde permütasyon,
    eser düzeyinde bootstrap güven aralığı, dengeli alt örneklemlerde medyan; H4 dağılım (PCoA
    merkezine uzaklık); Holm düzeltmesi; duyarlılık analizleri (i), (ii), (iii), (v), (vi).
"""
import os, re, csv, json, time, hashlib, warnings, glob
import numpy as np
import pandas as pd
import cv2
import openpyxl
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import pdist, squareform, cdist

warnings.filterwarnings("ignore")

# ============================================================ AYARLAR
KOK = os.getcwd()
MASKE_DIR = os.path.join(KOK, "siluet_data", "maske")
FIGUR_CSV = os.path.join(KOK, "siluet_data", "Figurler.csv")
ANA = os.path.join(KOK, "Tarama_HM_ANA.xlsx")
KONTROL = os.path.join(KOK, "Tarama_Kontrol_SON.xlsx")
CIKTI = os.path.join(KOK, "analiz_cikti")

K_NOKTA = 512          # dış hat örnek sayısı
MAKS_HARMONIK = 40     # EFD için denenecek en yüksek harmonik
GUC_ESIGI = 0.99       # harmonik seçimi
SC_NOKTA = 100         # shape context nokta sayısı
TOHUM = 2026
B_PERM = 9999          # ana permütasyon sayısı
B_BOOT = 2000          # bootstrap
N_ALT = 1000           # dengeli alt örneklem sayısı
B_PERM_ALT = 999       # her alt örneklemde permütasyon
HIZLI = False          # True: deneme için sayıları 10'da birine indirir
SHAPE_CONTEXT = True   # yavaş (1000 figürde ~30 dk); önbelleğe alınır
DINO = True            # torch kuruluysa DINOv2 gömmesi

# Kayıtlardaki bilinen düzeltmeler (protokol 11.15)
DUZELTMELER = {"HM0092_f1": {"dis_hat": "eksik"},   # baş kırık, T -> E
               "EG0803_f1": {"dis_hat": "eksik"}}   # baş kırık (İlkay Hoca, 17.12.2026), T -> E

GRUP_ADI = {"LH": "Late Hittite", "KG": "Karagöz", "MA": "Mamluk", "CN": "Chinese",
            "IN": "Indian", "NA": "Neo-Assyrian", "EG": "Egyptian"}
KONTROL_GRUPLARI = ["EG", "NA", "MA", "CN", "IN"]

if HIZLI:
    B_PERM, B_BOOT, N_ALT, B_PERM_ALT = 999, 200, 50, 199
rng = np.random.default_rng(TOHUM)
os.makedirs(CIKTI, exist_ok=True)
RAPOR = []


def yaz(*s):
    m = " ".join(str(x) for x in s)
    print(m)
    RAPOR.append(m)


# ============================================================ VERİ
def grup_of(no):
    on = re.match(r"[A-Z]+", no).group(0)
    return "LH" if on == "HM" else ("BELIRSIZ" if on.startswith("BELIRSIZ") else on)


def ust_veri_hitit():
    ws = openpyxl.load_workbook(ANA, read_only=True)["Tarama"]
    d = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[13] != "Dahil":
            continue
        d[r[0]] = {"eser": r[4] or r[0], "yer": r[3], "tip_gorsel": r[15], "gorsel": os.path.join(KOK, str(r[19])),
                   "orthmann": bool(r[8]) or ("orthmann" in str(r[7] or "").lower())}
    return d


def ust_veri_kontrol():
    if not os.path.exists(KONTROL):
        return {}
    wb = openpyxl.load_workbook(KONTROL, read_only=True)
    d = {}
    for s in ["KG", "MA", "CN", "IN", "NA", "EG", "BELIRSIZ"]:
        if s not in wb.sheetnames:
            continue
        for r in wb[s].iter_rows(min_row=2, values_only=True):
            if r and r[0] and r[8] == "Dahil":
                d[r[0]] = {"eser": r[0], "yer": r[5], "tip_gorsel": r[10],
                           "gorsel": os.path.join(KOK, str(r[16]).replace("\\", os.sep)),
                           "karakter": r[12], "orthmann": False}
    return d


def figurleri_yukle():
    with open(FIGUR_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r.update(DUZELTMELER.get(r["figur_id"], {}))
    meta = {**ust_veri_hitit(), **ust_veri_kontrol()}
    kayit = []
    for r in rows:
        if r["no"] not in meta:            # sonradan dışlanan görsel
            continue
        yol = os.path.join(MASKE_DIR, r["figur_id"] + ".png")
        if not os.path.exists(yol):
            continue
        m = meta[r["no"]]
        kayit.append({"figur_id": r["figur_id"], "no": r["no"], "grup": grup_of(r["no"]),
                      "dis_hat": r["dis_hat"], "tip": r["figur_tipi"] or m.get("tip_gorsel"),
                      "eser": f'{grup_of(r["no"])}:{m["eser"]}', "orthmann": m["orthmann"],
                      "karakter": m.get("karakter"), "yol": yol, "gorsel": m.get("gorsel"),
                      "x0": int(r["x0"]), "y0": int(r["y0"]), "x1": int(r["x1"]), "y1": int(r["y1"]),
                      "olcek": float(r["olcek"])})
    return pd.DataFrame(kayit)


# ============================================================ SİLUET VE DIŞ HAT
def maske_oku(yol):
    m = cv2.imdecode(np.fromfile(yol, np.uint8), cv2.IMREAD_GRAYSCALE) > 127
    n, et, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    if n > 2:
        m = et == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    kont, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    dolu = np.zeros(m.shape, np.uint8)
    cv2.drawContours(dolu, kont, -1, 1, -1)          # iç delikler doldurulur
    return dolu.astype(bool)


def dis_hat(m, k=K_NOKTA):
    kont, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(kont, key=cv2.contourArea)[:, 0, :].astype(float)
    c[:, 1] = -c[:, 1]                                 # y yukarı
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([c, c[:1]]), axis=0).T))]
    t = np.linspace(0, seg[-1], k, endpoint=False)
    kapali = np.vstack([c, c[:1]])
    return np.c_[np.interp(t, seg, kapali[:, 0]), np.interp(t, seg, kapali[:, 1])]


def ayna(c):
    return np.c_[-c[::-1, 0], c[::-1, 1]]


# ============================================================ ELİPTİK FOURIER
def efd(c, n):
    d = np.diff(np.vstack([c, c[:1]]), axis=0)
    dt = np.hypot(d[:, 0], d[:, 1]); dt[dt == 0] = 1e-12
    t = np.r_[0, np.cumsum(dt)]; T = t[-1]
    phi = 2 * np.pi * t / T
    co = np.zeros((n, 4))
    for i in range(1, n + 1):
        k = T / (2 * i * i * np.pi * np.pi)
        dc = np.cos(i * phi[1:]) - np.cos(i * phi[:-1])
        ds = np.sin(i * phi[1:]) - np.sin(i * phi[:-1])
        co[i - 1] = k * np.array([np.sum(d[:, 0] / dt * dc), np.sum(d[:, 0] / dt * ds),
                                  np.sum(d[:, 1] / dt * dc), np.sum(d[:, 1] / dt * ds)])
    return co


def efd_normal(co):
    a1, b1, c1, d1 = co[0]
    th1 = 0.5 * np.arctan2(2 * (a1 * b1 + c1 * d1), a1**2 - b1**2 + c1**2 - d1**2)
    out = co.copy()
    for i in range(co.shape[0]):
        r = np.array([[co[i, 0], co[i, 1]], [co[i, 2], co[i, 3]]]) @ np.array(
            [[np.cos((i + 1) * th1), -np.sin((i + 1) * th1)], [np.sin((i + 1) * th1), np.cos((i + 1) * th1)]])
        out[i] = r.flatten()
    psi1 = np.arctan2(out[0, 2], out[0, 0])
    R = np.array([[np.cos(psi1), np.sin(psi1)], [-np.sin(psi1), np.cos(psi1)]])
    for i in range(co.shape[0]):
        out[i] = (R @ out[i].reshape(2, 2)).flatten()
    return out / np.abs(out[0, 0])


# ============================================================ HU VE SHAPE CONTEXT
def hu(m):
    h = cv2.HuMoments(cv2.moments(m.astype(np.uint8), binaryImage=True)).flatten()
    h[6] = abs(h[6])                                   # yansımaya göre değişmez
    return -np.sign(h) * np.log10(np.abs(h) + 1e-30)


def sc_histogram(p, nr=5, nt=12):
    D = cdist(p, p); ort = D[D > 0].mean()
    r = np.log(np.maximum(D / ort, 1e-12))
    th = np.arctan2(p[None, :, 1] - p[:, None, 1], p[None, :, 0] - p[:, None, 0]) % (2 * np.pi)
    rb = np.linspace(np.log(0.125), np.log(2.0), nr + 1)
    ri = np.digitize(r, rb) - 1
    ti = np.minimum((th / (2 * np.pi) * nt).astype(int), nt - 1)
    H = np.zeros((len(p), nr * nt))
    ok = (ri >= 0) & (ri < nr) & ~np.eye(len(p), dtype=bool)
    for i in range(len(p)):
        np.add.at(H[i], ri[i][ok[i]] * nt + ti[i][ok[i]], 1)
    return H / np.maximum(H.sum(1, keepdims=True), 1)


def sc_uzaklik(Ha, Hb):
    s = Ha[:, None, :] + Hb[None, :, :]
    C = 0.5 * np.sum(np.where(s > 0, (Ha[:, None, :] - Hb[None, :, :])**2 / np.where(s > 0, s, 1), 0), axis=2)
    i, j = linear_sum_assignment(C)
    return C[i, j].mean()


def sc_satir(i, H, Ha):
    """i. figürün kendisinden sonraki bütün figürlerle SC uzaklıkları (ayna dahil en küçüğü)."""
    return np.array([min(sc_uzaklik(H[i], H[j]), sc_uzaklik(H[i], Ha[j])) for j in range(i + 1, len(H))])


def sc_tam_satir(i, H, Ha):
    """i. figürün bütün figürlerle SC uzaklıkları (kendisiyle 0)."""
    def d(a, b):                       # sabit sıra: küçük indeks önce (tam çalıştırmayla aynı)
        return min(sc_uzaklik(H[a], H[b]), sc_uzaklik(H[a], Ha[b]))
    return np.array([0.0 if j == i else (d(i, j) if i < j else d(j, i)) for j in range(len(H))])


def dosya_imzasi(yol):
    with open(yol, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def havuza_yaz(tur, ids, imza, D, hazir):
    yol = os.path.join(CIKTI, f"havuz_{tur}.npz")
    np.savez(yol + ".tmp.npz", ids=ids, imza=imza, D=D, hazir=hazir)
    os.replace(yol + ".tmp.npz", yol)


def havuzdan_al(tur, ids, imza, n):
    """Önceki çalıştırmalardan figür bazında sonuçları alır. Maskesi değişmeyen figürlerin
    değerleri yeniden kullanılır; yeni ya da maskesi değişen figürler hesaplanacak olarak işaretlenir."""
    gen = n if tur == "sc" else 768
    D = np.zeros((n, gen)); hazir = np.zeros(n, bool)
    yol = os.path.join(CIKTI, f"havuz_{tur}.npz")
    eski = None
    if os.path.exists(yol):
        z = np.load(yol, allow_pickle=True)
        eski = (list(z["ids"]), list(z["imza"]), z["D"], z["hazir"])
    else:                                   # ilk kez: önceki tam çalıştırmanın ara kayıtlarından kur
        csvy = os.path.join(CIKTI, "figurler_analiz.csv")
        aday = sorted(glob.glob(os.path.join(CIKTI, f"ara_{tur}_*.npz")), key=os.path.getmtime)
        if aday and os.path.exists(csvy):
            z = np.load(aday[-1]); zaman = os.path.getmtime(aday[-1])
            eids = list(pd.read_csv(csvy, encoding="utf-8-sig").figur_id)
            M = z["D"] if tur == "sc" else np.hstack([z["Z"], z["ZG"]])
            tamam = (int(z["i"]) == len(eids)) if tur == "sc" else True
            if tamam and M.shape[0] == len(eids):
                yolu = dict(zip(ids, range(len(ids))))
                eimza, ehazir = [], []
                for e in eids:              # maske dosyası o kayıttan sonra değiştiyse güvenme
                    k = yolu.get(e)
                    ok = k is not None and os.path.getmtime(os.path.join(MASKE_DIR, e + ".png")) <= zaman
                    eimza.append(imza[k] if ok else ""); ehazir.append(ok)
                eski = (eids, eimza, M, np.array(ehazir))
    if eski is None:
        return D, hazir
    eids, eimza, M, ehazir = eski
    konum = {e: k for k, e in enumerate(eids)}
    es = np.array([konum.get(i, -1) for i in ids])
    gecerli = np.array([k >= 0 and ehazir[k] and eimza[k] == im for k, im in zip(es, imza)])
    hazir[:] = gecerli
    g = np.where(gecerli)[0]
    if tur == "sc":
        D[np.ix_(g, g)] = M[np.ix_(es[g], es[g])]
        hazir[:] = gecerli          # satırı tam olanlar; yeni figürlerin satırları hesaplanacak
    else:
        D[g] = M[es[g]]
    return D, hazir


# ============================================================ GÖRÜNÜM (iç ayrıntı) KESİTLERİ
def gorunum_kesiti(satir, maske):
    """Siluet kalıbıyla figürü fotoğraftan keser: gri ton, CLAHE kontrast eşitleme, arka plan orta gri.
    Böylece taş/deri/boya farkı azaltılır, yüz-sakal-başlık-giysi ayrıntısı kalır."""
    yol = satir.gorsel
    if not yol or not os.path.exists(yol):
        return None
    img = cv2.imdecode(np.fromfile(yol, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None
    o = satir.olcek
    if o < 1:
        img = cv2.resize(img, None, fx=o, fy=o, interpolation=cv2.INTER_AREA)
    x0, y0 = int(round(satir.x0 * o)), int(round(satir.y0 * o))
    h, w = maske.shape[0] - 20, maske.shape[1] - 20          # maskeler 10 px kenar boşluklu kaydedildi
    kes = np.full((h + 20, w + 20), 128, np.uint8)
    parca = img[max(y0, 0):y0 + h, max(x0, 0):x0 + w]
    kes[10:10 + parca.shape[0], 10:10 + parca.shape[1]] = parca
    kes = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(kes)
    kes[~maske] = 128
    return kes


# ============================================================ DINOv2
def dino_gommeleri(maskeler, gorunumler=None):
    try:
        import torch
    except ImportError:
        yaz("DINOv2 atlandı: torch kurulu değil.")
        return None
    model = torch.hub.load("facebookresearch/dinov2", "dinov2_vits14").eval()
    ort = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1)
    ss = torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
    z = []
    with torch.no_grad():
        for m in maskeler:
            ys, xs = np.where(m)
            k = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            h, w = k.shape; s = max(h, w)
            if gorunumler is None:
                kare = np.zeros((s, s), bool); kare[(s - h)//2:(s - h)//2 + h, (s - w)//2:(s - w)//2 + w] = k
                img = cv2.resize((~kare).astype(np.float32), (224, 224), interpolation=cv2.INTER_AREA)
            else:
                g = gorunumler[len(z)]
                if g is None:
                    z.append(np.full(384, np.nan)); continue
                g = g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
                kare = np.full((s, s), 128, np.uint8); kare[(s - h)//2:(s - h)//2 + h, (s - w)//2:(s - w)//2 + w] = g
                img = cv2.resize(kare, (224, 224), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
            x = torch.from_numpy(np.stack([img] * 3)).float()
            x = ((x - ort) / ss)[None]
            e = model(torch.cat([x, torch.flip(x, dims=[3])]))      # kendisi ve aynası
            e = torch.nn.functional.normalize(e, dim=1).mean(0)
            z.append(torch.nn.functional.normalize(e, dim=0).numpy())
    return np.array(z)


# ============================================================ TANIMLAYICILAR (önbellekli)
def tanimlayicilar(df):
    anahtar = hashlib.md5(("|".join(df.figur_id) + str(K_NOKTA)).encode()).hexdigest()[:10]
    onbellek = os.path.join(CIKTI, f"onbellek_{anahtar}.npz")
    if os.path.exists(onbellek):
        z = np.load(onbellek, allow_pickle=True)
        yaz(f"Tanımlayıcılar önbellekten okundu ({onbellek}).")
        return {k: z[k] for k in z.files}
    t0 = time.time()
    maskeler = [maske_oku(y) for y in df.yol]
    konturlar = [dis_hat(m) for m in maskeler]
    E = np.array([efd_normal(efd(c, MAKS_HARMONIK)) for c in konturlar])
    Ea = np.array([efd_normal(efd(ayna(c), MAKS_HARMONIK)) for c in konturlar])
    HU = np.array([hu(m) for m in maskeler])
    out = {"E": E, "Ea": Ea, "HU": HU}
    ids = np.array(df.figur_id)
    imza = np.array([dosya_imzasi(y) for y in df.yol])
    if SHAPE_CONTEXT:
        yaz(f"Shape context hesaplanıyor ({len(df)} figür)...")
        idx = np.linspace(0, K_NOKTA, SC_NOKTA, endpoint=False).astype(int)
        H = [sc_histogram(c[idx]) for c in konturlar]
        Ha = [sc_histogram(ayna(c)[idx]) for c in konturlar]
        n = len(df)
        D, hazir = havuzdan_al("sc", ids, imza, n)
        yeni = np.where(~hazir)[0]
        yaz(f"  Shape context: {hazir.sum()} figür önceki hesaptan alındı, {len(yeni)} figür hesaplanacak.")
        try:
            from joblib import Parallel, delayed
            paralel = Parallel(n_jobs=-1)
        except Exception:
            paralel = None
        BLOK = 4 * (os.cpu_count() or 1)
        for b0 in range(0, len(yeni), BLOK):
            sat = list(yeni[b0:b0 + BLOK])
            if paralel is not None:
                try:
                    sonuc = paralel(delayed(sc_tam_satir)(i, H, Ha) for i in sat)
                except Exception as e:
                    yaz(f"Paralel çalışma başarısız ({e}); tek çekirdekle devam ediliyor.")
                    paralel = None
                    sonuc = [sc_tam_satir(i, H, Ha) for i in sat]
            else:
                sonuc = [sc_tam_satir(i, H, Ha) for i in sat]
            for i, r in zip(sat, sonuc):
                D[i, :] = r; D[:, i] = r; hazir[i] = True
            havuza_yaz("sc", ids, imza, D=D, hazir=hazir)
            print(f"  SC {min(b0 + BLOK, len(yeni))}/{len(yeni)} yeni figür  ({time.time()-t0:.0f} sn)", flush=True)
        out["D_SC"] = D
    if DINO:
        Zh, hazir = havuzdan_al("dino", ids, imza, len(df))
        yeni = np.where(~hazir)[0]
        yaz(f"  DINO/görünüm: {hazir.sum()} figür önceki hesaptan alındı, {len(yeni)} figür hesaplanacak.")
        if len(yeni):
            ms = [maskeler[i] for i in yeni]
            Z = dino_gommeleri(ms)
            if Z is not None:
                gor = [gorunum_kesiti(df.iloc[i], maskeler[i]) for i in yeni]
                yaz(f"Görünüm kesiti: {sum(g is not None for g in gor)}/{len(gor)} figürün fotoğrafı bulundu.")
                ZG = dino_gommeleri(ms, gor)
                Zh[yeni, :384] = Z; Zh[yeni, 384:] = ZG; hazir[yeni] = True
                havuza_yaz("dino", ids, imza, D=Zh, hazir=hazir)
        if hazir.all():
            out["Z"] = Zh[:, :384]; out["ZG"] = Zh[:, 384:]
    np.savez_compressed(onbellek, **out)
    yaz(f"Tanımlayıcılar hesaplandı ({time.time()-t0:.0f} sn).")
    return out


def harmonik_sec(E):
    """Birleşik derlemde harmonik başına güç. Boyut normalleştirmesinden sonra 1. harmonik sabit
    (a1 = 1) ve biçim değil boyut bilgisi taşıdığı için güç toplamına katılmaz; N, 2. harmonikten
    başlayan kümülatif gücün GUC_ESIGI'ne ulaştığı en küçük değerdir."""
    P = 0.5 * np.sum(E**2, axis=2).sum(0)
    c = np.cumsum(P[1:]) / P[1:].sum()
    return int(np.argmax(c >= GUC_ESIGI) + 2)


def harmonik_sec_kayitli(E):
    """Kayıtlı (v1.1) kural: 1. harmonik DAHİL kümülatif güç >= GUC_ESIGI. Duyarlılık analizi için."""
    P = 0.5 * np.sum(E**2, axis=2).sum(0)
    c = np.cumsum(P) / P.sum()
    return int(np.argmax(c >= GUC_ESIGI) + 1)


def efd_uzaklik(T, N):
    V = efd_varyantlar(T, N)
    D = np.min([cdist(V[0], v) for v in V], axis=0)
    D = np.minimum(D, D.T); np.fill_diagonal(D, 0)
    return D


def efd_varyantlar(T, N):
    """Her figür için 4 eşdeğer gösterim: kendisi, ayna görüntüsü ve normalleştirmenin 180° belirsizliği
    (n. harmonik (-1)^(n+1) ile çarpılır). Uzaklık bu gösterimler arasındaki en küçük değerdir."""
    s = np.array([(-1) ** n for n in range(N)])[None, :, None]
    E, Ea = T["E"][:, :N], T["Ea"][:, :N]
    return [x.reshape(len(E), -1) for x in (E, E * s, Ea, Ea * s)]


def uzaklik_matrisleri(T, N):
    V = efd_varyantlar(T, N)
    D = {"EFD": np.min([cdist(V[0], v) for v in V], axis=0)}
    D["EFD"] = np.minimum(D["EFD"], D["EFD"].T)
    hz = (T["HU"] - T["HU"].mean(0)) / T["HU"].std(0)
    D["Hu"] = squareform(pdist(hz))
    if "D_SC" in T:
        D["SC"] = T["D_SC"]
    if "Z" in T:
        D["DINO"] = 1 - T["Z"] @ T["Z"].T
    if "ZG" in T and not np.isnan(T["ZG"]).all():
        ZG = np.nan_to_num(T["ZG"])
        D["GORUNUM"] = 1 - ZG @ ZG.T                     # iç ayrıntı (yüz, sakal, başlık, giysi)
    for k in D:
        np.fill_diagonal(D[k], 0)
    return D


# ============================================================ İSTATİSTİK
def holm(p):
    p = np.asarray(p, float); o = np.argsort(p); m = len(p)
    adj = np.maximum.accumulate((m - np.arange(m)) * p[o])
    out = np.empty(m); out[o] = np.minimum(adj, 1); return out


def permanova(D, etiket, B=999):
    etiket = np.asarray(etiket); N = len(etiket); g = len(set(etiket))
    D2 = D**2
    def F(e):
        ssw = sum(D2[np.ix_(e == l, e == l)].sum() / 2 / (e == l).sum() for l in set(e))
        sst = D2.sum() / 2 / N
        return ((sst - ssw) / (g - 1)) / (ssw / (N - g))
    f0 = F(etiket)
    sy = sum(F(rng.permutation(etiket)) >= f0 for _ in range(B))
    return f0, (1 + sy) / (B + 1)


def oran_testi(D, df, kg, lh, cj, B=B_PERM):
    """R = d(KG,LH)/d(KG,Cj); LH ile Cj etiketleri eser düzeyinde karıştırılır (vektörel)."""
    m = D[np.ix_(kg, np.r_[lh, cj])].mean(0)          # her LH/Cj figürünün KG'ye ortalama uzaklığı
    eserler = df.eser.values[np.r_[lh, cj]]
    ad, ei = np.unique(eserler, return_inverse=True)
    S = np.bincount(ei, weights=m, minlength=len(ad)); C = np.bincount(ei, minlength=len(ad)).astype(float)
    lh_eser = np.isin(ad, np.unique(df.eser.values[lh])); n_lh = lh_eser.sum()
    def R(P):                                           # P: (b, eser) mantıksal; True = LH
        P = P.astype(float)
        return (P @ S / (P @ C)) / ((1 - P) @ S / ((1 - P) @ C))
    r0 = R(lh_eser[None])[0]
    say = 0
    for parca in range(0, B, 2000):
        b = min(2000, B - parca)
        P = np.argsort(rng.random((b, len(ad))), axis=1) < n_lh
        say += int(np.sum(R(P) <= r0))
    return r0, (1 + say) / (B + 1)


def oran_bootstrap(D, df, kg, lh, cj, B=B_BOOT):
    def eser_ornek(idx):
        e = df.eser.values[idx]; ad = np.unique(e)
        sec = rng.choice(ad, len(ad), replace=True)
        return np.concatenate([idx[e == s] for s in sec])
    rs = []
    for _ in range(B):
        k, l, c = eser_ornek(kg), eser_ornek(lh), eser_ornek(cj)
        rs.append(D[np.ix_(k, l)].mean() / D[np.ix_(k, c)].mean())
    return np.percentile(rs, [2.5, 97.5])


def pcoa(D, boyut=None):
    n = len(D); J = np.eye(n) - 1 / n
    Bm = -0.5 * J @ (D**2) @ J
    w, v = np.linalg.eigh(Bm); o = np.argsort(w)[::-1]; w, v = w[o], v[:, o]
    pos = w > 1e-9
    X = v[:, pos] * np.sqrt(w[pos])
    return X if boyut is None else X[:, :boyut]


def dagilim(D, idx_list):
    X = pcoa(D)
    out = []
    for idx in idx_list:
        c = X[idx].mean(0); out.append(np.linalg.norm(X[idx] - c, axis=1))
    return out


def h4_testi(D, df, kg, lh, B=B_PERM):
    """Dağılım farkı (KG − LH): PCoA bir kez hesaplanır, eser etiketleri karıştırılır."""
    sub = np.r_[kg, lh]; X = pcoa(D[np.ix_(sub, sub)]); nk = len(kg)
    def fark(ik, il):
        zk = np.linalg.norm(X[ik] - X[ik].mean(0), axis=1); zl = np.linalg.norm(X[il] - X[il].mean(0), axis=1)
        return zk.mean() - zl.mean()
    f0 = fark(np.arange(nk), np.arange(nk, len(sub)))
    eser = df.eser.values[sub]; ad = np.unique(eser); n_k = len(set(eser[:nk]))
    say = 0; b = 0
    for _ in range(B):
        sec = np.isin(eser, rng.choice(ad, n_k, replace=False))
        ik, il = np.where(sec)[0], np.where(~sec)[0]
        if len(ik) < 3 or len(il) < 3:
            continue
        b += 1; say += fark(ik, il) <= f0
    return f0, (1 + say) / (b + 1)


# ============================================================ ŞEKİLLER
def sekiller(df, D, T, N):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    renk = {"LH": "#1f4e79", "KG": "#c00000", "EG": "#bf9000", "NA": "#548235",
            "MA": "#7030a0", "CN": "#e46c0a", "IN": "#2e75b6"}
    # 1) PCoA (EFD)
    X = pcoa(D["EFD"], 2)
    fig, ax = plt.subplots(figsize=(6.5, 5))
    for g in df.grup.unique():
        s = (df.grup == g).values
        ax.scatter(X[s, 0], X[s, 1], s=10, alpha=.7, c=renk.get(g, "grey"), label=f"{GRUP_ADI.get(g, g)} (n={s.sum()})")
    ax.set_xlabel("PCo1"); ax.set_ylabel("PCo2"); ax.legend(frameon=False, fontsize=8)
    ax.set_title("Silhouette space (EFD, principal coordinates)")
    fig.tight_layout(); fig.savefig(os.path.join(CIKTI, "sekil_pcoa_efd.png"), dpi=300); plt.close(fig)
    # 2) Grup ortalama şekilleri (EFD'den geri çizim)
    t = np.linspace(0, 1, 400)
    fig, axs = plt.subplots(1, df.grup.nunique(), figsize=(2.2 * df.grup.nunique(), 3.6), squeeze=False)
    V = [v.reshape(len(df), N, 4) for v in efd_varyantlar(T, N)]
    for ax, g in zip(axs[0], df.grup.unique()):
        idx = np.where((df.grup == g).values)[0]
        co = V[0][idx].mean(0)
        for _ in range(3):                                # her figürü ortalamaya en yakın gösterimiyle hizala
            sec = np.array([min(V, key=lambda v: np.linalg.norm(v[i] - co))[i] for i in idx])
            co = sec.mean(0)
        x = sum(co[n, 0] * np.cos(2*np.pi*(n+1)*t) + co[n, 1] * np.sin(2*np.pi*(n+1)*t) for n in range(N))
        y = sum(co[n, 2] * np.cos(2*np.pi*(n+1)*t) + co[n, 3] * np.sin(2*np.pi*(n+1)*t) for n in range(N))
        if np.ptp(x) > np.ptp(y):                          # ana eksen dikey (ayakta figür)
            x, y = -y, x
        ax.fill(x, y, color=renk.get(g, "grey")); ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(GRUP_ADI.get(g, g), fontsize=9)
    fig.tight_layout(); fig.savefig(os.path.join(CIKTI, "sekil_ortalama_sekil.png"), dpi=300); plt.close(fig)
    # 3) Rastgele siluet örnekleri (kontrol için)
    sec = rng.choice(len(df), min(40, len(df)), replace=False)
    fig, axs = plt.subplots(4, 10, figsize=(12, 6))
    for ax, i in zip(axs.flat, sec):
        ax.imshow(~maske_oku(df.yol.iloc[i]), cmap="gray"); ax.set_title(df.figur_id.iloc[i], fontsize=6); ax.axis("off")
    for ax in axs.flat[len(sec):]:
        ax.axis("off")
    fig.tight_layout(); fig.savefig(os.path.join(CIKTI, "sekil_ornek_siluetler.png"), dpi=200); plt.close(fig)


# ============================================================ ANA AKIŞ
def analiz(df, D, baslik):
    yaz(f"\n=== {baslik} ===")
    gruplar = [g for g in ["KG", "LH"] + KONTROL_GRUPLARI if (df.grup == g).any()]
    for g in gruplar:
        s = df[df.grup == g]
        yaz(f"  {g}: {len(s)} figür, {s.eser.nunique()} eser")
    if len(gruplar) >= 2:
        for k in D:
            f, p = permanova(D[k], df.grup.values, B=999)
            yaz(f"  PERMANOVA [{k}]: pseudo-F = {f:.2f}, p = {p:.4f}")
    if "KG" not in gruplar or "LH" not in gruplar:
        yaz("  H1/H4: Karagöz ya da Geç Hitit grubu yok, karşılaştırma atlandı.")
        return []
    kg = np.where(df.grup == "KG")[0]; lh = np.where(df.grup == "LH")[0]
    satirlar = []
    for k in D:
        ps, rs = [], []
        for cg in [c for c in KONTROL_GRUPLARI if c in gruplar]:
            cj = np.where(df.grup == cg)[0]
            r, p = oran_testi(D[k], df, kg, lh, cj)
            ci = oran_bootstrap(D[k], df, kg, lh, cj)
            # dengeli alt örneklemler
            nmin = min(len(kg), len(lh), len(cj))
            ra, pa = [], []
            for _ in range(N_ALT):
                a, b, c = (rng.choice(x, nmin, replace=False) for x in (kg, lh, cj))
                r2, p2 = oran_testi(D[k], df, a, b, c, B=B_PERM_ALT)
                ra.append(r2); pa.append(p2)
            satirlar.append({"uzay": k, "kontrol": cg, "R": r, "CI_alt": ci[0], "CI_ust": ci[1], "p": p,
                             "R_dengeli_medyan": np.median(ra), "p_dengeli_medyan": np.median(pa)})
            ps.append(p)
        if ps:
            for s, ph in zip(satirlar[-len(ps):], holm(ps)):
                s["p_Holm"] = ph
    tab = pd.DataFrame(satirlar)
    for _, s in tab.iterrows():
        yaz(f"  H1 [{s.uzay}] KG–LH / KG–{s.kontrol}: R = {s.R:.3f} (95% GA {s.CI_alt:.3f}–{s.CI_ust:.3f}), "
            f"p = {s.p:.4f}, p_Holm = {s.p_Holm:.4f}; dengeli medyan R = {s.R_dengeli_medyan:.3f}")
    f, p = h4_testi(D["EFD"], df, kg, lh)
    yaz(f"  H4 [EFD] dağılım farkı (KG − LH) = {f:.4f}, tek yönlü p = {p:.4f}  (H4 negatif fark bekler)")
    return satirlar


def main():
    t0 = time.time()
    yaz(f"analiz.py  {time.strftime('%Y-%m-%d %H:%M')}   tohum={TOHUM}   HIZLI={HIZLI}")
    df = figurleri_yukle()
    yaz(f"Yüklenen figür: {len(df)}  " + str(df.groupby(['grup', 'dis_hat']).size().to_dict()))
    T = tanimlayicilar(df)
    N = harmonik_sec(T["E"])
    yaz(f"Harmonik sayısı N = {N} (birleşik derlem, 1. harmonik hariç kümülatif güç ≥ %{GUC_ESIGI*100:.0f})")
    D_tum = uzaklik_matrisleri(T, N)
    df.to_csv(os.path.join(CIKTI, "figurler_analiz.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(T["E"][:, :N].reshape(len(df), -1), index=df.figur_id).to_csv(
        os.path.join(CIKTI, "efd_katsayilari.csv"), encoding="utf-8-sig")

    def alt(maske):
        i = np.where(maske)[0]
        return df.iloc[i].reset_index(drop=True), {k: v[np.ix_(i, i)] for k, v in D_tum.items()}

    # Ana analiz: tam dış hatlı figürler
    ana = (df.dis_hat == "tam").values
    d0, D0 = alt(ana)
    sekiller(d0, D0, {k: v[ana] for k, v in T.items() if k in ("E", "Ea")}, N)
    sonuc = analiz(d0, D0, "ANA ANALİZ (tam dış hat)")
    # Hitit tek başına: betimleyici
    lh = d0.grup == "LH"
    if lh.any():
        z = dagilim(D0["EFD"], [np.where(lh)[0]])[0]
        yaz(f"  LH dağılım (PCoA merkezine ort. uzaklık, EFD) = {z.mean():.4f} ± {z.std():.4f}")
        for tip, s in d0[lh].groupby("tip"):
            yaz(f"    LH tip: {tip}: {len(s)} figür")
    # Duyarlılık analizleri
    duy = {
        "(i) yalnız insan figürleri": ana & (df.tip == "İnsan").values,
        "(ii) Orthmann levhaları hariç": ana & ~df.orthmann.values,
        "(v) KG yalnız Karagöz ve Hacivat": ana & ((df.grup != "KG") | df.karakter.isin(["Karagöz", "Hacivat"])).values,
        "(vi) eksik dış hatlar dahil": np.ones(len(df), bool),
    }
    for ad, mk in duy.items():
        if mk.sum() < len(df) and mk.sum() > 10 or ad.startswith("(vi)"):
            d1, D1 = alt(mk); sonuc += [dict(s, analiz=ad) for s in analiz(d1, D1, ad)]
    # (iii) eser başına tek figür
    tek = df[ana].groupby("eser").sample(1, random_state=TOHUM).index.values
    mk = np.zeros(len(df), bool); mk[tek] = True
    d1, D1 = alt(mk); sonuc += [dict(s, analiz="(iii) eser başına bir figür") for s in analiz(d1, D1, "(iii) eser başına bir figür")]
    # (vii) kayıtlı harmonik kuralı (1. harmonik dahil)
    N0 = harmonik_sec_kayitli(T["E"])
    if N0 != N:
        ad = f"(vii) kayıtlı harmonik kuralı, N = {N0} (yalnız EFD)"
        i = np.where(ana)[0]
        d1 = df.iloc[i].reset_index(drop=True)
        D1 = {"EFD": efd_uzaklik(T, N0)[np.ix_(i, i)]}
        sonuc += [dict(s, analiz=ad) for s in analiz(d1, D1, ad)]
    if sonuc:
        pd.DataFrame(sonuc).to_csv(os.path.join(CIKTI, "sonuc_h1.csv"), index=False, encoding="utf-8-sig")
    yaz("\nH2 (jest) ve H3 (kostüm) bu betikte yok: ayrı modülde siluetlerden otomatik ölçülecek.")
    yaz(f"Toplam süre: {time.time()-t0:.0f} sn")
    with open(os.path.join(CIKTI, "rapor.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(RAPOR))
    print(f"\nÇıktılar: {CIKTI}")


if __name__ == "__main__":
    main()
