# Catatan Kesesuaian Lampiran dengan Bab 4

Paket lampiran ini disusun berdasarkan repositori `GFW02-MAIN` dan isi Bab 4 skripsi.

## Bagian yang sudah sesuai dengan Bab 4

Kode pada folder `B_Kode_Utama_Pembentukan_Dataset_GFW` sesuai dengan alur pembentukan dataset patch SAR GFW pada Bab 4:

1. penyaringan data GFW wilayah Indonesia/ZEE Indonesia;
2. audit dan persiapan record;
3. pembentukan struktur dataset;
4. pencarian scene Sentinel-1 melalui Microsoft Planetary Computer STAC;
5. prapemrosesan scene Sentinel-1;
6. transformasi koordinat geografis ke koordinat piksel raster;
7. crop patch SAR kapal;
8. pembentukan `Patch_Cal`;
9. pembentukan `Patch_Uint8`;
10. pembentukan `Patch_RGB`;
11. penyusunan metadata dataset;
12. penyusunan `Ship.xml` dan metadata XML.

Output ringkasan pada folder `D_Output_Ringkasan_Bab4` mendukung angka dataset Bab 4:

- Fishing: 232 patch pairs;
- Cargo: 178 patch pairs;
- Passenger: 124 patch pairs;
- total: 534 patch pairs;
- unique scene: 254 scene.

## Catatan penting untuk naskah

Script `09_make_patch_rgb.py` mendukung beberapa gaya output, yaitu `grayscale`, `opensarship`, dan `vv_vh_composite`. Instruksi eksekusi pada repo menggunakan `--style grayscale`. Jika Bab 4 menyebut `Patch_RGB` sebagai komposit false-color, kalimat tersebut perlu disesuaikan dengan style yang benar-benar digunakan pada eksperimen final.

## Bagian yang belum lengkap pada repo ini

Bab 4 juga membahas implementasi YOLOv12, termasuk penyiapan dataset YOLO, pelatihan, validasi, pengujian, prediksi, dan analisis hasil. Namun, file program YOLOv12 yang disebut pada Bab 4 tidak ditemukan di repo lokal `GFW02-MAIN` saat paket lampiran ini dibuat.

Karena itu, paket ini sudah kuat untuk Subbab 4.3 sampai 4.4, tetapi belum mencakup seluruh kode Subbab 4.5 sampai 4.8. File YOLOv12 perlu ditambahkan dari folder atau repositori lain jika lampiran skripsi harus mencakup keseluruhan implementasi Bab 4.
