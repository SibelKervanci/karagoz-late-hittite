# Data dictionary

The code and the two working spreadsheets keep their original Turkish names because the scripts refer to them. The CSV files in `data_csv/` are English-labelled copies of the same tables. Free-text notes (`note_tr`, `auto_reason_tr`, `coder2_note_tr`) are in Turkish.

## Group codes

| Code | Group |
|---|---|
| LH (record ids HM…) | Late Hittite reliefs |
| KG | Karagöz shadow figures |
| EG | Egyptian reliefs |
| NA | Neo-Assyrian reliefs |
| CN | Chinese shadow figures |
| IN | Indian shadow figures |
| MA | Egyptian/Mamluk shadow figures (Kahle 1910) |
| BELIRSIZ | shadow figures of unknown origin (assigned to a group or excluded) |

## Exclusion codes (first applicable code)

| Code | Meaning |
|---|---|
| Ç | drawing or reconstruction, not a photograph |
| G | general view, plan, site photograph; multi-figure scene panel (IN) |
| S | sculpture in the round |
| Y | inscription or text page only |
| M | ornament, plant, architecture, scenery |
| H | animal or four-legged composite |
| O | seated, mounted or chariot-borne figure |
| K | too fragmentary; outline not legible |
| T | further photograph of an object already included |
| D | outside period (LH: Empire period or undated; NA: outside 9th–7th c. BCE; EG: after 332 BCE) |
| N | Karagöz: 20th-century character outside the classical repertoire |
| F | shadow-play groups: object outside the study frame (non-shadow puppet, European print, Greek Karagiozis, modern) |

Full definitions: `protocol/Screening_protocol_v1.2.pdf`.

## Screening tables (`data_csv/screening_*.csv`)

| Column | Meaning |
|---|---|
| record_id | image identifier (HM0001…, KG0001…) |
| site / source / title / caption_credit / date / licence | source metadata as harvested |
| orthmann_no | Orthmann (1971) catalogue number (LH) |
| auto_suggestion, auto_code, auto_confidence, auto_reason_tr | keyword-based suggestion shown to coder 1 (LH only) |
| decision | include / exclude (final, after consensus and silhouette-stage checks) |
| exclusion_code | see above |
| figure_type | human; wingless composite; winged, bird/animal-headed; winged, human-headed; other supernatural |
| n_standing_figures | standing figures counted at screening |
| karagoz_character | Karagöz group only |
| attribute_set_H3 | head and garment visible (registered attribute set; not used in the final analysis) |
| note_tr | coder notes; reclassifications are recorded here with date ("Siluet aşamasında düzeltildi" = corrected at silhouette stage) |
| source_key, image_path | source identifier and local image path |

`screening_late_hittite_before_consensus.csv` is the first coder's coding before the 25 disagreements were resolved (used for kappa). `second_coder_*.csv` are the independent codings of the second coder. `disagreements_late_hittite.csv` lists the 25 Late Hittite disagreements; their joint decisions are in the final screening table (note "Uyuşmazlık ortak kararı").

## Silhouettes (`siluet_data/`)

`Figurler.csv`, one row per outlined figure:

| Column | Meaning |
|---|---|
| figur_id | figure id = record id + `_f` + number |
| no | record id |
| figur_tipi | figure type |
| dis_hat | outline: `tam` complete, `eksik` incomplete |
| yontem | method: `sam` interactive, `sam_oto` / `esik_oto` automatic proposal (reviewed), `elle` manual polygon |
| x0, y0, x1, y1 | bounding box in original image pixels |
| olcek | scale factor applied before outlining |
| alan_px | mask area in pixels |
| maske | mask file name |

`maske.zip`: binary PNG masks (255 = figure), cropped to the bounding box with a 10-pixel margin.

## Results (`analiz_cikti/`)

| File | Content |
|---|---|
| rapor.txt | full report: sample sizes, PERMANOVA, H1 ratios for all distances, H4, sensitivity analyses |
| sonuc_h1.csv | `uzay` distance (EFD, Hu, SC, DINO, GORUNUM = appearance), `kontrol` control group, `R` ratio, `CI_alt`/`CI_ust` 95% CI, `p`, `p_Holm`, balanced-subsample medians, `analiz` sensitivity analysis (empty = main) |
| efd_katsayilari.csv | normalised EFD coefficients (14 harmonics) per figure |
| figurler_analiz.csv | figures entering the analysis with group, outline status, type, monument |
| sekil_*.png | figures |
| run1_before_indian_check/ | first full run, before 14 Indian images were excluded (see article, "Deviations from the registered protocol") |

## Script names

| Script | English |
|---|---|
| analiz.py | analysis |
| siluet_cikar.py | silhouette extraction tool |
| otomatik_siluet.py | automatic silhouettes |
| on_hesapla.py | pre-compute embeddings |
| kaplama_kontrol.py | overlay check sheets |
| ikinci_cizim_hazirla.py / uyum_hesapla.py | prepare second outlining / compute agreement |
| tarama_olustur.py, kontrol_tarama_olustur.py | build screening sheets |
| onizleme_ekle.py | add thumbnails to sheets |
| tekrar_bul.py | find duplicates |
| *_indir.py, hm_scraper.py, ritter_levha.py, orthmann_*.py | download / extract source images |
| vam_yeniden_grupla.py | regroup V&A records |
