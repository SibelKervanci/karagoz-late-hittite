# -*- coding: utf-8 -*-
"""
on_hesapla.py  -  SAM'in her görsel için yaptığı uzun hesabı GECE önceden yapar.
Ertesi gün siluet_cikar.py görselleri beklemeden ve daha isabetli modelle (vit_l) açar.

Çalıştırma (Spyder, akşam, bilgisayarı açık bırakarak):
    %runfile C:/kodlar/bayramHoca/on_hesapla.py --wdir
İlk çalıştırmada vit_l modeli (1,2 GB) bir kez iner.
Süre: işlemcide görsel başına ~20-60 sn; 300 görsel ~2-5 saat. Yarıda kesilirse
tekrar çalıştırınca kaldığı yerden devam eder. Bilgisayarın uyku moduna girmemesine dikkat edin.
"""
import os, time
import numpy as np
import cv2
import siluet_cikar as S

def main():
    os.makedirs(S.GOMME_DIR, exist_ok=True)
    liste = S.dahil_listesi()
    bitti = {r["no"] for r in S.csv_oku(S.GORSEL_CSV)}
    hedef = [g for g in S.rastgele_sira(liste) if g["no"] not in bitti
             and not os.path.exists(os.path.join(S.GOMME_DIR, g["no"] + ".npz"))]
    print(f"Model: {S.MODEL}   hazırlanacak görsel: {len(hedef)}")
    tahminci = S.sam_yukle()
    if tahminci is None:
        return
    t0 = time.time()
    for i, g in enumerate(hedef, 1):
        img, _ = S.calisma_gorseli(g["yol"])
        if img is None:
            print(f"  {g['no']}: görsel yok"); continue
        tahminci.set_image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        np.savez(os.path.join(S.GOMME_DIR, g["no"] + ".npz"),
                 features=tahminci.features.cpu().numpy(),
                 original_size=np.array(tahminci.original_size),
                 input_size=np.array(tahminci.input_size))
        gecen = time.time() - t0
        print(f"  [{i}/{len(hedef)}] {g['no']}  ~{gecen/i:.0f} sn/görsel, kalan ~{gecen/i*(len(hedef)-i)/60:.0f} dk")
    print("Bitti.")

if __name__ == "__main__":
    main()
