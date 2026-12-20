# -*- coding: utf-8 -*-
"""
uyum_hesapla.py  —  İki kodlayıcının siluetlerini karşılaştırır (IoU, Dice, EFD uzaklığı).
analiz.py ile AYNI klasörde çalıştırın. Bayram Hoca'dan gelen ikinci_cizim_sonuc.json bu klasörde olmalı.
Çıktı: uyum_raporu.txt  ve  uyum_sonuclari.csv
"""
import os, sys, json
import numpy as np, pandas as pd, cv2
from scipy.spatial.distance import cdist

KOK = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
os.chdir(KOK); sys.path.insert(0, KOK)
import analiz as A

N = 14
df = A.figurleri_yukle()
tam = df[df.dis_hat == "tam"].reset_index(drop=True)
S = json.load(open(os.path.join(KOK, "ikinci_cizim_sonuc.json"), encoding="utf-8"))


def temizle(m):
    """analiz.py ile aynı işlem: en büyük parça, iç delikler dolu."""
    n, et, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    if n > 2:
        m = et == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    k, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    d = np.zeros(m.shape, np.uint8); cv2.drawContours(d, k, -1, 1, -1)
    return d.astype(bool)


def efd_vek(m):
    c = A.dis_hat(m)
    e = A.efd_normal(A.efd(c, A.MAKS_HARMONIK))[:N]
    ea = A.efd_normal(A.efd(A.ayna(c), A.MAKS_HARMONIK))[:N]
    s = np.array([(-1) ** n for n in range(N)])[:, None]
    return [e.ravel(), (e * s).ravel(), ea.ravel(), (ea * s).ravel()]


def efd_d(v1, v2):
    return min(np.linalg.norm(v1[0] - x) for x in v2)


satir = []
for f in S["figurler"]:
    if not f["bitti"]:
        satir.append({"figur_id": f["id"], "durum": "atlandı: " + f.get("neden", "")}); continue
    r = df[df.figur_id == f["id"]].iloc[0]
    W, H = f["W"], f["H"]
    m1 = np.zeros((H, W), np.uint8)                         # İlkay'ın maskesi, fotoğraf koordinatında
    mk = A.maske_oku(r.yol).astype(np.uint8)
    o = r.olcek
    ys, xs = round(r.y0 * o) - 10, round(r.x0 * o) - 10
    a0, b0 = max(ys, 0), max(xs, 0)
    a1, b1 = min(ys + mk.shape[0], H), min(xs + mk.shape[1], W)
    m1[a0:a1, b0:b1] = mk[a0 - ys:a1 - ys, b0 - xs:b1 - xs]
    m2 = np.zeros((H, W), np.uint8)                         # Bayram Hoca'nın çizimi
    p = np.round(np.array(f["nokta"])).astype(np.int32)
    cv2.fillPoly(m2, [p], 1)
    m1, m2 = temizle(m1), temizle(m2)
    kes, bir = (m1 & m2).sum(), (m1 | m2).sum()
    satir.append({"figur_id": f["id"], "grup": r.grup, "durum": "çizildi",
                  "IoU": kes / bir, "Dice": 2 * kes / (m1.sum() + m2.sum()),
                  "EFD_uzaklik": efd_d(efd_vek(m1), efd_vek(m2))})
T = pd.DataFrame(satir)
T.to_csv(os.path.join(KOK, "uyum_sonuclari.csv"), index=False, encoding="utf-8-sig")

# Karşılaştırma ölçütü: farklı figürler arasındaki EFD uzaklıkları (tam dış hatlı bütün figürler)
V = [efd_vek(A.maske_oku(y)) for y in tam.yol]
E0 = np.array([v[0] for v in V])
D = np.min([cdist(E0, np.array([v[k] for v in V])) for k in range(4)], axis=0)
D = np.minimum(D, D.T); np.fill_diagonal(D, np.inf)
en_yakin = D.min(1)
ust = D[np.triu_indices(len(D), 1)]

c = T[T.durum == "çizildi"]
rap = [f"İki kodlayıcı siluet uyumu  (çizilen {len(c)} / {len(T)} figür)",
       f"IoU:  ortanca {c.IoU.median():.3f}  (en düşük {c.IoU.min():.3f}, ort. {c.IoU.mean():.3f})",
       f"Dice: ortanca {c.Dice.median():.3f}  (en düşük {c.Dice.min():.3f})",
       f"EFD uzaklığı (N={N}), iki kodlayıcı arası: ortanca {c.EFD_uzaklik.median():.4f}",
       f"EFD uzaklığı, farklı figürler arası: ortanca {np.median(ust):.4f}; "
       f"her figürün en yakın komşusuna: ortanca {np.median(en_yakin):.4f}",
       f"Kodlayıcılar arası farkın farklı figürler arası farka oranı: {c.EFD_uzaklik.median()/np.median(ust):.3f}",
       "", "Grup bazında IoU ortancası: " + str(c.groupby('grup').IoU.median().round(3).to_dict()),
       "", "Atlananlar: " + "; ".join(f"{a}: {b}" for a, b in zip(T[T.durum != 'çizildi'].figur_id,
                                                               T[T.durum != 'çizildi'].durum))]
open(os.path.join(KOK, "uyum_raporu.txt"), "w", encoding="utf-8").write("\n".join(rap))
print("\n".join(rap))
