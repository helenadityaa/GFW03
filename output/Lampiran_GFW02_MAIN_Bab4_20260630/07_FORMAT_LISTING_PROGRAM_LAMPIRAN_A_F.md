# Format Listing Program Lampiran A-F

## LAMPIRAN A

**LISTING PROGRAM A.1 Kode Penyaringan Data GFW Wilayah Indonesia**

Nama file: `filter_merge_sar_eez_indonesia.py`

Keterangan: Program ini digunakan untuk menyaring dan menggabungkan data Global Fishing Watch SAR Vessel Detections pada wilayah Indonesia atau ZEE Indonesia.

## LAMPIRAN B

**LISTING PROGRAM B.1 Kode Fungsi Utilitas Pembentukan Dataset**

Nama file: `utils.py`

Keterangan: Program ini berisi fungsi pendukung yang digunakan oleh beberapa tahap pembentukan dataset patch SAR.

**LISTING PROGRAM B.2 Kode Audit Data CSV GFW**

Nama file: `01_audit_input_csv.py`

Keterangan: Program ini digunakan untuk memeriksa kondisi awal data CSV, termasuk kolom wajib, nilai kosong, rentang waktu, dan atribut kategori kapal.

**LISTING PROGRAM B.3 Kode Persiapan Record Data GFW**

Nama file: `02_prepare_raw_records.py`

Keterangan: Program ini digunakan untuk menyiapkan record data GFW yang memenuhi kebutuhan proses pembentukan dataset.

**LISTING PROGRAM B.4 Kode Pembentukan Struktur Direktori Dataset**

Nama file: `03_build_opensarship_structure.py`

Keterangan: Program ini digunakan untuk membentuk struktur folder penyimpanan dataset patch SAR.

## LAMPIRAN C

**LISTING PROGRAM C.1 Kode Pencarian Scene Sentinel-1 melalui STAC**

Nama file: `04_download_sentinel1_scenes_from_stac.py`

Keterangan: Program ini digunakan untuk mencari dan mengunduh scene Sentinel-1 RTC berdasarkan lokasi dan waktu deteksi kapal melalui Microsoft Planetary Computer STAC.

**LISTING PROGRAM C.2 Kode Prapemrosesan Scene Sentinel-1**

Nama file: `05_preprocess_sentinel1_scenes.py`

Keterangan: Program ini digunakan untuk memvalidasi dan menyiapkan raster Sentinel-1 sebelum proses pemotongan patch SAR.

## LAMPIRAN D

**LISTING PROGRAM D.1 Kode Transformasi Koordinat dan Pemotongan Patch SAR Kapal**

Nama file: `06_crop_ship_chips.py`

Keterangan: Program ini digunakan untuk mengubah koordinat geografis kapal menjadi koordinat piksel raster dan memotong patch SAR berdasarkan posisi kapal.

## LAMPIRAN E

**LISTING PROGRAM E.1 Kode Pembentukan Patch_Cal**

Nama file: `07_make_patch_cal.py`

Keterangan: Program ini digunakan untuk membentuk patch SAR terkalibrasi dalam format numerik `float32`.

**LISTING PROGRAM E.2 Kode Pembentukan Patch_Uint8**

Nama file: `08_make_patch_uint8.py`

Keterangan: Program ini digunakan untuk mengubah patch SAR menjadi format 8-bit agar dapat digunakan untuk visualisasi dan tahap pemrosesan berikutnya.

**LISTING PROGRAM E.3 Kode Pembentukan Patch_RGB**

Nama file: `09_make_patch_rgb.py`

Keterangan: Program ini digunakan untuk membentuk citra `Patch_RGB` dari hasil `Patch_Uint8`.

## LAMPIRAN F

**LISTING PROGRAM F.1 Kode Penyusunan Metadata Dataset**

Nama file: `10_build_dataset_metadata.py`

Keterangan: Program ini digunakan untuk menyusun metadata dataset patch SAR berdasarkan manifest dari setiap tahap pemrosesan.

**LISTING PROGRAM F.2 Kode Penyusunan Ship.xml**

Nama file: `11_build_ship_xml.py`

Keterangan: Program ini digunakan untuk membentuk berkas `Ship.xml` sebagai metadata objek kapal pada dataset.

**LISTING PROGRAM F.3 Kode Penyusunan Metedata.xml**

Nama file: `12_build_metedata_xml.py`

Keterangan: Program ini digunakan untuk membentuk berkas `Metedata.xml` sebagai ringkasan metadata dataset.
