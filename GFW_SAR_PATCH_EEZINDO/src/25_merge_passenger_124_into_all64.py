import argparse
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import rasterio


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_FINAL"
)
METADATA_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "metadata"

PASSENGER_RECORDS = (
    PROJECT_ROOT
    / "data"
    / "selected_samples"
    / "passenger_130_unique_scenes_already_local_records.csv"
)
PASSENGER_CROP = METADATA_DIR / "crop_manifest_passenger_130_64.csv"
PASSENGER_CAL = METADATA_DIR / "patch_cal_manifest_passenger_130_64.csv"
PASSENGER_UINT8 = METADATA_DIR / "patch_uint8_manifest_passenger_130_64.csv"
PASSENGER_RGB = METADATA_DIR / "patch_rgb_manifest_passenger_130_64.csv"

GFW_IDENTITY_SCRIPT = PROJECT_ROOT / "src" / "15_enrich_metadata_with_gfw_vessels.py"
GFW_SAR_BEARING_CACHE = PROJECT_ROOT / "outputs" / "cache" / "gfw_sar_bearing_tiles.json"

PASSENGER_SOURCE_TAG = "passenger_124_success_64_local"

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


def clean(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "<na>"}:
        return ""
    return text


def mmsi_text(value):
    text = clean(value)
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return text


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return math.nan
    return value if math.isfinite(value) else math.nan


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


def resolve_project_path(value):
    path = Path(clean(value))
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def backup_metadata_and_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_merge_passenger_124_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    print(f"Backup metadata/XML: {backup_dir}")
    return backup_dir


def copy_stage_file(src_value, dataset_root, stage):
    src = resolve_project_path(src_value)
    if not src.exists():
        raise FileNotFoundError(f"file tidak ditemukan: {src}")
    dst = dataset_root / stage / src.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst.name


def status_column_for_file_column(file_column):
    return {
        "patch_file": "patch_status",
        "patch_cal_file": "patch_cal_status",
        "patch_uint8_file": "patch_uint8_status",
        "patch_rgb_file": "patch_rgb_status",
    }[file_column]


def stage_manifest_by_patch(path, file_column):
    df = pd.read_csv(path, dtype=str).fillna("")
    status_column = status_column_for_file_column(file_column)
    if status_column in df.columns:
        df = df[df[status_column].astype(str).str.lower() == "success"].copy()
    out = {}
    for row in df.to_dict(orient="records"):
        patch_name = clean(row.get("patch_name"))
        pol = clean(row.get("polarization")).lower()
        if patch_name and pol in {"vv", "vh"}:
            out[(patch_name, pol)] = row.get(file_column, "")
    return out


def patch_name_from_file(filename):
    stem = Path(clean(filename)).stem
    if stem.lower().endswith("_vv") or stem.lower().endswith("_vh"):
        return stem[:-3]
    return stem


def load_identity_functions():
    spec = importlib.util.spec_from_file_location("gfw_identity", GFW_IDENTITY_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def query_gfw_identity(passenger_seed, output_dir, args):
    gfw = load_identity_functions()
    output_dir.mkdir(parents=True, exist_ok=True)
    seed_csv = output_dir / "metadata.csv"
    passenger_seed.to_csv(seed_csv, index=False)

    class QueryArgs:
        pass

    q = QueryArgs()
    q.output_raw_json = str(output_dir / "gfw_vessel_identity_raw_passenger_124.json")
    q.output_lookup_csv = str(output_dir / "gfw_vessel_identity_lookup_passenger_124.csv")
    q.force = args.force_gfw
    q.limit = 0
    q.token_file = str((Path.cwd() / args.token_file).resolve())
    q.sleep_seconds = args.gfw_sleep_seconds
    q.retries = args.gfw_retries
    q.retry_wait_seconds = args.gfw_retry_wait_seconds
    q.progress_every = args.gfw_progress_every

    raw = gfw.load_or_query_raw(q, [seed_csv])
    lookup = gfw.lookup_rows(raw)
    lookup.to_csv(q.output_lookup_csv, index=False)
    print(f"Passenger GFW lookup: {q.output_lookup_csv}")
    print(lookup["gfw_lookup_status"].value_counts(dropna=False).to_string())

    enriched, counts = gfw.enrich_metadata(seed_csv, output_dir / "metadata_gfw_ais_identity.csv", raw)
    print(f"Passenger GFW enriched rows: {len(enriched)}")
    print(f"Passenger GFW status: {counts}")
    return enriched


def fill_imo_gt_dwt(row):
    gfw_imo = clean(row.get("gfw_imo"))
    registry_imo = clean(row.get("gfw_registry_imo"))
    registry_gt = clean(row.get("gfw_registry_tonnage_gt"))
    registry_dwt = clean(row.get("gfw_registry_deadweight"))

    if not clean(row.get("IMO")):
        if gfw_imo:
            row["IMO"] = gfw_imo
            row["IMO_source"] = "GFW selfReportedInfo.imo"
        elif registry_imo:
            row["IMO"] = registry_imo
            row["IMO_source"] = "GFW registryInfo.imo"
    if registry_gt and not clean(row.get("GT")):
        row["GT"] = registry_gt
        row["GT_source"] = "GFW registryInfo.tonnageGt"
        row["gfw_registry_tonnage_gt_source"] = "GFW registryInfo.tonnageGt"
    if registry_dwt and not clean(row.get("DWT")):
        row["DWT"] = registry_dwt
        row["DWT_source"] = "GFW registryInfo.deadweight"
        row["gfw_registry_deadweight_source"] = "GFW registryInfo.deadweight"
    return row


def haversine_km(lat1, lon1, lat2, lon2):
    values = [lat1, lon1, lat2, lon2]
    if any(not math.isfinite(number(value)) for value in values):
        return math.nan
    lat1, lon1, lat2, lon2 = map(math.radians, map(float, values))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2.0) ** 2
    )
    return 6371.0088 * 2.0 * math.asin(math.sqrt(a))


def load_bearing_features(cache_path):
    if not cache_path.exists():
        return {}
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    features_by_scene = {}
    for entry in cache.values():
        if clean(entry.get("error")):
            continue
        for feature in entry.get("features", []):
            scene = clean(feature.get("scene"))
            if scene:
                features_by_scene.setdefault(scene, []).append(feature)
    return features_by_scene


def apply_bearing_head_tail(row, dataset_root, features_by_scene, max_distance_km):
    scene = clean(row.get("scene"))
    lat = number(row.get("Center_latitude"))
    lon = number(row.get("Center_longitude"))
    candidates = []
    for feature in features_by_scene.get(scene, []):
        distance = haversine_km(lat, lon, feature.get("lat"), feature.get("lon"))
        if math.isfinite(distance):
            item = dict(feature)
            item["distance_km"] = distance
            candidates.append(item)

    if not candidates:
        row["head_tail_status"] = "not_filled"
        row["head_tail_error"] = "GFW SAR bearing tidak tersedia di cache lokal"
        row["gfw_sar_bearing_status"] = "not_matched_cache_only"
        row["gfw_sar_bearing_error"] = row["head_tail_error"]
        return row

    selected = min(candidates, key=lambda item: item["distance_km"])
    if selected["distance_km"] > max_distance_km:
        row["head_tail_status"] = "not_filled"
        row["head_tail_error"] = (
            "GFW SAR bearing cache scene sama terlalu jauh: "
            f"{selected['distance_km'] * 1000.0:.3f} m"
        )
        row["gfw_sar_bearing_status"] = "not_matched_cache_only"
        row["gfw_sar_bearing_error"] = row["head_tail_error"]
        return row

    center_x = number(row.get("Center_x"))
    center_y = number(row.get("Center_y"))
    manual_length = number(row.get("Manual_Length"))
    patch_file = dataset_root / "Patch" / clean(row.get("patch"))
    if not patch_file.exists():
        row["head_tail_status"] = "not_filled"
        row["head_tail_error"] = f"patch tidak ditemukan untuk hitung head-tail: {patch_file}"
        row["gfw_sar_bearing_status"] = "not_matched_cache_only"
        row["gfw_sar_bearing_error"] = row["head_tail_error"]
        return row

    with rasterio.open(patch_file) as src:
        pixel_resolution = abs(float(src.res[0]))

    if not all(math.isfinite(value) for value in [center_x, center_y, manual_length, pixel_resolution]):
        row["head_tail_status"] = "not_filled"
        row["head_tail_error"] = "Center_x/Center_y/Manual_Length/resolusi pixel tidak valid"
        row["gfw_sar_bearing_status"] = "not_matched_cache_only"
        row["gfw_sar_bearing_error"] = row["head_tail_error"]
        return row

    length_pixels = manual_length / pixel_resolution
    half_length = length_pixels / 2.0
    bearing = float(selected["bearing"]) % 360.0
    bearing_radians = math.radians(bearing)
    dx = math.sin(bearing_radians)
    dy = -math.cos(bearing_radians)

    row["Head_x"] = str(int(round(center_x + dx * half_length)))
    row["Head_y"] = str(int(round(center_y + dy * half_length)))
    row["Tail_x"] = str(int(round(center_x - dx * half_length)))
    row["Tail_y"] = str(int(round(center_y - dy * half_length)))
    row["head_tail_status"] = "filled"
    row["head_tail_method"] = "GFW_SAR_position_tile_bearing_plus_GFW_SAR_length"
    row["head_tail_confidence"] = "official_source_exact_scene_position_cache_only"
    row["head_tail_pixel_resolution_m"] = clean(pixel_resolution)
    row["head_tail_length_pixels"] = clean(length_pixels)
    row["head_tail_error"] = ""
    row["gfw_sar_bearing_status"] = "exact_scene_position_match_cache_only"
    row["gfw_sar_bearing"] = clean(bearing)
    row["gfw_sar_bearing_feature_id"] = clean(selected.get("feature_id"))
    row["gfw_sar_bearing_timestamp"] = clean(selected.get("timestamp"))
    row["gfw_sar_bearing_match_distance_m"] = clean(selected["distance_km"] * 1000.0)
    row["gfw_sar_bearing_existing_head_difference_deg"] = ""
    row["gfw_sar_bearing_error"] = ""
    return row


def build_passenger_rows(dataset_root, columns):
    for required in [PASSENGER_RECORDS, PASSENGER_CROP, PASSENGER_CAL, PASSENGER_UINT8, PASSENGER_RGB]:
        if not required.exists():
            raise FileNotFoundError(f"file Passenger belum ada: {required}")

    records = pd.read_csv(PASSENGER_RECORDS, dtype=str).fillna("")
    records_by_source = {clean(row["source_row_index"]): row for row in records.to_dict(orient="records")}

    crop = pd.read_csv(PASSENGER_CROP, dtype=str).fillna("")
    crop = crop[crop["patch_status"].astype(str).str.lower() == "success"].copy()
    cal = stage_manifest_by_patch(PASSENGER_CAL, "patch_cal_file")
    uint8 = stage_manifest_by_patch(PASSENGER_UINT8, "patch_uint8_file")
    rgb = stage_manifest_by_patch(PASSENGER_RGB, "patch_rgb_file")

    rows = []
    for patch_name, group in crop.groupby("patch_name", sort=True):
        by_pol = {
            clean(row["polarization"]).lower(): row
            for row in group.to_dict(orient="records")
        }
        if "vv" not in by_pol or "vh" not in by_pol:
            continue

        vv = by_pol["vv"]
        vh = by_pol["vh"]
        source = records_by_source.get(clean(vv.get("source_row_index")), {})
        if not source:
            raise RuntimeError(f"source_row_index Passenger tidak ditemukan: {vv.get('source_row_index')}")

        out = {column: "" for column in columns}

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
                "scene": clean(vv.get("original_scene_id") or vv.get("scene_id")),
                "Center_x": clean(vv.get("center_x")),
                "Center_y": clean(vv.get("center_y")),
                "patch": vv_patch,
                "patch_cal": vv_cal,
                "category": "Passenger",
                "Manual_Length": clean(source.get("length_m")),
                "Center_longitude": clean(source.get("lon") or vv.get("lon")),
                "Center_latitude": clean(source.get("lat") or vv.get("lat")),
                "MMSI": mmsi_text(source.get("mmsi")),
                "Ship_Type": "PASSENGER",
                "Elaborated_type": "Passenger",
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
                "gfw_lookup_status": "not_enriched_local_cache_missing",
                "gfw_error": "Passenger MMSI tidak ada di lookup GFW lokal; jalankan --query-gfw untuk pencarian resmi",
                "head_tail_status": "not_filled",
                "head_tail_error": "belum ada bearing resmi",
                "head_tail_pass2_status": "not_run_for_passenger",
                "gfw_sar_bearing_status": "not_matched_cache_only",
                "gfw_sar_bearing_error": "belum diproses cache bearing",
                "gfw_dataset": "",
                "UpperLeft_LowerRight_status": "not_available_as_direct_gfw_field",
                "patch_size": "64",
                "source_dataset": PASSENGER_SOURCE_TAG,
            }
        )
        rows.append(out)

    passenger = pd.DataFrame(rows, columns=columns).fillna("")
    if len(passenger) != 124:
        raise RuntimeError(f"Passenger sukses bukan 124 rows: {len(passenger)}")
    return passenger


def apply_gfw_to_passenger(passenger, gfw_enriched):
    if gfw_enriched is None or gfw_enriched.empty:
        return passenger

    by_key = {}
    for row in gfw_enriched.to_dict(orient="records"):
        key = (clean(row.get("scene")), clean(row.get("Center_x")), clean(row.get("Center_y")))
        by_key[key] = row

    rows = []
    for row in passenger.to_dict(orient="records"):
        key = (clean(row.get("scene")), clean(row.get("Center_x")), clean(row.get("Center_y")))
        enriched = by_key.get(key, {})
        for column, value in enriched.items():
            if column in row:
                row[column] = clean(value)
        row["category"] = "Passenger"
        row["Elaborated_type"] = clean(row.get("Elaborated_type")) or "Passenger"
        row["Ship_Type"] = clean(row.get("Ship_Type")) or "PASSENGER"
        row["source_dataset"] = PASSENGER_SOURCE_TAG
        row["patch_size"] = "64"
        row = fill_imo_gt_dwt(row)
        rows.append(row)
    return pd.DataFrame(rows, columns=passenger.columns).fillna("")


def apply_head_tail_from_cache(passenger, dataset_root, max_distance_km):
    features_by_scene = load_bearing_features(GFW_SAR_BEARING_CACHE)
    rows = [
        apply_bearing_head_tail(row, dataset_root, features_by_scene, max_distance_km)
        for row in passenger.to_dict(orient="records")
    ]
    return pd.DataFrame(rows, columns=passenger.columns).fillna("")


def build_patch_dataset_metadata(vessel_metadata, dataset_root):
    rows = []
    for idx, row in vessel_metadata.reset_index(drop=True).iterrows():
        for pol in ["vv", "vh"]:
            patch_file = clean(row.get(f"patch_{pol}_actual_file"))
            cal_file = clean(row.get(f"patch_cal_{pol}_actual_file"))
            uint8_file = clean(row.get(f"patch_uint8_{pol}_actual_file"))
            rgb_file = clean(row.get(f"patch_rgb_{pol}_actual_file"))
            rows.append(
                {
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
            )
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


def merge(args):
    dataset_root = Path(args.dataset_root)
    metadata_path = dataset_root / "metadata" / "metadata_with_vv_vh_gfw_ais_identity.csv"
    if not metadata_path.exists():
        raise FileNotFoundError(f"metadata all-64 belum ada: {metadata_path}")

    backup_metadata_and_xml(dataset_root)
    existing = pd.read_csv(metadata_path, dtype=str).fillna("")
    existing = existing[existing.get("source_dataset", "") != PASSENGER_SOURCE_TAG].copy()
    existing = existing[existing.get("category", "").astype(str) != "Passenger"].copy()

    passenger = build_passenger_rows(dataset_root, list(existing.columns))

    gfw_enriched = None
    if args.query_gfw:
        gfw_enriched = query_gfw_identity(
            passenger,
            dataset_root / "metadata" / "passenger_124_gfw_identity",
            args,
        )
    passenger = apply_gfw_to_passenger(passenger, gfw_enriched)
    passenger = apply_head_tail_from_cache(passenger, dataset_root, args.max_bearing_match_distance_km)

    combined = pd.concat([existing, passenger], ignore_index=True).fillna("")
    patch_metadata = write_metadata_files(combined, dataset_root)
    run_xml_builders(dataset_root)

    passenger_filled_head_tail = passenger[["Head_x", "Head_y", "Tail_x", "Tail_y"]].apply(
        lambda column: column.astype(str).str.strip().ne("")
    ).all(axis=1)

    print(f"Dataset: {dataset_root}")
    print(f"Ship rows: {len(combined)}")
    print(combined["category"].value_counts(dropna=False).to_string())
    print(f"Patch rows: {len(patch_metadata)}")
    print(patch_metadata["category_name"].value_counts(dropna=False).to_string())
    print("Passenger GFW lookup status:")
    print(passenger["gfw_lookup_status"].value_counts(dropna=False).to_string())
    print("Passenger head-tail status:")
    print(passenger["head_tail_status"].value_counts(dropna=False).to_string())
    print(f"Passenger head-tail filled: {int(passenger_filled_head_tail.sum())}/{len(passenger)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    parser.add_argument("--query-gfw", action="store_true")
    parser.add_argument("--force-gfw", action="store_true")
    parser.add_argument("--token_file", default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py")
    parser.add_argument("--gfw_sleep_seconds", type=float, default=0.15)
    parser.add_argument("--gfw_retries", type=int, default=3)
    parser.add_argument("--gfw_retry_wait_seconds", type=int, default=10)
    parser.add_argument("--gfw_progress_every", type=int, default=25)
    parser.add_argument("--max_bearing_match_distance_km", type=float, default=0.05)
    args = parser.parse_args()
    merge(args)


if __name__ == "__main__":
    main()
