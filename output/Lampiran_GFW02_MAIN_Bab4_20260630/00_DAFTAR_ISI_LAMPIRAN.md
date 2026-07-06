# Daftar Isi Lampiran Kode Program

Nama paket: Lampiran_GFW02_MAIN_Bab4_20260630
Repositori: https://github.com/helenadityaa/GFW02-MAIN
Tanggal penyusunan: 2026-06-30

## A. Repositori dan Lingkungan

Folder `A_Repositori_dan_Lingkungan` berisi dokumen pendukung untuk menjalankan program:

- `README_root.md`
- `README_GFW_SAR_PATCH_EEZINDO.md`
- `requirements.txt`
- `run_instructions.txt`
- `git_remote.txt`
- `git_status_short.txt`

## B. Kode Utama Pembentukan Dataset GFW

Folder `B_Kode_Utama_Pembentukan_Dataset_GFW` berisi kode yang sesuai dengan alur Bab 4, khususnya pembentukan dataset patch SAR GFW:

- `filter_merge_sar_eez_indonesia.py`
- `utils.py`
- `01_audit_input_csv.py`
- `02_prepare_raw_records.py`
- `03_build_opensarship_structure.py`
- `04_download_sentinel1_scenes_from_stac.py`
- `05_preprocess_sentinel1_scenes.py`
- `06_crop_ship_chips.py`
- `07_make_patch_cal.py`
- `08_make_patch_uint8.py`
- `09_make_patch_rgb.py`
- `10_build_dataset_metadata.py`
- `11_build_ship_xml.py`
- `12_build_metedata_xml.py`

## C. Kode Tambahan Dataset Final

Folder `C_Kode_Tambahan_Dataset_Final` berisi script tambahan `13` sampai `32` yang mendukung penyusunan dataset final, pengayaan metadata, penggabungan kelas, dan pemeriksaan data lanjutan.

Bagian ini disimpan sebagai arsip pendukung. Jika lampiran skripsi perlu dibuat ringkas, bagian utama yang paling langsung mengikuti Bab 4 adalah folder B.

## D. Output Ringkasan Bab 4

Folder `D_Output_Ringkasan_Bab4` berisi file ringkasan yang mendukung angka dan visualisasi pada Bab 4, terutama jumlah patch, jumlah scene, kebutuhan unduhan scene, dan sebaran titik/scene.

File utama:

- `gfw_patch_counts_scene_counts_clean_v2.csv`
- `gfw_patch_counts_scene_counts_clean_v2.png`
- `gfw_232_178_124_download_requirement_summary.csv`
- `gfw_232_178_124_download_requirement_dashboard.png`
- `gfw_232_178_124_class_scene_size_summary.csv`
- `gfw_232_178_124_required_scene_size_audit.csv`
- `gfw_232_178_124_required_scene_size_by_folder.csv`
- `top_fishing_scene_gfw_points.csv`
- `top_fishing_scene_gfw_points.html`
- `top_fishing_scene_gfw_points.png`
- folder `scene_overlays`

## E. Catatan Kode YOLOv12

Folder `E_Catatan_Kode_YOLOv12` berisi catatan file YOLOv12 yang disebut dalam Bab 4 tetapi tidak ditemukan pada repo lokal `GFW02-MAIN` saat paket ini dibuat.

Script YOLOv12 perlu dilampirkan dari folder atau repositori lain apabila skripsi mewajibkan lampiran lengkap untuk Subbab 4.5 sampai 4.8.
