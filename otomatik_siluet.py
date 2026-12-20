# -*- coding: utf-8 -*-
"""
otomatik_siluet.py  -  Gölge oyunu gruplarında TEK figürlü görsellerin siluetini SAM ile otomatik çıkarır.

Çalıştırma (Spyder, base ortamı):  %runfile C:/kodlar/bayramHoca/otomatik_siluet.py --wdir
Önce on_hesapla.py bitmiş olmalı (ön hesaplar kullanılır, görsel başına ~1 sn).

Ne yapar:
  - Tarama_Kontrol_SON.xlsx'te Dahil ve "ayakta figür sayısı = 1" olan KG, CN, IN, MA görsellerini alır.
  - Bütün görseli kutu kabul edip SAM'den 3 aday maske ister; kenara değmeyen, makul büyüklükteki
    en yüksek puanlı adayı seçer. Uygun aday yoksa görseli atlar (elle yapılmak üzere).
  - Siluetleri siluet_data\\maske'ye, kayıtları Figurler.csv ve gorsel_durum.csv'ye yazar (yontem = sam_oto).
  - Gözden geçirmek için siluet_data\\oto_kontrol_1.jpg, _2.jpg ... sayfaları üretir: her karede görsel
    ve üstünde yeşil siluet, altında numarası.

Sonra: sayfalara bakın; yanlış olanların numaralarını siluet_cikar.py'deki YENIDEN_YAP listesine yazıp
elle yapın. Tam değil de eksik (kırık, kadraj dışı) olanları bana yazın, kayıtta E yaparım.
"""
import os, time
import numpy as np
import cv2
import siluet_cikar as S

S.KAYNAK = "KONTROL"
GRUPLAR = ("KG", "CN", "IN", "MA")
# 2. geçiş (gevşek): sıkı kırpılmış müze fotoğraflarında figür kenara değebilir.
# Arka planı seçen maske dört kenarın hepsine değer; figür en fazla iki kenara değer.
KENAR_ESIK = 0.15          # maske piksellerinin en fazla %15'i kenarda
EN_FAZLA_KENAR = 2         # en fazla kaç kenara değebilir (üst/alt/sol/sağ)
ALAN_ALT, ALAN_UST = 0.01, 0.92


def kenar_payi(m):
    k = np.zeros_like(m); k[:3, :] = k[-3:, :] = k[:, :3] = k[:, -3:] = True
    return (m & k).sum() / max(m.sum(), 1)


def degen_kenar(m):
    return int(m[:3, :].any()) + int(m[-3:, :].any()) + int(m[:, :3].any()) + int(m[:, -3:].any())


def esik_maskesi(img):
    """Düz zemin için yedek yöntem: kenar şeridinin renginden belirgin biçimde farklı pikseller figürdür."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(float)
    kenar = np.concatenate([lab[:5].reshape(-1, 3), lab[-5:].reshape(-1, 3), lab[:, :5].reshape(-1, 3), lab[:, -5:].reshape(-1, 3)])
    fark = np.linalg.norm(lab - np.median(kenar, 0), axis=2)
    esik = max(20.0, np.percentile(np.linalg.norm(kenar - np.median(kenar, 0), axis=1), 75) * 3)
    m = cv2.morphologyEx((fark > esik).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return temizle(m.astype(bool))


def temizle(m):
    n, et, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    if n > 2:
        m = et == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    kont, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    d = np.zeros(m.shape, np.uint8); cv2.drawContours(d, kont, -1, 1, -1)
    return d.astype(bool)


def main():
    os.makedirs(S.MASKE_DIR, exist_ok=True); os.makedirs(S.KONTROL_DIR, exist_ok=True)
    biten = {r["no"] for r in S.csv_oku(S.GORSEL_CSV)}
    aday = [g for g in S.dahil_listesi() if g["no"][:2] in GRUPLAR and g["sayi"] == 1 and g["no"] not in biten]
    print(f"Otomatik denenecek görsel: {len(aday)}")
    tahminci = S.sam_yukle()
    if tahminci is None:
        return
    basarili, atlanan, kareler = [], [], []
    t0 = time.time()
    for i, g in enumerate(aday, 1):
        img, olcek = S.calisma_gorseli(g["yol"])
        if img is None:
            atlanan.append((g["no"], "görsel yok")); continue
        H, W = img.shape[:2]
        if not S.gomme_yukle(tahminci, g["no"]):
            tahminci.set_image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        p = int(0.02 * max(H, W))
        ms, skor, _ = tahminci.predict(box=np.array([p, p, W - p, H - p]), multimask_output=True)
        sec, yontem = None, "sam_oto"
        adaylar = [temizle(ms[j]) for j in np.argsort(-skor)] + [esik_maskesi(img)]
        for j, m in enumerate(adaylar):
            a = m.sum() / (H * W)
            if ALAN_ALT <= a <= ALAN_UST and kenar_payi(m) <= KENAR_ESIK and degen_kenar(m) <= EN_FAZLA_KENAR:
                sec = m; yontem = "sam_oto" if j < len(adaylar) - 1 else "esik_oto"; break
        if sec is None:
            atlanan.append((g["no"], "uygun maske yok")); continue
        fid = f"{g['no']}_f1"
        ys, xs = np.where(sec); x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.max()
        S.imwrite_tr(os.path.join(S.MASKE_DIR, fid + ".png"),
                     np.pad((sec[y0:y1 + 1, x0:x1 + 1] * 255).astype(np.uint8), 10))
        S.csv_ekle(S.FIGUR_CSV, S.FIGUR_ALAN, [{
            "figur_id": fid, "no": g["no"], "sira": 1, "figur_tipi": g["tip"], "dis_hat": "tam",
            "yontem": yontem, "x0": int(x0 / olcek), "y0": int(y0 / olcek), "x1": int(x1 / olcek),
            "y1": int(y1 / olcek), "alan_px": int(sec.sum()), "olcek": round(olcek, 4),
            "maske": f"maske/{fid}.png", "zaman": time.strftime("%Y-%m-%d %H:%M")}])
        S.csv_ekle(S.GORSEL_CSV, S.GORSEL_ALAN, [{"no": g["no"], "beklenen": 1, "kaydedilen": 1,
                   "durum": "otomatik", "not": "", "zaman": time.strftime("%Y-%m-%d %H:%M")}])
        ov = img.copy(); ov[sec] = (0.45 * ov[sec] + 0.55 * np.array([0, 210, 0])).astype(np.uint8)
        kont, _ = cv2.findContours(sec.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(ov, kont, -1, (0, 160, 0), max(2, int(max(H, W) / 300)))
        S.imwrite_tr(os.path.join(S.KONTROL_DIR, f"{g['no']}.jpg"), ov)
        kareler.append((g["no"], ov)); basarili.append(g["no"])
        if i % 20 == 0:
            print(f"  {i}/{len(aday)}  ({time.time()-t0:.0f} sn)")
    # gözden geçirme sayfaları: 5x6 = 30 kare
    K = 260
    for sayfa in range(0, len(kareler), 30):
        parca = kareler[sayfa:sayfa + 30]
        tuval = np.full((6 * (K + 26), 5 * K, 3), 255, np.uint8)
        for k, (no, ov) in enumerate(parca):
            h, w = ov.shape[:2]; o = (K - 8) / max(h, w)
            kucuk = cv2.resize(ov, (max(1, int(w * o)), max(1, int(h * o))), interpolation=cv2.INTER_AREA)
            r, c = divmod(k, 5); y, x = r * (K + 26), c * K
            tuval[y + 4:y + 4 + kucuk.shape[0], x + 4:x + 4 + kucuk.shape[1]] = kucuk
            cv2.putText(tuval, no, (x + 6, y + K + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2, cv2.LINE_AA)
        S.imwrite_tr(os.path.join(S.CIKTI, f"oto_kontrol_{time.strftime('%H%M')}_{sayfa // 30 + 1}.jpg"), tuval)
    print(f"\nOtomatik kaydedilen: {len(basarili)}   atlanan (elle yapılacak): {len(atlanan)}")
    for no, neden in atlanan:
        print(f"  {no}: {neden}")
    print(f"Gözden geçirme sayfaları: {S.CIKTI}\\oto_kontrol_*.jpg")


if __name__ == "__main__":
    main()
