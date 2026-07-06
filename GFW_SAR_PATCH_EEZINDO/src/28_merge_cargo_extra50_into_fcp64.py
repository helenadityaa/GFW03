import argparse
import importlib.util
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OPENSAR_ROOT = PROJECT_ROOT / "data" / "opensarship_like"
DATASET_ROOT = OPENSAR_ROOT / "FULL_FISHING_CARGO_PASSENGER_64_FINAL"
METADATA_ROOT = OPENSAR_ROOT / "metadata"

CARGO_RECORDS = (
    PROJECT_ROOT
    / "data"
    / "selected_samples"
    / "cargo_extra50_not_patched_already_preprocessed_records.csv"
)
CARGO_CROP = METADATA_ROOT / "crop_manifest_cargo_extra50_64.csv"
CARGO_CAL = METADATA_ROOT / "patch_cal_manifest_cargo_extra50_64.csv"
CARGO_UINT8 = METADATA_ROOT / "patch_uint8_manifest_cargo_extra50_64.csv"
CARGO_RGB = METADATA_ROOT / "patch_rgb_manifest_cargo_extra50_64.csv"

GFW_IDENTITY_SCRIPT = PROJECT_ROOT / "src" / "15_enrich_metadata_with_gfw_vessels.py"
TARGET_SOURCE_DATASET = DATASET_ROOT.name

SHIP_METADATA_FILES = [
    "metadata_with_vv_vh_gfw_ais_identity.csv",
    "metadata_gfw_ais_identity.csv",
    "metadata.csv",
    "dataset_metadata.csv",
]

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
    if value is None or pd.isna(value):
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
    if math.isfinite(number) and number.is_integer():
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


def read_csv(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False).fillna("")


def resolve_project_path(value):
    path = Path(clean(value))
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def backup_metadata_and_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_merge_cargo_extra50_fcp64_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    return backup_dir


def copy_stage_file(src_value, dataset_root, stage):
    src = resolve_project_path(src_value)
    if not src.exists():
        raise FileNotFoundError(f"File source tidak ditemukan: {src}")
    dst = dataset_root / stage / src.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst.name


def status_column_for_manifest(label):
    return {
        "crop": "patch_status",
        "cal": "patch_cal_status",
        "uint8": "patch_uint8_status",
        "rgb": "patch_rgb_status",
    }[label]


def stage_manifest_by_patch(path, label, file_column):
    df = read_csv(path)
    status_column = status_column_for_manifest(label)
    if status_column in df.columns:
        df = df[df[status_column].astype(str).str.lower() == "success"].copy()

    out = {}
    for row in df.to_dict(orient="records"):
        patch_name = clean(row.get("patch_name"))
        pol = clean(row.get("polarization")).lower()
        if patch_name and pol in {"vv", "vh"}:
            out[(patch_name, pol)] = row.get(file_column, "")
    return out


def validate_source_manifests():
    required = [CARGO_RECORDS, CARGO_CROP, CARGO_CAL, CARGO_UINT8, CARGO_RGB]
    for path in required:
        if not path.exists():
            raise FileNotFoundError(f"Input cargo extra50 belum ada: {path}")

    crop = read_csv(CARGO_CROP)
    success = crop[crop["patch_status"].astype(str).str.lower() == "success"].copy()
    pair_sets = success.groupby("patch_name")["polarization"].apply(
        lambda values: set(values.astype(str).str.lower())
    )
    complete_pairs = pair_sets[pair_sets.apply(lambda values: values == {"vv", "vh"})]
    if len(complete_pairs) != 50:
        raise RuntimeError(f"Cargo extra50 lengkap bukan 50 kapal: {len(complete_pairs)}")

    for label, path, file_column in [
        ("cal", CARGO_CAL, "patch_cal_file"),
        ("uint8", CARGO_UINT8, "patch_uint8_file"),
        ("rgb", CARGO_RGB, "patch_rgb_file"),
    ]:
        stage = stage_manifest_by_patch(path, label, file_column)
        missing = [
            (patch_name, pol)
            for patch_name in complete_pairs.index
            for pol in ["vv", "vh"]
            if (patch_name, pol) not in stage or not clean(stage[(patch_name, pol)])
        ]
        if missing:
            raise RuntimeError(f"Manifest {label} tidak lengkap: {missing[:5]}")

    return sorted(complete_pairs.index)


def integer_text(value):
    text = clean(value)
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if math.isfinite(number) and number.is_integer():
        return str(int(number))
    return text


def crop_window_value(center, offset):
    text = integer_text(center)
    if not text:
        return ""
    try:
        return str(int(text) + offset)
    except ValueError:
        return ""


def build_cargo_rows(dataset_root, columns):
    patch_names = validate_source_manifests()

    records = read_csv(CARGO_RECORDS)
    records_by_source = {
        clean(row.get("source_row_index")): row for row in records.to_dict(orient="records")
    }

    crop = read_csv(CARGO_CROP)
    crop = crop[crop["patch_status"].astype(str).str.lower() == "success"].copy()
    cal = stage_manifest_by_patch(CARGO_CAL, "cal", "patch_cal_file")
    uint8 = stage_manifest_by_patch(CARGO_UINT8, "uint8", "patch_uint8_file")
    rgb = stage_manifest_by_patch(CARGO_RGB, "rgb", "patch_rgb_file")

    rows = []
    for patch_name in patch_names:
        group = crop[crop["patch_name"] == patch_name]
        by_pol = {
            clean(row["polarization"]).lower(): row
            for row in group.to_dict(orient="records")
        }
        vv = by_pol["vv"]
        vh = by_pol["vh"]
        source = records_by_source.get(clean(vv.get("source_row_index")), {})
        if not source:
            raise RuntimeError(f"source_row_index cargo extra50 tidak ditemukan: {vv.get('source_row_index')}")

        vv_patch = copy_stage_file(vv["patch_file"], dataset_root, "Patch")
        vh_patch = copy_stage_file(vh["patch_file"], dataset_root, "Patch")
        vv_cal = copy_stage_file(cal[(patch_name, "vv")], dataset_root, "Patch_Cal")
        vh_cal = copy_stage_file(cal[(patch_name, "vh")], dataset_root, "Patch_Cal")
        vv_uint8 = copy_stage_file(uint8[(patch_name, "vv")], dataset_root, "Patch_Uint8")
        vh_uint8 = copy_stage_file(uint8[(patch_name, "vh")], dataset_root, "Patch_Uint8")
        vv_rgb = copy_stage_file(rgb[(patch_name, "vv")], dataset_root, "Patch_RGB")
        vh_rgb = copy_stage_file(rgb[(patch_name, "vh")], dataset_root, "Patch_RGB")

        center_x = clean(vv.get("center_x"))
        center_y = clean(vv.get("center_y"))
        out = {column: "" for column in columns}
        out.update(
            {
                "scene": clean(vv.get("original_scene_id") or vv.get("scene_id")),
                "Center_x": center_x,
                "Center_y": center_y,
                "patch": vv_patch,
                "patch_cal": vv_cal,
                "category": "Cargo",
                "Manual_Length": clean(source.get("length_m") or vv.get("length_m")),
                "Center_longitude": clean(source.get("lon") or vv.get("lon")),
                "Center_latitude": clean(source.get("lat") or vv.get("lat")),
                "MMSI": mmsi_text(source.get("mmsi") or vv.get("mmsi")),
                "Ship_Type": "CARGO",
                "Elaborated_type": "Cargo",
                "UpperLeft_x": crop_window_value(center_x, -32),
                "UpperLeft_y": crop_window_value(center_y, -32),
                "LowerRight_x": crop_window_value(center_x, 32),
                "LowerRight_y": crop_window_value(center_y, 32),
                "UpperLeft_LowerRight_status": "derived_from_crop_window",
                "UpperLeft_LowerRight_source": (
                    "Center_x/Center_y +/- patch_size/2; patch_size=64; "
                    "LowerRight is exclusive crop-window edge"
                ),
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
                "gfw_lookup_status": "not_enriched_local_source_only",
                "gfw_error": (
                    "Cargo extra50 merged dari selected_samples dan crop manifest lokal; "
                    "GFW identity belum di-query untuk baris ini"
                ),
                "head_tail_status": "not_filled",
                "head_tail_error": "belum ada bearing resmi untuk cargo extra50",
                "head_tail_pass2_status": "not_run_for_cargo_extra50",
                "gfw_sar_bearing_status": "not_queried_for_cargo_extra50",
                "gfw_sar_bearing_error": "belum diproses cache bearing untuk cargo extra50",
                "patch_size": "64",
                "source_dataset": TARGET_SOURCE_DATASET,
            }
        )
        rows.append(out)

    return pd.DataFrame(rows, columns=columns).fillna("")


def load_gfw_identity_module():
    spec = importlib.util.spec_from_file_location("gfw_identity", GFW_IDENTITY_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fill_imo_gt_dwt(row):
    if not clean(row.get("IMO")):
        if clean(row.get("gfw_imo")):
            row["IMO"] = clean(row.get("gfw_imo"))
            row["IMO_source"] = "GFW selfReportedInfo.imo"
        elif clean(row.get("gfw_registry_imo")):
            row["IMO"] = clean(row.get("gfw_registry_imo"))
            row["IMO_source"] = "GFW registryInfo.imo"
    if not clean(row.get("GT")) and clean(row.get("gfw_registry_tonnage_gt")):
        row["GT"] = clean(row.get("gfw_registry_tonnage_gt"))
        row["GT_source"] = "GFW registryInfo.tonnageGt"
        row["gfw_registry_tonnage_gt_source"] = "GFW registryInfo.tonnageGt"
    if not clean(row.get("DWT")) and clean(row.get("gfw_registry_deadweight")):
        row["DWT"] = clean(row.get("gfw_registry_deadweight"))
        row["DWT_source"] = "GFW registryInfo.deadweight"
        row["gfw_registry_deadweight_source"] = "GFW registryInfo.deadweight"
    return row


def enrich_cargo_with_gfw(cargo, dataset_root, args):
    if not args.query_gfw:
        return cargo

    gfw = load_gfw_identity_module()
    output_dir = dataset_root / "metadata" / "cargo_extra50_gfw_identity"
    output_dir.mkdir(parents=True, exist_ok=True)
    seed_csv = output_dir / "metadata.csv"
    cargo.to_csv(seed_csv, index=False)

    class QueryArgs:
        pass

    q = QueryArgs()
    q.output_raw_json = str(output_dir / "gfw_vessel_identity_raw_cargo_extra50.json")
    q.output_lookup_csv = str(output_dir / "gfw_vessel_identity_lookup_cargo_extra50.csv")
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
    enriched, _ = gfw.enrich_metadata(seed_csv, output_dir / "metadata_gfw_ais_identity.csv", raw)

    rows = []
    for row in enriched.to_dict(orient="records"):
        row["category"] = "Cargo"
        row["Elaborated_type"] = clean(row.get("Elaborated_type")) or "Cargo"
        row["Ship_Type"] = clean(row.get("Ship_Type")) or "CARGO"
        row["source_dataset"] = TARGET_SOURCE_DATASET
        row["patch_size"] = "64"
        if clean(row.get("gfw_lookup_status")) == "matched":
            row["gfw_dataset"] = gfw.GFW_DATASET
            row["gfw_error"] = ""
        row = fill_imo_gt_dwt(row)
        rows.append(row)
    return pd.DataFrame(rows, columns=cargo.columns).fillna("")


def patch_name_from_file(filename):
    stem = Path(clean(filename)).stem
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
    for name in SHIP_METADATA_FILES:
        combined.to_csv(metadata_dir / name, index=False)

    patch_metadata = build_patch_dataset_metadata(combined, dataset_root)
    patch_metadata.to_csv(metadata_dir / "patch_dataset_metadata.csv", index=False)
    return patch_metadata


def run_xml_builders(dataset_root):
    metadata_dir = dataset_root / "metadata"
    xml_dir = dataset_root / "XML"
    xml_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "src" / "11_build_ship_xml.py"),
            "--metadata_csv",
            str(metadata_dir / "patch_dataset_metadata.csv"),
            "--ais_metadata_csv",
            str(metadata_dir / "metadata_gfw_ais_identity.csv"),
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
            str(metadata_dir / "patch_dataset_metadata.csv"),
            "--ais_metadata_csv",
            str(metadata_dir / "metadata_gfw_ais_identity.csv"),
            "--output_xml",
            str(xml_dir / "Metedata.xml"),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def write_summary(dataset_root, backup_dir, combined, cargo, patch_metadata):
    summary_rows = []
    for category in ["Cargo", "Fishing", "Passenger"]:
        summary_rows.append(
            {
                "category": category,
                "ship_rows": int((combined["category"] == category).sum()),
                "patch_rows": int((patch_metadata["category_name"] == category).sum()),
                "new_cargo_extra50_rows": int((cargo["category"] == category).sum()),
            }
        )
    summary = pd.DataFrame(summary_rows)
    summary.to_csv(dataset_root / "metadata" / "cargo_extra50_merge_summary.csv", index=False)
    summary[["category", "ship_rows", "patch_rows"]].to_csv(
        dataset_root / "metadata" / "subset_no_bunker_summary.csv",
        index=False,
    )

    metrics_dir = PROJECT_ROOT / "outputs" / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(metrics_dir / "fcp64_after_cargo_extra50_merge_summary.csv", index=False)
    report = metrics_dir / "fcp64_after_cargo_extra50_merge_summary.md"
    table_lines = [
        "| category | ship_rows | patch_rows | new_cargo_extra50_rows |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in summary.to_dict(orient="records"):
        table_lines.append(
            "| {category} | {ship_rows} | {patch_rows} | {new_cargo_extra50_rows} |".format(
                **row
            )
        )
    report.write_text(
        "\n".join(
            [
                "# FCP64 Cargo Extra50 Merge Summary",
                "",
                f"- Dataset: `{dataset_root}`",
                f"- Backup metadata/XML: `{backup_dir}`",
                f"- Ship rows total: {len(combined)}",
                f"- Patch rows total: {len(patch_metadata)}",
                f"- Cargo extra50 appended: {len(cargo)}",
                "",
                "## Category Counts",
                "",
                *table_lines,
                "",
                "## Source Files",
                "",
                f"- Cargo records: `{CARGO_RECORDS}`",
                f"- Crop manifest: `{CARGO_CROP}`",
                f"- Cal manifest: `{CARGO_CAL}`",
                f"- Uint8 manifest: `{CARGO_UINT8}`",
                f"- RGB manifest: `{CARGO_RGB}`",
            ]
        ),
        encoding="utf-8",
    )
    return summary


def merge(args):
    dataset_root = Path(args.dataset_root)
    metadata_path = dataset_root / "metadata" / "metadata.csv"
    if not metadata_path.exists():
        raise FileNotFoundError(f"Metadata target tidak ditemukan: {metadata_path}")

    backup_dir = backup_metadata_and_xml(dataset_root)
    existing = read_csv(metadata_path)
    cargo_patch_names = set(validate_source_manifests())

    existing_patch_names = existing["patch"].map(patch_name_from_file)
    existing = existing[~existing_patch_names.isin(cargo_patch_names)].copy()

    cargo = build_cargo_rows(dataset_root, list(existing.columns))
    cargo = enrich_cargo_with_gfw(cargo, dataset_root, args)

    combined = pd.concat([existing, cargo], ignore_index=True).fillna("")
    patch_metadata = write_metadata_files(combined, dataset_root)
    run_xml_builders(dataset_root)
    summary = write_summary(dataset_root, backup_dir, combined, cargo, patch_metadata)

    print(f"Dataset: {dataset_root}")
    print(f"Backup metadata/XML: {backup_dir}")
    print(f"Ship rows: {len(combined)}")
    print(summary[["category", "ship_rows"]].to_string(index=False))
    print(f"Patch rows: {len(patch_metadata)}")
    print(summary[["category", "patch_rows"]].to_string(index=False))
    print("Cargo extra50 GFW status:")
    print(cargo["gfw_lookup_status"].value_counts(dropna=False).to_string())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    parser.add_argument("--query-gfw", action="store_true")
    parser.add_argument("--force-gfw", action="store_true")
    parser.add_argument("--token_file", default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py")
    parser.add_argument("--gfw_sleep_seconds", type=float, default=0.15)
    parser.add_argument("--gfw_retries", type=int, default=3)
    parser.add_argument("--gfw_retry_wait_seconds", type=int, default=10)
    parser.add_argument("--gfw_progress_every", type=int, default=10)
    args = parser.parse_args()
    merge(args)


if __name__ == "__main__":
    main()
