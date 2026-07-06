import argparse
import shutil
import subprocess
import sys
from pathlib import Path
import re

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_FINAL"
)
SOURCE_128_METADATA = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL"
    / "metadata"
    / "metadata_with_vv_vh_gfw_ais_identity.csv"
)
LOOKUP_CSV = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL"
    / "metadata"
    / "gfw_vessel_identity_lookup.csv"
)

BUNKER_CROP = PROJECT_ROOT / "data" / "opensarship_like" / "metadata" / "crop_manifest_bunker_remaining_64.csv"
BUNKER_CAL = PROJECT_ROOT / "data" / "opensarship_like" / "metadata" / "patch_cal_manifest_bunker_remaining_64.csv"
BUNKER_UINT8 = PROJECT_ROOT / "data" / "opensarship_like" / "metadata" / "patch_uint8_manifest_bunker_remaining_64.csv"
BUNKER_RGB = PROJECT_ROOT / "data" / "opensarship_like" / "metadata" / "patch_rgb_manifest_bunker_remaining_64.csv"

BUNKER_SOURCE_TAG = "bunker_remaining_64_success14"

PAIR_FIELDS = [
    "patch_vv_label",
    "patch_vh_label",
    "patch_vv_actual_file",
    "patch_vh_actual_file",
    "patch_cal_vv_label",
    "patch_cal_vh_label",
    "patch_cal_vv_actual_file",
    "patch_cal_vh_actual_file",
    "patch_uint8_vv_label",
    "patch_uint8_vh_label",
    "patch_uint8_vv_actual_file",
    "patch_uint8_vh_actual_file",
    "patch_rgb_vv_label",
    "patch_rgb_vh_label",
    "patch_rgb_vv_actual_file",
    "patch_rgb_vh_actual_file",
]

SCENE_SPECIFIC_FIELDS = {
    "scene",
    "Center_x",
    "Center_y",
    "patch",
    "patch_cal",
    "category",
    "Head_x",
    "Head_y",
    "Tail_x",
    "Tail_y",
    "UpperLeft_x",
    "UpperLeft_y",
    "LowerRight_x",
    "LowerRight_y",
    "Manual_Length",
    "Center_longitude",
    "Center_latitude",
    "North_Direction",
    "Chip_Direction",
    "Incidence",
    "Elevation",
    "Slant_Range_Time",
    "AIS_Longitude",
    "AIS_Latitude",
    "Projected_Latitude",
    "Projected_Longitude",
    "Cog",
    "True_Head",
    "head_tail_status",
    "head_tail_method",
    "head_tail_confidence",
    "head_tail_pixel_resolution_m",
    "head_tail_length_pixels",
    "sar_axis_bearing_mod180",
    "sar_axis_elongation",
    "sar_axis_component_area",
    "sar_axis_threshold_percentile",
    "sar_axis_consistency_deg",
    "ais_motion_bearing",
    "ais_motion_distance_km",
    "ais_before_timestamp",
    "ais_after_timestamp",
    "ais_before_lat",
    "ais_before_lon",
    "ais_after_lat",
    "ais_after_lon",
    "ais_nearest_scene_distance_km",
    "axis_ais_angle_difference_deg",
    "head_tail_error",
    "head_tail_pass2_status",
    "head_tail_pass2_error",
    "head_tail_axis_source",
    "head_tail_vv_axis_bearing_mod180",
    "head_tail_vh_axis_bearing_mod180",
    "head_tail_cross_pol_difference_deg",
    "gfw_sar_bearing_status",
    "gfw_sar_bearing",
    "gfw_sar_bearing_feature_id",
    "gfw_sar_bearing_timestamp",
    "gfw_sar_bearing_match_distance_m",
    "gfw_sar_bearing_existing_head_difference_deg",
    "gfw_sar_bearing_error",
    "patch_size",
    "source_dataset",
    *PAIR_FIELDS,
}


def clean(value):
    if pd.isna(value):
        return ""
    text = str(value)
    if text.lower() == "nan":
        return ""
    return text


def mmsi_text(value):
    text = clean(value).strip()
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return text


def norm_scene(scene):
    text = clean(scene)
    parts = text.split("_")
    if len(parts) >= 8 and text.startswith(("S1A_IW_GRDH_1SDV_", "S1B_IW_GRDH_1SDV_")):
        return "_".join(parts[:8])
    return text


def scene_timestamp(scene):
    match = re.search(r"_(\d{8}T\d{6})_", clean(scene))
    if not match:
        return ""
    ts = pd.to_datetime(match.group(1), format="%Y%m%dT%H%M%S", utc=True, errors="coerce")
    if pd.isna(ts):
        return ""
    return ts.strftime("%Y-%m-%d %H:%M:%S UTC")


def resolve_path(value):
    path = Path(clean(value))
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def file_name(value):
    return Path(clean(value)).name


def backup_metadata_and_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_merge_bunker_remaining_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    print(f"Backup metadata/XML: {backup_dir}")


def build_identity_by_mmsi(existing_metadata):
    identity = {}
    for row in existing_metadata.to_dict(orient="records"):
        key = mmsi_text(row.get("MMSI") or row.get("gfw_ssvid"))
        if key and key not in identity:
            identity[key] = row

    if LOOKUP_CSV.exists():
        lookup = pd.read_csv(LOOKUP_CSV, dtype=str).fillna("")
        for row in lookup.to_dict(orient="records"):
            key = mmsi_text(row.get("MMSI") or row.get("gfw_ssvid"))
            if key and key not in identity:
                identity[key] = row
    return identity


def copy_stage_file(src_value, dataset_root, stage):
    src = resolve_path(src_value)
    if not src.exists():
        raise FileNotFoundError(f"file tidak ditemukan: {src}")
    dst = dataset_root / stage / src.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst.name


def stage_manifest_by_patch(path, file_column):
    df = pd.read_csv(path)
    out = {}
    for row in df.to_dict(orient="records"):
        if str(row.get(row.get("status_column", ""), "")).lower() == "failed":
            continue
        patch_name = clean(row.get("patch_name"))
        pol = clean(row.get("polarization")).lower()
        if patch_name and pol in {"vv", "vh"}:
            out[(patch_name, pol)] = row.get(file_column, "")
    return out


def load_bunker_rows(dataset_root, columns, identity_by_mmsi):
    crop = pd.read_csv(BUNKER_CROP)
    crop = crop[crop["patch_status"].astype(str).str.lower() == "success"].copy()
    cal = stage_manifest_by_patch(BUNKER_CAL, "patch_cal_file")
    uint8 = stage_manifest_by_patch(BUNKER_UINT8, "patch_uint8_file")
    rgb = stage_manifest_by_patch(BUNKER_RGB, "patch_rgb_file")

    rows = []
    for patch_name, group in crop.groupby("patch_name", sort=True):
        by_pol = {
            clean(row["polarization"]).lower(): row
            for row in group.to_dict(orient="records")
        }
        if "vv" not in by_pol or "vh" not in by_pol:
            raise RuntimeError(f"pasangan VV/VH tidak lengkap: {patch_name}")

        vv = by_pol["vv"]
        vh = by_pol["vh"]
        mmsi = mmsi_text(vv.get("mmsi"))
        identity = identity_by_mmsi.get(mmsi, {})

        out = {column: "" for column in columns}
        for column, value in identity.items():
            if column in out and column not in SCENE_SPECIFIC_FIELDS:
                out[column] = clean(value)

        vv_patch = copy_stage_file(vv["patch_file"], dataset_root, "Patch")
        vh_patch = copy_stage_file(vh["patch_file"], dataset_root, "Patch")
        vv_cal = copy_stage_file(cal[(patch_name, "vv")], dataset_root, "Patch_Cal")
        vh_cal = copy_stage_file(cal[(patch_name, "vh")], dataset_root, "Patch_Cal")
        vv_uint8 = copy_stage_file(uint8[(patch_name, "vv")], dataset_root, "Patch_Uint8")
        vh_uint8 = copy_stage_file(uint8[(patch_name, "vh")], dataset_root, "Patch_Uint8")
        vv_rgb = copy_stage_file(rgb[(patch_name, "vv")], dataset_root, "Patch_RGB")
        vh_rgb = copy_stage_file(rgb[(patch_name, "vh")], dataset_root, "Patch_RGB")

        out.update(
            {
                "scene": clean(vv.get("scene_id")),
                "Center_x": clean(vv.get("center_x")),
                "Center_y": clean(vv.get("center_y")),
                "patch": vv_patch,
                "patch_cal": vv_cal,
                "category": "Bunker",
                "Manual_Length": clean(vv.get("length_m")),
                "Center_longitude": clean(vv.get("lon")),
                "Center_latitude": clean(vv.get("lat")),
                "MMSI": mmsi,
                "Ship_Type": clean(out.get("Ship_Type")) or "BUNKER",
                "Elaborated_type": clean(out.get("Elaborated_type")) or "Bunker",
                "patch_vv_label": vv_patch,
                "patch_vh_label": vh_patch,
                "patch_vv_actual_file": vv_patch,
                "patch_vh_actual_file": vh_patch,
                "patch_cal_vv_label": vv_cal,
                "patch_cal_vh_label": vh_cal,
                "patch_cal_vv_actual_file": vv_cal,
                "patch_cal_vh_actual_file": vh_cal,
                "patch_uint8_vv_label": vv_uint8,
                "patch_uint8_vh_label": vh_uint8,
                "patch_uint8_vv_actual_file": vv_uint8,
                "patch_uint8_vh_actual_file": vh_uint8,
                "patch_rgb_vv_label": vv_rgb,
                "patch_rgb_vh_label": vh_rgb,
                "patch_rgb_vv_actual_file": vv_rgb,
                "patch_rgb_vh_actual_file": vh_rgb,
                "polarization_vv": "VV",
                "polarization_vh": "VH",
                "main_polarization": "VV",
                "available_polarizations": "VV,VH",
                "patch_size": "64",
                "source_dataset": BUNKER_SOURCE_TAG,
            }
        )
        rows.append(out)

    return pd.DataFrame(rows, columns=columns)


def patch_name_from_file(filename):
    stem = Path(filename).stem
    if stem.lower().endswith("_vv") or stem.lower().endswith("_vh"):
        return stem[:-3]
    return stem


def build_patch_dataset_metadata(vessel_metadata, dataset_root):
    rows = []
    for idx, row in vessel_metadata.reset_index(drop=True).iterrows():
        for pol in ["vv", "vh"]:
            patch_file = clean(row.get(f"patch_{pol}_actual_file"))
            cal_file = clean(row.get(f"patch_cal_{pol}_actual_file"))
            uint8_file = clean(row.get(f"patch_uint8_{pol}_actual_file"))
            rgb_file = clean(row.get(f"patch_rgb_{pol}_actual_file"))
            item = {
                "source_row_index": idx,
                "original_scene_id": clean(row.get("scene")),
                "scene_id": clean(row.get("scene")),
                "stac_item_id": f"{norm_scene(row.get('scene'))}_rtc",
                "timestamp": scene_timestamp(row.get("scene")),
                "lat": clean(row.get("Center_latitude")),
                "lon": clean(row.get("Center_longitude")),
                "category_name": clean(row.get("category")),
                "original_matched_category": clean(row.get("category")).lower(),
                "polarization": pol,
                "center_x": clean(row.get("Center_x")),
                "center_y": clean(row.get("Center_y")),
                "patch_name": patch_name_from_file(patch_file),
                "patch_file": str((dataset_root / "Patch" / patch_file).relative_to(PROJECT_ROOT)),
                "patch_cal_file": str((dataset_root / "Patch_Cal" / cal_file).relative_to(PROJECT_ROOT)),
                "patch_uint8_file": str((dataset_root / "Patch_Uint8" / uint8_file).relative_to(PROJECT_ROOT)),
                "patch_rgb_file": str((dataset_root / "Patch_RGB" / rgb_file).relative_to(PROJECT_ROOT)),
                "patch_status": "success",
            }
            rows.append(item)
    return pd.DataFrame(rows)


def write_metadata_files(combined, dataset_root):
    metadata_dir = dataset_root / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    for name in [
        "metadata_with_vv_vh_gfw_ais_identity.csv",
        "metadata_gfw_ais_identity.csv",
        "metadata.csv",
        "dataset_metadata.csv",
    ]:
        combined.to_csv(metadata_dir / name, index=False)

    patch_metadata = build_patch_dataset_metadata(combined, dataset_root)
    patch_metadata.to_csv(metadata_dir / "patch_dataset_metadata.csv", index=False)
    return patch_metadata


def run_xml_builders(dataset_root):
    metadata_dir = dataset_root / "metadata"
    xml_dir = dataset_root / "XML"
    xml_dir.mkdir(parents=True, exist_ok=True)
    patch_metadata = metadata_dir / "patch_dataset_metadata.csv"
    vessel_metadata = metadata_dir / "metadata_gfw_ais_identity.csv"

    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "src" / "11_build_ship_xml.py"),
            "--metadata_csv",
            str(patch_metadata),
            "--ais_metadata_csv",
            str(vessel_metadata),
            "--output_xml",
            str(xml_dir / "Ship.xml"),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "src" / "12_build_metedata_xml.py"),
            "--metadata_csv",
            str(patch_metadata),
            "--ais_metadata_csv",
            str(vessel_metadata),
            "--output_xml",
            str(xml_dir / "Metedata.xml"),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def merge(dataset_root):
    metadata_path = dataset_root / "metadata" / "metadata_with_vv_vh_gfw_ais_identity.csv"
    if not metadata_path.exists():
        raise FileNotFoundError(f"metadata all-64 belum ada: {metadata_path}")
    for required in [BUNKER_CROP, BUNKER_CAL, BUNKER_UINT8, BUNKER_RGB]:
        if not required.exists():
            raise FileNotFoundError(f"manifest Bunker remaining belum ada: {required}")

    backup_metadata_and_xml(dataset_root)
    existing = pd.read_csv(metadata_path, dtype=str).fillna("")
    existing = existing[existing.get("source_dataset", "") != BUNKER_SOURCE_TAG].copy()

    identity_source = existing.copy()
    if SOURCE_128_METADATA.exists():
        identity_source = pd.concat(
            [identity_source, pd.read_csv(SOURCE_128_METADATA, dtype=str).fillna("")],
            ignore_index=True,
        )
    identity_by_mmsi = build_identity_by_mmsi(identity_source)

    bunker_rows = load_bunker_rows(dataset_root, list(existing.columns), identity_by_mmsi)
    combined = pd.concat([existing, bunker_rows], ignore_index=True)
    combined = combined.fillna("")

    patch_metadata = write_metadata_files(combined, dataset_root)
    run_xml_builders(dataset_root)

    print(f"Dataset: {dataset_root}")
    print(f"Ship rows: {len(combined)}")
    print(combined["category"].value_counts(dropna=False).to_string())
    print(f"Patch rows: {len(patch_metadata)}")
    print(patch_metadata["category_name"].value_counts(dropna=False).to_string())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    args = parser.parse_args()
    merge(Path(args.dataset_root))


if __name__ == "__main__":
    main()
