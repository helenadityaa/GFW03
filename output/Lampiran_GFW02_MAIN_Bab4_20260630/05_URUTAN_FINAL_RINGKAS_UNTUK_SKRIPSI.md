# Urutan Final Ringkas untuk Daftar Lampiran Skripsi

Gunakan versi ini jika lampiran skripsi ingin dibuat ringkas dan formal. Lampiran difokuskan pada kode program utama yang langsung mendukung pembentukan dataset patch SAR GFW pada Bab 4.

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

## File yang Tidak Perlu Masuk Daftar Lampiran Utama

File output ringkasan seperti `gfw_patch_counts_scene_counts_clean_v2.csv`, grafik PNG, HTML peta, dan CSV audit sebaiknya tidak dijadikan lampiran utama karena sudah berfungsi sebagai data/hasil pendukung. File tersebut cukup disimpan di lampiran digital apabila dosen atau penguji ingin menelusuri hasil proses.

Kode tambahan `13` sampai `32` juga tidak perlu masuk daftar lampiran utama jika tidak dibahas satu per satu pada Bab 4. File tersebut cukup dianggap sebagai arsip pendukung penyempurnaan dataset final.

Jika kode YOLOv12 tersedia di folder lain, kode tersebut dapat dibuat sebagai lampiran terpisah setelah Lampiran F. Jika tidak tersedia, jangan menjadikan catatan ketidaktersediaan kode sebagai lampiran formal pada naskah.
