import argparse
import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import pandas as pd

from utils import ensure_parent, sanitize_filename_part, timestamp_now_utc


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parent

BATCHES = [
    {
        "source_batch": "fishing20",
        "records_csv": "data/selected_samples/selected_fishing_20.csv",
        "preprocess_manifest": "data/selected_samples/preprocess_fishing_20_from_existing.csv",
        "expected_records": 20,
    },
    {
        "source_batch": "fishing100",
        "records_csv": "data/selected_samples/selected_fishing_100.csv",
        "preprocess_manifest": "data/opensarship_like/metadata/preprocess_fishing_100.csv",
        "expected_records": 100,
    },
    {
        "source_batch": "fishing112",
        "records_csv": "data/selected_samples/selected_fishing_missing_114.csv",
        "preprocess_manifest": "data/opensarship_like/metadata/preprocess_manifest.csv",
        "expected_records": 114,
    },
]


def load_script_module(name, script_name):
    spec = importlib.util.spec_from_file_location(name, SRC_DIR / script_name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


crop_mod = load_script_module("crop_ship_chips_mod", "06_crop_ship_chips.py")
cal_mod = load_script_module("make_patch_cal_mod", "07_make_patch_cal.py")
uint8_mod = load_script_module("make_patch_uint8_mod", "08_make_patch_uint8.py")
rgb_mod = load_script_module("make_patch_rgb_mod", "09_make_patch_rgb.py")


def read_csv(path):
    path = PROJECT_ROOT / path
    if not path.exists():
        raise FileNotFoundError(f"file tidak ditemukan: {path}")
    return pd.read_csv(path)


def clean_value(value):
    if pd.isna(value):
        return ""
    return str(value)


def unique_base_name(source_batch, category_name, center_x, center_y, used_names):
    batch = sanitize_filename_part(source_batch, fallback="Batch")
    category = sanitize_filename_part(category_name, fallback="Fishing")
    raw_base = f"{batch}_{category}_x{center_x}_y{center_y}"
    used_names[raw_base] += 1
    if used_names[raw_base] == 1:
        return raw_base
    return f"{raw_base}_dup{used_names[raw_base] - 1:03d}"


def write_crop_rows(batch, output_root, patch_size, used_names):
    records = read_csv(batch["records_csv"])
    preprocess = read_csv(batch["preprocess_manifest"])
    if len(records) != batch["expected_records"]:
        raise RuntimeError(
            f"{batch['source_batch']} expected {batch['expected_records']} records, "
            f"found {len(records)} in {batch['records_csv']}"
        )

    merged = crop_mod.merge_records_with_preprocess(records, preprocess)
    merged = merged[merged["preprocess_status"].astype(str).str.lower() == "success"].copy()

    patch_dir = output_root / "Patch"
    patch_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for source_record_number, row in enumerate(merged.to_dict(orient="records"), start=1):
        lat = row["lat"]
        lon = row["lon"]
        vv_data, vv_profile, vv_x, vv_y = crop_mod.read_chip(
            row["preprocessed_vv_file"], lat, lon, patch_size
        )
        vh_data, vh_profile, vh_x, vh_y = crop_mod.read_chip(
            row["preprocessed_vh_file"], lat, lon, patch_size
        )

        base_name = unique_base_name(
            batch["source_batch"],
            "Fishing",
            vv_x,
            vv_y,
            used_names,
        )
        vv_file = patch_dir / f"{base_name}_vv.tif"
        vh_file = patch_dir / f"{base_name}_vh.tif"

        crop_mod.write_patch(vv_file, vv_data, vv_profile, patch_size)
        crop_mod.write_patch(vh_file, vh_data, vh_profile, patch_size)

        common = {
            **row,
            "source_batch": batch["source_batch"],
            "category_name": "Fishing",
            "records_csv": batch["records_csv"],
            "preprocess_manifest": batch["preprocess_manifest"],
            "source_record_number": source_record_number,
            "patch_size": patch_size,
            "patch_status": "success",
            "processing_error": "",
        }
        rows.append(
            {
                **common,
                "patch_name": crop_mod.parse_patch_name(vv_file),
                "patch_file": str(vv_file.relative_to(PROJECT_ROOT)),
                "polarization": "vv",
                "center_x": vv_x,
                "center_y": vv_y,
            }
        )
        rows.append(
            {
                **common,
                "patch_name": crop_mod.parse_patch_name(vh_file),
                "patch_file": str(vh_file.relative_to(PROJECT_ROOT)),
                "polarization": "vh",
                "center_x": vh_x,
                "center_y": vh_y,
            }
        )
    return rows


def process_patch_stages(output_root, rgb_style):
    patch_dir = output_root / "Patch"
    patch_cal_dir = output_root / "Patch_Cal"
    patch_uint8_dir = output_root / "Patch_Uint8"
    patch_rgb_dir = output_root / "Patch_RGB"
    for path in [patch_cal_dir, patch_uint8_dir, patch_rgb_dir]:
        path.mkdir(parents=True, exist_ok=True)

    cal_rows = [cal_mod.process_patch(path, patch_cal_dir) for path in sorted(patch_dir.glob("*.tif"))]
    uint8_rows = [
        uint8_mod.process_patch(path, patch_uint8_dir)
        for path in sorted(patch_cal_dir.glob("*.tif"))
    ]
    rgb_rows = [
        rgb_mod.process_patch(path, patch_rgb_dir, rgb_style)
        for path in sorted(patch_uint8_dir.glob("*.tif"))
    ]
    return pd.DataFrame(cal_rows), pd.DataFrame(uint8_rows), pd.DataFrame(rgb_rows)


def normalize_path(value):
    if pd.isna(value):
        return ""
    path = Path(str(value))
    if path.is_absolute():
        try:
            path = path.relative_to(PROJECT_ROOT)
        except ValueError:
            pass
    return str(path).replace("/", "\\").lower()


def relative_path_text(value):
    if pd.isna(value):
        return ""
    path = Path(str(value))
    if path.is_absolute():
        try:
            path = path.relative_to(PROJECT_ROOT)
        except ValueError:
            pass
    return str(path).replace("/", "\\")


def merge_stage_metadata(crop_df, cal_df, uint8_df, rgb_df):
    metadata = crop_df.copy()
    metadata["patch_file_key"] = metadata["patch_file"].map(normalize_path)

    if not cal_df.empty:
        cal_df = cal_df.copy()
        cal_df["patch_file_key"] = cal_df["patch_file"].map(normalize_path)
        cal_df = cal_df.rename(columns={"processing_error": "cal_processing_error"})
        metadata = metadata.merge(
            cal_df[
                [
                    "patch_file_key",
                    "patch_cal_file",
                    "cal_status",
                    "patch_cal_status",
                    "cal_processing_error",
                ]
            ],
            on="patch_file_key",
            how="left",
        )

    if not uint8_df.empty:
        uint8_df = uint8_df.copy()
        uint8_df["patch_cal_file_key"] = uint8_df["patch_cal_file"].map(normalize_path)
        metadata["patch_cal_file_key"] = metadata["patch_cal_file"].map(normalize_path)
        uint8_df = uint8_df.rename(columns={"processing_error": "uint8_processing_error"})
        metadata = metadata.merge(
            uint8_df[
                [
                    "patch_cal_file_key",
                    "patch_uint8_file",
                    "uint8_status",
                    "patch_uint8_status",
                    "uint8_processing_error",
                ]
            ],
            on="patch_cal_file_key",
            how="left",
        )

    if not rgb_df.empty:
        rgb_df = rgb_df.copy()
        rgb_df["patch_uint8_file_key"] = rgb_df["patch_uint8_file"].map(normalize_path)
        metadata["patch_uint8_file_key"] = metadata["patch_uint8_file"].map(normalize_path)
        rgb_df = rgb_df.rename(columns={"processing_error": "rgb_processing_error"})
        metadata = metadata.merge(
            rgb_df[
                [
                    "patch_uint8_file_key",
                    "patch_rgb_file",
                    "rgb_status",
                    "patch_rgb_status",
                    "rgb_style",
                    "rgb_processing_error",
                ]
            ],
            on="patch_uint8_file_key",
            how="left",
        )

    drop_columns = [column for column in metadata.columns if column.endswith("_key")]
    metadata = metadata.drop(columns=drop_columns)
    for column in ["patch_file", "patch_cal_file", "patch_uint8_file", "patch_rgb_file"]:
        if column in metadata.columns:
            metadata[column] = metadata[column].map(relative_path_text)
    return metadata


def write_csv_json(df, output_root):
    metadata_dir = output_root / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    csv_path = metadata_dir / "dataset_metadata.csv"
    json_path = metadata_dir / "dataset_metadata.json"
    df.to_csv(csv_path, index=False)
    json_path.write_text(
        json.dumps(df.where(pd.notna(df), None).to_dict(orient="records"), indent=2, default=str),
        encoding="utf-8",
    )
    return csv_path, json_path


def write_xml(metadata, output_root):
    xml_dir = output_root / "XML"
    xml_dir.mkdir(parents=True, exist_ok=True)

    ship_root = ET.Element("ShipPatchDataset")
    ship_root.set("generated_at_utc", timestamp_now_utc())
    ship_root.set("description", "FULL_FISHING_64 dataset generated from fishing batches 20, 100, and 112")

    fields = [
        "source_batch",
        "records_csv",
        "source_row_index",
        "source_record_number",
        "original_scene_id",
        "scene_id",
        "stac_item_id",
        "timestamp",
        "lat",
        "lon",
        "category_name",
        "matched_category",
        "polarization",
        "center_x",
        "center_y",
        "patch_size",
        "patch_file",
        "patch_cal_file",
        "patch_uint8_file",
        "patch_rgb_file",
        "patch_status",
        "patch_cal_status",
        "patch_uint8_status",
        "patch_rgb_status",
    ]

    success_df = metadata[metadata["patch_status"].astype(str).str.lower() == "success"].copy()
    for index, row in success_df.iterrows():
        ship = ET.SubElement(ship_root, "Ship")
        ship.set("id", str(index))
        ship.set("patch_name", clean_value(row.get("patch_name", "")))
        ship.set("category", clean_value(row.get("category_name", "Fishing")))
        ship.set("polarization", clean_value(row.get("polarization", "")))
        ship.set("source_batch", clean_value(row.get("source_batch", "")))
        for field in fields:
            child = ET.SubElement(ship, field)
            child.text = clean_value(row.get(field, ""))

    ship_tree = ET.ElementTree(ship_root)
    ET.indent(ship_tree, space="  ")
    ship_xml = xml_dir / "Ship.xml"
    ship_tree.write(ship_xml, encoding="utf-8", xml_declaration=True)

    meta_root = ET.Element("Metedata")
    meta_root.set("generated_at_utc", timestamp_now_utc())
    meta_root.set("description", "FULL_FISHING_64 summary generated from real crop manifests")
    ET.SubElement(meta_root, "patch_count").text = str(len(success_df))
    ET.SubElement(meta_root, "ship_record_count").text = str(len(success_df) // 2)
    ET.SubElement(meta_root, "patch_size").text = "64"
    ET.SubElement(meta_root, "rgb_style").text = clean_value(metadata.get("rgb_style", pd.Series([""])).dropna().iloc[0] if "rgb_style" in metadata.columns and metadata["rgb_style"].notna().any() else "")

    batch_counts = ET.SubElement(meta_root, "source_batches")
    for source_batch, count in success_df["source_batch"].value_counts().sort_index().items():
        item = ET.SubElement(batch_counts, "batch")
        item.set("name", clean_value(source_batch))
        item.set("patch_count", str(int(count)))
        item.set("ship_record_count", str(int(count) // 2))

    scenes = ET.SubElement(meta_root, "scene_counts")
    if "stac_item_id" in success_df.columns:
        ET.SubElement(scenes, "unique_stac_items").text = str(success_df["stac_item_id"].nunique(dropna=True))
    if "scene_id" in success_df.columns:
        ET.SubElement(scenes, "unique_scene_ids").text = str(success_df["scene_id"].nunique(dropna=True))

    categories = ET.SubElement(meta_root, "categories")
    for category, count in success_df["category_name"].value_counts(dropna=False).items():
        item = ET.SubElement(categories, "category")
        item.set("name", clean_value(category))
        item.set("count", str(int(count)))

    meta_tree = ET.ElementTree(meta_root)
    ET.indent(meta_tree, space="  ")
    metedata_xml = xml_dir / "Metedata.xml"
    meta_tree.write(metedata_xml, encoding="utf-8", xml_declaration=True)
    return ship_xml, metedata_xml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output_dir", default="data/opensarship_like/FULL_FISHING_64")
    parser.add_argument("--patch_size", type=int, default=64)
    parser.add_argument("--rgb_style", choices=["grayscale", "opensarship"], default="opensarship")
    args = parser.parse_args()

    if args.patch_size != 64:
        raise ValueError("script ini khusus FULL_FISHING_64; gunakan --patch_size 64")

    output_root = PROJECT_ROOT / args.output_dir
    if output_root.exists() and any(output_root.iterdir()):
        raise RuntimeError(
            f"output_dir sudah ada dan tidak kosong: {output_root}. "
            "Pilih folder baru supaya tidak menumpuk atau menimpa hasil lama."
        )

    used_names = defaultdict(int)
    crop_rows = []
    for batch in BATCHES:
        crop_rows.extend(write_crop_rows(batch, output_root, args.patch_size, used_names))

    crop_df = pd.DataFrame(crop_rows)
    metadata_dir = output_root / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    crop_df.to_csv(metadata_dir / "crop_manifest.csv", index=False)

    cal_df, uint8_df, rgb_df = process_patch_stages(output_root, args.rgb_style)
    cal_df.to_csv(metadata_dir / "patch_cal_manifest.csv", index=False)
    uint8_df.to_csv(metadata_dir / "patch_uint8_manifest.csv", index=False)
    rgb_df.to_csv(metadata_dir / "patch_rgb_manifest.csv", index=False)

    metadata = merge_stage_metadata(crop_df, cal_df, uint8_df, rgb_df)
    csv_path, json_path = write_csv_json(metadata, output_root)
    ship_xml, metedata_xml = write_xml(metadata, output_root)

    print(f"Output root: {output_root}")
    print(f"Patch files: {len(list((output_root / 'Patch').glob('*.tif')))}")
    print(f"Patch_Cal files: {len(list((output_root / 'Patch_Cal').glob('*.tif')))}")
    print(f"Patch_Uint8 files: {len(list((output_root / 'Patch_Uint8').glob('*.tif')))}")
    print(f"Patch_RGB files: {len(list((output_root / 'Patch_RGB').glob('*.png')))}")
    print("Patch count by source_batch:")
    print(metadata["source_batch"].value_counts().sort_index().to_string())
    print(f"Dataset metadata CSV: {csv_path}")
    print(f"Dataset metadata JSON: {json_path}")
    print(f"Ship XML: {ship_xml}")
    print(f"Metedata XML: {metedata_xml}")


if __name__ == "__main__":
    main()
