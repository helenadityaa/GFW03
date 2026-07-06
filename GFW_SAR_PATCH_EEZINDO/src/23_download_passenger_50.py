import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_CSV = PROJECT_ROOT.parent / "output" / "GFW_SAR_EEZ_Indonesia_202602_202603.csv"
RECORDS_RAW = PROJECT_ROOT / "data" / "selected_samples" / "passenger_50_not_downloaded_raw.csv"
RECORDS_PREPARED = PROJECT_ROOT / "data" / "selected_samples" / "passenger_50_not_downloaded_records.csv"
OUTPUT_DIR = PROJECT_ROOT / "data" / "work" / "downloaded_scenes_passenger_50"
METADATA_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "metadata"
METRICS_DIR = PROJECT_ROOT / "outputs" / "metrics"
NAMED_MANIFEST = METADATA_DIR / "download_manifest_passenger_50.csv"
NAMED_FAILURES = METRICS_DIR / "download_failures_passenger_50.csv"


def norm_scene(scene_id):
    text = str(scene_id)
    parts = text.split("_")
    if len(parts) >= 8 and text.startswith(("S1A_IW_GRDH_1SDV_", "S1B_IW_GRDH_1SDV_")):
        return "_".join(parts[:8])
    return text


def local_downloaded_scenes():
    downloaded = set()
    work_dir = PROJECT_ROOT / "data" / "work"
    if not work_dir.exists():
        return downloaded

    for base_dir in work_dir.glob("downloaded_scenes*"):
        if not base_dir.is_dir():
            continue
        for scene_dir in base_dir.iterdir():
            if not scene_dir.is_dir():
                continue
            name = scene_dir.name
            stac = name[:-4] if name.endswith("_rtc") else name
            vv = scene_dir / f"{name}_vv.tif"
            vh = scene_dir / f"{name}_vh.tif"
            if vv.exists() and vh.exists() and vv.stat().st_size > 0 and vh.stat().st_size > 0:
                downloaded.add(stac)
    return downloaded


def build_records(limit_records):
    source = pd.read_csv(SOURCE_CSV)
    passenger = source[source["matched_category"].astype(str).str.lower() == "passenger"].copy()
    downloaded = local_downloaded_scenes()

    passenger["normalized_scene_id"] = passenger["scene_id"].map(norm_scene)
    todo = passenger[~passenger["normalized_scene_id"].isin(downloaded)].copy()
    selected = todo.head(limit_records).copy()
    if selected.empty:
        raise RuntimeError("Tidak ada Passenger yang belum terdownload.")

    selected["source_row_index"] = selected.index
    selected["original_matched_category"] = selected["matched_category"]
    selected["category_name"] = "Passenger"
    selected["original_scene_id"] = selected["scene_id"]

    RECORDS_RAW.parent.mkdir(parents=True, exist_ok=True)
    selected.drop(columns=["normalized_scene_id"]).to_csv(RECORDS_RAW, index=False)
    selected.to_csv(RECORDS_PREPARED, index=False)

    print(f"Passenger EEZ records total: {len(passenger)}")
    print(f"Passenger records with scene already local: {len(passenger) - len(todo)}")
    print(f"Selected Passenger records to download: {len(selected)}")
    print(f"Selected unique scenes: {selected['normalized_scene_id'].nunique()}")
    print(f"Records CSV: {RECORDS_PREPARED}")


def backup_globals():
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_passenger_50_download_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backed_up = []
    for path in [METADATA_DIR / "download_manifest.csv", METRICS_DIR / "download_failures.csv"]:
        if path.exists():
            target = backup_dir / path.relative_to(PROJECT_ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            backed_up.append((path, target))
    print(f"Backup global download manifest: {backup_dir}")
    return backed_up


def restore_globals(backed_up):
    for original, backup in backed_up:
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup, original)
    print("Global download_manifest.csv/download_failures.csv restored.")


def run_download():
    backed_up = backup_globals()
    try:
        cmd = [
            sys.executable,
            str(PROJECT_ROOT / "src" / "04_download_sentinel1_scenes_from_stac.py"),
            "--records_csv",
            str(RECORDS_PREPARED),
            "--output_dir",
            str(OUTPUT_DIR),
            "--collection",
            "sentinel-1-rtc",
            "--time_window_hours",
            "12",
            "--limit",
            "-1",
            "--download_retries",
            "8",
            "--retry_wait_seconds",
            "45",
        ]
        print("RUN:", " ".join(cmd))
        subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)

        manifest = METADATA_DIR / "download_manifest.csv"
        failures = METRICS_DIR / "download_failures.csv"
        shutil.copy2(manifest, NAMED_MANIFEST)
        shutil.copy2(failures, NAMED_FAILURES)

        df = pd.read_csv(NAMED_MANIFEST)
        print(f"Named manifest: {NAMED_MANIFEST}")
        print(df["download_status"].value_counts(dropna=False).to_string())
        print(f"Named failures: {NAMED_FAILURES}")
    finally:
        restore_globals(backed_up)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit_records", type=int, default=50)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    build_records(args.limit_records)
    if args.dry_run:
        return
    run_download()


if __name__ == "__main__":
    main()
