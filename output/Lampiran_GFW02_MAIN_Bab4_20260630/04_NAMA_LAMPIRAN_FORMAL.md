# Nama Lampiran Formal

Gunakan nama berikut pada bagian daftar lampiran skripsi.

## Lampiran A. Kode Program Penyaringan Data Global Fishing Watch pada Wilayah Indonesia dan ZEE Indonesia

File:

- `B_Kode_Utama_Pembentukan_Dataset_GFW/filter_merge_sar_eez_indonesia.py`

## Lampiran B. Kode Program Audit, Persiapan Data, dan Pembentukan Struktur Dataset

File:

- `B_Kode_Utama_Pembentukan_Dataset_GFW/utils.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/01_audit_input_csv.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/02_prepare_raw_records.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/03_build_opensarship_structure.py`

## Lampiran C. Kode Program Pencarian dan Prapemrosesan Scene Sentinel-1 Berbasis Microsoft Planetary Computer

File:

- `B_Kode_Utama_Pembentukan_Dataset_GFW/04_download_sentinel1_scenes_from_stac.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/05_preprocess_sentinel1_scenes.py`

## Lampiran D. Kode Program Transformasi Koordinat Geografis dan Pemotongan Patch SAR Kapal

File:

- `B_Kode_Utama_Pembentukan_Dataset_GFW/06_crop_ship_chips.py`

## Lampiran E. Kode Program Prapemrosesan Patch SAR Menjadi Patch_Cal, Patch_Uint8, dan Patch_RGB

File:

- `B_Kode_Utama_Pembentukan_Dataset_GFW/07_make_patch_cal.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/08_make_patch_uint8.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/09_make_patch_rgb.py`

## Lampiran F. Kode Program Penyusunan Metadata Dataset dan Berkas XML

File:

- `B_Kode_Utama_Pembentukan_Dataset_GFW/10_build_dataset_metadata.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/11_build_ship_xml.py`
- `B_Kode_Utama_Pembentukan_Dataset_GFW/12_build_metedata_xml.py`

## Lampiran G. Ringkasan Output Pembentukan Dataset Patch SAR Global Fishing Watch

File:

- `D_Output_Ringkasan_Bab4/gfw_patch_counts_scene_counts_clean_v2.csv`
- `D_Output_Ringkasan_Bab4/gfw_patch_counts_scene_counts_clean_v2.png`
- `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_requirement_summary.csv`
- `D_Output_Ringkasan_Bab4/gfw_232_178_124_download_requirement_dashboard.png`
- `D_Output_Ringkasan_Bab4/gfw_232_178_124_class_scene_size_summary.csv`
- `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.csv`
- `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.html`
- `D_Output_Ringkasan_Bab4/top_fishing_scene_gfw_points.png`

## Lampiran H. Kode Program Tambahan untuk Penyempurnaan Dataset Final

File:

- `C_Kode_Tambahan_Dataset_Final/13_build_full_fishing_64_dataset.py`
- `C_Kode_Tambahan_Dataset_Final/14_build_opensarship_style_metadata.py`
- `C_Kode_Tambahan_Dataset_Final/15_enrich_metadata_with_gfw_vessels.py`
- `C_Kode_Tambahan_Dataset_Final/16_fill_head_tail_from_sar_ais.py`
- `C_Kode_Tambahan_Dataset_Final/17_fill_additional_head_tail_from_vh_ais.py`
- `C_Kode_Tambahan_Dataset_Final/18_validate_fishing_head_tail_fused_wide_ais.py`
- `C_Kode_Tambahan_Dataset_Final/19_fill_head_tail_from_gfw_sar_bearing.py`
- `C_Kode_Tambahan_Dataset_Final/20_run_bunker_remaining_64_pipeline.py`
- `C_Kode_Tambahan_Dataset_Final/21_build_mixed_all_64_from_final.py`
- `C_Kode_Tambahan_Dataset_Final/22_merge_all64_with_bunker_remaining.py`
- `C_Kode_Tambahan_Dataset_Final/23_download_passenger_50.py`
- `C_Kode_Tambahan_Dataset_Final/24_run_passenger_130_64_from_local.py`
- `C_Kode_Tambahan_Dataset_Final/25_merge_passenger_124_into_all64.py`
- `C_Kode_Tambahan_Dataset_Final/26_complete_passenger_metadata_fields.py`
- `C_Kode_Tambahan_Dataset_Final/27_build_fishing_cargo_passenger_64_no_bunker.py`
- `C_Kode_Tambahan_Dataset_Final/28_merge_cargo_extra50_into_fcp64.py`
- `C_Kode_Tambahan_Dataset_Final/29_update_fcp64_ais_latlon_sog_cog.py`
- `C_Kode_Tambahan_Dataset_Final/30_retry_unresolved_ais_global_vessel_presence.py`
- `C_Kode_Tambahan_Dataset_Final/31_retry_unresolved_ais_alternate_gfw_candidates.py`
- `C_Kode_Tambahan_Dataset_Final/32_fill_true_champion_from_vesselfinder_current.py`

## Lampiran I. Catatan Ketersediaan Kode Program Implementasi YOLOv12

File:

- `E_Catatan_Kode_YOLOv12/FILE_YOLOV12_YANG_DISEBUT_BAB4_TAPI_TIDAK_ADA_DI_REPO_INI.md`

## Keterangan Tambahan

Informasi repositori, `README`, `requirements.txt`, dan `run_instructions.txt` tidak perlu menjadi lampiran utama. File tersebut cukup dicantumkan sebagai dokumen pendukung pada lampiran digital.
