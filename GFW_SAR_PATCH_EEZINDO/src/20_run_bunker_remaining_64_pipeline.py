import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_CSV = PROJECT_ROOT.parent / "output" / "GFW_SAR_EEZ_Indonesia_202602_202603.csv"
FINAL_METADATA = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL"
    / "metadata"
    / "metadata_with_vv_vh_gfw_ais_identity.csv"
)
METADATA_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "metadata"
METRICS_DIR = PROJECT_ROOT / "outputs" / "metrics"

RAW15 = PROJECT_ROOT / "data" / "selected_samples" / "bunker_remaining_all15_raw.csv"
RECORDS15 = PROJECT_ROOT / "data" / "selected_samples" / "bunker_remaining_all15_records.csv"
COMBINED_DOWNLOAD = (
    METADATA_DIR / "download_manifest_bunker_remaining_all15_14success_1failed.csv"
)
PREPROCESS_NAMED = METADATA_DIR / "preprocess_manifest_bunker_remaining_64.csv"
CROP_NAMED = METADATA_DIR / "crop_manifest_bunker_remaining_64.csv"
PATCH_CAL_NAMED = METADATA_DIR / "patch_cal_manifest_bunker_remaining_64.csv"
PATCH_UINT8_NAMED = METADATA_DIR / "patch_uint8_manifest_bunker_remaining_64.csv"
PATCH_RGB_NAMED = METADATA_DIR / "patch_rgb_manifest_bunker_remaining_64.csv"

PREPROCESS_DIR = PROJECT_ROOT / "data" / "work" / "preprocessed_scenes_bunker_remaining_64"
PATCH_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_bunker_remaining_64"
PATCH_CAL_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_Cal_bunker_remaining_64"
PATCH_UINT8_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_Uint8_bunker_remaining_64"
PATCH_RGB_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_RGB_bunker_remaining_64"

GLOBAL_OUTPUTS = [
    METADATA_DIR / "preprocess_manifest.csv",
    METADATA_DIR / "crop_manifest.csv",
    METADATA_DIR / "patch_cal_manifest.csv",
    METADATA_DIR / "patch_uint8_manifest.csv",
    METADATA_DIR / "patch_rgb_manifest.csv",
    METRICS_DIR / "preprocess_failures.csv",
    METRICS_DIR / "crop_failures.csv",
    METRICS_DIR / "patch_cal_failures.csv",
    METRICS_DIR / "patch_uint8_failures.csv",
    METRICS_DIR / "patch_rgb_failures.csv",
]

DOWNLOAD_DIRS = [
    PROJECT_ROOT / "data" / "work" / "downloaded_scenes",
    PROJECT_ROOT / "data" / "work" / "downloaded_scenes_missing_batch_002",
    PROJECT_ROOT / "data" / "work" / "downloaded_scenes_fishing_100",
    PROJECT_ROOT / "data" / "work" / "downloaded_scenes_fishing_missing",
    PROJECT_ROOT / "data" / "work" / "downloaded_scenes_bunker_remaining_new",
]

DOWNLOAD_COLUMNS = [
    "stac_item_id",
    "vv_asset_href",
    "vh_asset_href",
    "downloaded_vv_file",
    "downloaded_vh_file",
    "vv_file_exists",
    "vh_file_exists",
    "download_status",
    "processing_error",
    "stac_collection",
    "vv_asset_key",
    "vh_asset_key",
]


def rel(path):
    return str(Path(path).resolve().relative_to(PROJECT_ROOT))


def norm_scene(scene_id):
    text = str(scene_id)
    parts = text.split("_")
    if len(parts) >= 8 and text.startswith(("S1A_IW_GRDH_1SDV_", "S1B_IW_GRDH_1SDV_")):
        return "_".join(parts[:8])
    return text


def category_name(value):
    raw = str(value).strip().lower()
    if raw == "bunker":
        return "Bunker"
    return raw[:1].upper() + raw[1:]


def find_downloaded(scene_id):
    stac_id = f"{norm_scene(scene_id)}_rtc"
    for base_dir in DOWNLOAD_DIRS:
        scene_dir = base_dir / stac_id
        vv = scene_dir / f"{stac_id}_vv.tif"
        vh = scene_dir / f"{stac_id}_vh.tif"
        if vv.exists() and vh.exists() and vv.stat().st_size > 0 and vh.stat().st_size > 0:
            return {
                "stac_item_id": stac_id,
                "downloaded_vv_file": rel(vv),
                "downloaded_vh_file": rel(vh),
                "vv_file_exists": True,
                "vh_file_exists": True,
                "download_status": "success",
                "processing_error": "",
                "stac_collection": "sentinel-1-rtc",
                "vv_asset_key": "vv",
                "vh_asset_key": "vh",
            }
    return None


def status_counts(path, column):
    df = pd.read_csv(path)
    if column not in df.columns:
        return {}
    return df[column].value_counts(dropna=False).to_dict()


def print_counts(label, path, column):
    counts = status_counts(path, column)
    formatted = ", ".join(f"{key}={value}" for key, value in counts.items())
    print(f"{label}: {formatted or 'no rows'}")


def build_records_and_download_manifest():
    source = pd.read_csv(SOURCE_CSV)
    final = pd.read_csv(FINAL_METADATA)

    existing_bunker_scenes = set(
        final.loc[
            final["category"].astype(str).str.lower() == "bunker",
            "scene",
        ]
        .dropna()
        .astype(str)
    )

    remaining = source[
        (source["matched_category"].astype(str).str.lower() == "bunker")
        & (~source["scene_id"].astype(str).isin(existing_bunker_scenes))
    ].copy()
    remaining = remaining.reset_index(drop=True)

    if remaining.empty:
        raise RuntimeError("Tidak ada Bunker remaining dari source EEZ Indonesia.")

    prepared = remaining.copy()
    prepared["source_row_index"] = prepared.index
    prepared["original_matched_category"] = prepared["matched_category"]
    prepared["category_name"] = prepared["matched_category"].apply(category_name)
    prepared["original_scene_id"] = prepared["scene_id"]

    RAW15.parent.mkdir(parents=True, exist_ok=True)
    remaining.to_csv(RAW15, index=False)
    prepared.to_csv(RECORDS15, index=False)

    latest_path = METADATA_DIR / "download_manifest.csv"
    latest = pd.read_csv(latest_path) if latest_path.exists() else pd.DataFrame()
    latest_by_scene = {}
    if not latest.empty and "scene_id" in latest.columns:
        for row in latest.to_dict(orient="records"):
            latest_by_scene[str(row.get("scene_id", ""))] = row

    rows = []
    for rec in prepared.to_dict(orient="records"):
        row = dict(rec)
        for column in DOWNLOAD_COLUMNS:
            row.setdefault(column, "")

        latest_row = latest_by_scene.get(str(rec["scene_id"]))
        if latest_row is not None:
            for column in DOWNLOAD_COLUMNS:
                row[column] = latest_row.get(column, "")
        else:
            found = find_downloaded(rec["scene_id"])
            if found:
                row.update(found)
                row.setdefault("vv_asset_href", "")
                row.setdefault("vh_asset_href", "")
            else:
                row["download_status"] = "failed"
                row["vv_file_exists"] = False
                row["vh_file_exists"] = False
                row["processing_error"] = (
                    "scene tidak ditemukan di manifest terbaru atau folder download lokal"
                )
        rows.append(row)

    combined = pd.DataFrame(rows)
    COMBINED_DOWNLOAD.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(COMBINED_DOWNLOAD, index=False)

    print(f"Remaining Bunker records: {len(prepared)}")
    print_counts("Combined download manifest", COMBINED_DOWNLOAD, "download_status")


def ensure_output_dirs_ready():
    for path in [PATCH_DIR, PATCH_CAL_DIR, PATCH_UINT8_DIR, PATCH_RGB_DIR]:
        if path.exists() and any(path.iterdir()):
            raise RuntimeError(
                f"Output folder sudah berisi file, takut dobel: {path}\n"
                "Pindahkan/rename folder itu dulu kalau mau ulang pipeline."
            )


def backup_globals():
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_bunker_remaining_64_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backed_up = []
    for path in GLOBAL_OUTPUTS:
        if path.exists():
            target = backup_dir / path.relative_to(PROJECT_ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            backed_up.append((path, target))
    print(f"Backup global manifests: {backup_dir}")
    return backed_up


def restore_globals(backed_up):
    for original, backup in backed_up:
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup, original)


def run_script(script_name, *args):
    cmd = [sys.executable, str(PROJECT_ROOT / "src" / script_name), *map(str, args)]
    print("RUN:", " ".join(cmd))
    subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)


def copy_named(global_name, named_path):
    source = METADATA_DIR / global_name
    if not source.exists():
        raise RuntimeError(f"Manifest tidak dibuat: {source}")
    shutil.copy2(source, named_path)
    print(f"Saved: {named_path}")


def run_pipeline():
    ensure_output_dirs_ready()
    build_records_and_download_manifest()

    backed_up = backup_globals()
    try:
        run_script(
            "05_preprocess_sentinel1_scenes.py",
            "--download_manifest",
            COMBINED_DOWNLOAD,
            "--output_dir",
            PREPROCESS_DIR,
        )
        copy_named("preprocess_manifest.csv", PREPROCESS_NAMED)
        print_counts("Preprocess", PREPROCESS_NAMED, "preprocess_status")

        run_script(
            "06_crop_ship_chips.py",
            "--records_csv",
            RECORDS15,
            "--preprocess_manifest",
            PREPROCESS_NAMED,
            "--output_patch_dir",
            PATCH_DIR,
            "--patch_size",
            "64",
            "--limit",
            "-1",
        )
        copy_named("crop_manifest.csv", CROP_NAMED)
        print_counts("Crop 64", CROP_NAMED, "patch_status")

        crop = pd.read_csv(CROP_NAMED)
        patch_success = int((crop["patch_status"].astype(str).str.lower() == "success").sum())
        if patch_success <= 0:
            raise RuntimeError("Crop tidak menghasilkan patch success; stop sebelum Patch_Cal.")

        run_script("07_make_patch_cal.py", "--patch_dir", PATCH_DIR, "--output_dir", PATCH_CAL_DIR)
        copy_named("patch_cal_manifest.csv", PATCH_CAL_NAMED)
        print_counts("Patch_Cal", PATCH_CAL_NAMED, "patch_cal_status")

        run_script(
            "08_make_patch_uint8.py",
            "--patch_cal_dir",
            PATCH_CAL_DIR,
            "--output_dir",
            PATCH_UINT8_DIR,
        )
        copy_named("patch_uint8_manifest.csv", PATCH_UINT8_NAMED)
        print_counts("Patch_Uint8", PATCH_UINT8_NAMED, "patch_uint8_status")

        run_script(
            "09_make_patch_rgb.py",
            "--patch_uint8_dir",
            PATCH_UINT8_DIR,
            "--output_dir",
            PATCH_RGB_DIR,
            "--style",
            "opensarship",
        )
        copy_named("patch_rgb_manifest.csv", PATCH_RGB_NAMED)
        print_counts("Patch_RGB", PATCH_RGB_NAMED, "patch_rgb_status")
    finally:
        restore_globals(backed_up)
        print("Global manifests restored to their previous state.")

    print("DONE: Bunker remaining 64x64 pipeline selesai.")
    print(f"Patch folder: {PATCH_DIR}")
    print(f"Crop manifest: {CROP_NAMED}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Hanya cek record dan gabungan download manifest, tanpa preprocess/crop.",
    )
    args = parser.parse_args()

    if args.dry_run:
        build_records_and_download_manifest()
        return

    run_pipeline()


if __name__ == "__main__":
    main()
