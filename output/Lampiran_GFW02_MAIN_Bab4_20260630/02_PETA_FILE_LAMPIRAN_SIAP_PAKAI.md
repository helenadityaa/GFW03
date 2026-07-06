# Peta File Lampiran Siap Pakai

Gunakan urutan berikut saat menulis daftar lampiran skripsi.

## Lampiran A - Informasi Repositori dan Lingkungan Program

File yang dilampirkan:

1. `A_Repositori_dan_Lingkungan/README_root.md`
2. `A_Repositori_dan_Lingkungan/README_GFW_SAR_PATCH_EEZINDO.md`
3. `A_Repositori_dan_Lingkungan/requirements.txt`
4. `A_Repositori_dan_Lingkungan/run_instructions.txt`

Tambahan digital:

5. `A_Repositori_dan_Lingkungan/git_remote.txt`
6. `A_Repositori_dan_Lingkungan/git_status_short.txt`

## Lampiran B - Kode Penyaringan Data GFW Wilayah Indonesia/ZEE

File yang dilampirkan:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/filter_merge_sar_eez_indonesia.py`

## Lampiran C - Kode Persiapan Data Awal

File yang dilampirkan:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/utils.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/01_audit_input_csv.py`
3. `B_Kode_Utama_Pembentukan_Dataset_GFW/02_prepare_raw_records.py`
4. `B_Kode_Utama_Pembentukan_Dataset_GFW/03_build_opensarship_structure.py`

## Lampiran D - Kode Pencarian dan Prapemrosesan Scene Sentinel-1

File yang dilampirkan:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/04_download_sentinel1_scenes_from_stac.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/05_preprocess_sentinel1_scenes.py`

## Lampiran E - Kode Crop Patch SAR Kapal

File yang dilampirkan:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/06_crop_ship_chips.py`

## Lampiran F - Kode Pembentukan Patch_Cal, Patch_Uint8, dan Patch_RGB

File yang dilampirkan:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/07_make_patch_cal.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/08_make_patch_uint8.py`
3. `B_Kode_Utama_Pembentukan_Dataset_GFW/09_make_patch_rgb.py`

## Lampiran G - Kode Penyusunan Metadata dan XML

File yang dilampirkan:

1. `B_Kode_Utama_Pembentukan_Dataset_GFW/10_build_dataset_metadata.py`
2. `B_Kode_Utama_Pembentukan_Dataset_GFW/11_build_ship_xml.py`
3. `B_Kode_Utama_Pembentukan_Dataset_GFW/12_build_metedata_xml.py`

## Lampiran H - Output Ringkasan Dataset GFW

File yang dilampirkan:

1. `D_Output_Ringkasan_Bab4/gfw_patch_counts_scene_counts_clean_v2.csv`
2. `D_Output_Ringkasan_Bab4/gfw_patch_counts_scene_counts_clean_v2.png`
3. `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_requirement_summary.csv`
4. `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_requirement_dashboard.png`
5. `D_Output_Ringkasan_Bab4/gfw_232_178_124_class_scene_size_summary.csv`
6. `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.csv`
7. `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.html`
8. `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.png`

Tambahan digital:

9. `D_Output_Ringkasan_Bab4/GFW_SAR_EEZ_Indonesia_202602_202603.csv`
10. `D_Output_Ringkasan_Bab4/gfw_232_178_124_required_scene_size_audit.csv`
11. `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_preprocess_scene_audit.csv`
12. `D_Output_Ringkasan_Bab4/scene_overlays/`

## Lampiran I - Kode Tambahan Penyusunan Dataset Final

File yang dilampirkan jika dosen meminta seluruh proses tambahan:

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

## Lampiran J - Catatan Kode YOLOv12

File yang dilampirkan:

1. `E_Catatan_Kode_YOLOv12/FILE_YOLOV12_YANG_DISEBUT_BAB4_TAPI_TIDAK_ADA_DI_REPO_INI.md`

## File YOLOv12 yang Perlu Ditambahkan Kalau Ada di Folder Lain

Jika kamu punya file YOLOv12 di folder lain, susun setelah Lampiran J seperti ini:

1. `labels.py`
2. `prepare_data.py`
3. `validate_dataset.py`
4. `check_labels.py`
5. `train_yolo.py`
6. `compare_experiments.py`
7. `evaluate_test.py`
8. `prepare_opensarship_patchcal_test.py`
9. `predict_yolo.py`
10. `analyze_yolo_prediction_characteristics.py`
11. `make_final_report_tables.py`
