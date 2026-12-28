# Karagöz and Late Hittite figures: screening data, silhouettes and analysis code
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25482927.svg)](https://doi.org/10.5281/zenodo.25482927)
Data and code for:

> Bozhüyük, B., Kervancı, İ. S. *Are Karagöz shadow-play figures statistically closer in form to Late Hittite reliefs than to other ancient and shadow-play traditions?* Submitted to *Journal of Archaeological Science*.

Screening protocol (pre-registered on OSF): https://doi.org/10.17605/OSF.IO/C8AYZ — full text of v1.2 in `protocol/`.

## What is here

| Folder / file | Content |
|---|---|
| `Tarama_HM_ANA.xlsx` | Late Hittite screening: one row per image, decision, exclusion code, figure counts, notes, source URL and credit. Preview images removed. |
| `Tarama_Kontrol_SON.xlsx` | Karagöz and control-group screening (sheets KG, EG, NA, CN, IN, MA, BELIRSIZ). Preview images removed. |
| `data_csv/` | English-labelled CSV copies of the screening tables, the second coders' independent codings, the Late Hittite disagreements and the sample used for the second-outliner check. Column meanings and codes: `DATA_DICTIONARY.md`. |
| `siluet_data/Figurler.csv` | One row per outlined figure: figure id, image, bounding box, scale, complete/incomplete outline, method. |
| `siluet_data/maske.zip` | Binary silhouette masks (PNG), one per figure. Unzip into `siluet_data/maske/` before running the code. |
| `analiz_cikti/` | Analysis report (`rapor.txt`), result tables (`sonuc_h1.csv`, `efd_katsayilari.csv`, `figurler_analiz.csv`) and figures. |
| `protocol/` | Screening protocol, versions 1.0–1.2 with change log. |
| `*.py` | Code (see below). File names, comments and console messages are in Turkish; `DATA_DICTIONARY.md` gives English equivalents. |

**Source photographs are not included**; their copyright belongs to the archives and museums. Every record lists the source page or image URL, and the harvesting scripts below can download them again.

## Pipeline

All scripts expect to be run from this folder (they use their own folder as working directory).

| Step | Script | Purpose |
|---|---|---|
| 1. Harvest | `hm_scraper.py`, `eksikleri_indir.py` | Hittite Monuments archive images and captions (rate-limited) |
| | `orthmann_cikar.py`, `orthmann_gorseller.py` | Plates and captions from Orthmann (1971) |
| | `kontrol_indir.py`, `berlin_indir.py`, `europeana_indir.py`, `kahle_indir.py`, `ritter_levha.py`, `vam_yeniden_grupla.py` | Karagöz and control-group records (Met, V&A, SMB, Europeana, Kahle 1910, Ritter) |
| | `tekrar_bul.py` | Duplicate detection (checksums and perceptual hashes) |
| 2. Screening sheets | `tarama_olustur.py`, `onizleme_ekle.py`, `kontrol_tarama_olustur.py` | Build the screening workbooks |
| 3. Silhouettes | `on_hesapla.py` | Pre-compute Segment Anything (ViT-L) image embeddings |
| | `siluet_cikar.py` | Interactive outlining tool (SAM box prompt + brush/fill/polygon correction) |
| | `otomatik_siluet.py` | Automatic proposals for single figures on plain ground (reviewed by hand) |
| | `kaplama_kontrol.py` | Contact sheets of masks over photographs for visual checking |
| 4. Analysis | `analiz.py` | EFD, Hu, shape context, DINOv2 (silhouette and appearance), PERMANOVA, distance-ratio tests, H4, sensitivity analyses |
| 5. Reliability | `ikinci_cizim_hazirla.py`, `uyum_hesapla.py` | Independent second outlining of a random sample and agreement (IoU, Dice, EFD distance) |

To reproduce the statistics from the released masks, run `analiz.py`. The appearance analysis also needs the source photographs at the paths recorded in `Figurler.csv`; without them that step is skipped. Random seed 2026 throughout.

## Requirements

Python 3.13; see `requirements.txt`. Segment Anything checkpoint `sam_vit_l_0b3195.pth` (for outlining only) from https://github.com/facebookresearch/segment-anything. DINOv2 weights are downloaded automatically through `torch.hub`.

## Licences

Code: MIT (`LICENSE`). Data (screening tables, masks, results): CC BY-NC 4.0 (`LICENSE-DATA.md`), because part of the source material is available for non-commercial use only.

## Citation

Please cite the article and this archive (see `CITATION.cff`).
