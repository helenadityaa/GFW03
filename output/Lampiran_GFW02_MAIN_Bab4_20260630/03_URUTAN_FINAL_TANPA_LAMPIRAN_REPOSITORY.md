# Urutan Final Lampiran Kode Tanpa Lampiran Repositori

Catatan: informasi repositori, `README`, `requirements.txt`, dan `run_instructions.txt` tidak perlu dijadikan lampiran utama. File tersebut cukup disimpan di lampiran digital/zip sebagai dokumen pendukung. Pada naskah, link repositori dapat ditulis di bagian metode, implementasi, atau keterangan lampiran digital.

## Lampiran A - Kode Penyaringan Data GFW Wilayah Indonesia/ZEE

File:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/filter_merge_sar_eez_indonesia.py`

Keterangan:

Lampiran ini mendukung proses penyaringan data GFW SAR Vessel Detections pada wilayah Indonesia atau ZEE Indonesia.

## Lampiran B - Kode Persiapan Data Awal

File:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/utils.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/01_audit_input_csv.py`
3. `B_Kode_Utama_Pembentukan_Dataset_GFW/02_prepare_raw_records.py`
4. `B_Kode_Utama_Pembentukan_Dataset_GFW/03_build_opensarship_structure.py`

Keterangan:

Lampiran ini mendukung audit CSV, persiapan record data, dan pembentukan struktur folder dataset.

## Lampiran C - Kode Pencarian dan Prapemrosesan Scene Sentinel-1

File:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/04_download_sentinel1_scenes_from_stac.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/05_preprocess_sentinel1_scenes.py`

Keterangan:

Lampiran ini mendukung pencarian scene Sentinel-1 melalui Microsoft Planetary Computer STAC dan validasi/prapemrosesan raster.

## Lampiran D - Kode Crop Patch SAR Kapal

File:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/06_crop_ship_chips.py`

Keterangan:

Lampiran ini mendukung transformasi koordinat geografis kapal menjadi koordinat piksel raster dan pemotongan patch SAR.

## Lampiran E - Kode Pembentukan Patch_Cal, Patch_Uint8, dan Patch_RGB

File:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/07_make_patch_cal.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/08_make_patch_uint8.py`
3. `B_Kode_Utama_Pembentukan_Dataset_GFW/09_make_patch_rgb.py`

Keterangan:

Lampiran ini mendukung prapemrosesan patch SAR menjadi `Patch_Cal`, `Patch_Uint8`, dan `Patch_RGB`.

## Lampiran F - Kode Penyusunan Metadata dan XML

File:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/10_build_dataset_metadata.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/11_build_ship_xml.py`
3. `B_Kode_Utama_Pembentukan_Dataset_GFW/12_build_metedata_xml.py`

Keterangan:

Lampiran ini mendukung penyusunan metadata dataset, `Ship.xml`, dan metadata XML.

## Lampiran G - Output Ringkasan Dataset Patch SAR GFW

File utama:

1. `D_Output_Ringkasan_Bab4/gfw_patch_counts_scene_counts_clean_v2.csv`
2. `D_Output_Ringkasan_Bab4/gfw_patch_counts_scene_counts_clean_v2.png`
3. `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_requirement_summary.csv`
4. `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_requirement_dashboard.png`
5. `D_Output_Ringkasan_Bab4/gfw_232_178_124_class_scene_size_summary.csv`
6. `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.csv`
7. `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.html`
8. `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.png`

Keterangan:

Lampiran ini mendukung angka distribusi dataset pada Bab 4, yaitu Fishing 232, Cargo 178, Passenger 124, total 534 patch pairs, dan 254 unique scenes.

## Lampiran H - Kode Tambahan Penyusunan Dataset Final

File:

1. `C_Kode_Tambahan_Dataset_Final/13_build_full_fishing_64_dataset.py`
2. `C_Kode_Tambahan_Dataset_Final/14_build_opensarship_style_metadata.py`
3. `C_Kode_Tambahan_Dataset_Final/15_enrich_metadata_with_gfw_vessels.py`
4. `C_Kode_Tambahan_Dataset_Final/16_fill_head_tail_from_sar_ais.py`
5. `C_Kode_Tambahan_Dataset_Final/17_fill_additional_head_tail_from_vh_ais.py`
6. `C_Kode_Tambahan_Dataset_Final/18_validate_fishing_head_tail_fused_wide_ais.py`
7. `C_Kode_Tambahan_Dataset_Final/19_fill_head_tail_from_gfw_sar_bearing.py`
8. `C_Kode_Tambahan_Dataset_Final/20_run_bunker_remaining_64_pipeline.py`
9. `C_Kode_Tambahan_Dataset_Final/21_build_mixed_all_64_from_final.py`
10. `C_Kode_Tambahan_Dataset_Final/22_merge_all64_with_bunker_remaining.py`
11. `C_Kode_Tambahan_Dataset_Final/23_download_passenger_50.py`
12. `C_Kode_Tambahan_Dataset_Final/24_run_passenger_130_64_from_local.py`
13. `C_Kode_Tambahan_Dataset_Final/25_merge_passenger_124_into_all64.py`
14. `C_Kode_Tambahan_Dataset_Final/26_complete_passenger_metadata_fields.py`
15. `C_Kode_Tambahan_Dataset_Final/27_build_fishing_cargo_passenger_64_no_bunker.py`
16. `C_Kode_Tambahan_Dataset_Final/28_merge_cargo_extra50_into_fcp64.py`
17. `C_Kode_Tambahan_Dataset_Final/29_update_fcp64_ais_latlon_sog_cog.py`
18. `C_Kode_Tambahan_Dataset_Final/30_retry_unresolved_ais_global_vessel_presence.py`
19. `C_Kode_Tambahan_Dataset_Final/31_retry_unresolved_ais_alternate_gfw_candidates.py`
20. `C_Kode_Tambahan_Dataset_Final/32_fill_true_champion_from_vesselfinder_current.py`

Keterangan:

Lampiran ini bersifat opsional/pendukung. Jika lampiran skripsi perlu ringkas, bagian ini cukup dimasukkan ke lampiran digital.

## Lampiran I - Catatan Kode YOLOv12

File:

1. `E_Catatan_Kode_YOLOv12/FILE_YOLOV12_YANG_DISEBUT_BAB4_TAPI_TIDAK_ADA_DI_REPO_INI.md`

Keterangan:

Lampiran ini menjelaskan bahwa file implementasi YOLOv12 yang disebut pada Bab 4 belum ada di repo `GFW02-MAIN`.

## Dokumen Pendukung Digital, Bukan Lampiran Utama

File berikut tetap boleh ada di zip, tetapi tidak perlu ditulis sebagai Lampiran A/B/C utama:

1. `A_Repositori_dan_Lingkungan/README_root.md`
2. `A_Repositori_dan_Lingkungan/README_GFW_SAR_PATCH_EEZINDO.md`
3. `A_Repositori_dan_Lingkungan/requirements.txt`
4. `A_Repositori_dan_Lingkungan/run_instructions.txt`
5. `A_Repositori_dan_Lingkungan/git_remote.txt`
6. `A_Repositori_dan_Lingkungan/git_status_short.txt`
