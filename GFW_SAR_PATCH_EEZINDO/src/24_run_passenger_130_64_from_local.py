import argparse
import shutil
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable

RECORDS_CSV = (
    PROJECT_ROOT
    / "data"
    / "selected_samples"
    / "passenger_130_unique_scenes_already_local_records.csv"
)
DOWNLOAD_MANIFEST = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "metadata"
    / "download_manifest_passenger_130_already_local.csv"
)
METADATA_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "metadata"

PREPROCESS_DIR = PROJECT_ROOT / "data" / "work" / "preprocessed_scenes_passenger_130"
PATCH_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_passenger_130_64"
PATCH_CAL_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_Cal_passenger_130_64"
PATCH_UINT8_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_Uint8_passenger_130_64"
PATCH_RGB_DIR = PROJECT_ROOT / "data" / "opensarship_like" / "Patch_RGB_passenger_130_64"


def require_file(path):
    if not path.exists():
        raise FileNotFoundError(f"File tidak ditemukan: {path}")


def run_step(label, cmd):
    print(f"\n=== {label} ===", flush=True)
    print("RUN:", " ".join(str(part) for part in cmd), flush=True)
    subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)


def copy_manifest(src_name, dst_name):
    src = METADATA_DIR / src_name
    dst = METADATA_DIR / dst_name
    require_file(src)
    shutil.copy2(src, dst)
    print(f"Saved: {dst}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--patch-size", type=int, default=64)
    parser.add_argument("--rgb-style", default="opensarship", choices=["grayscale", "opensarship", "vv_vh_composite"])
    args = parser.parse_args()

    require_file(RECORDS_CSV)
    require_file(DOWNLOAD_MANIFEST)

    run_step(
        "05 preprocess Passenger 130",
        [
            PYTHON,
            str(PROJECT_ROOT / "src" / "05_preprocess_sentinel1_scenes.py"),
            "--download_manifest",
            str(DOWNLOAD_MANIFEST),
            "--output_dir",
            str(PREPROCESS_DIR),
        ],
    )
    copy_manifest("preprocess_manifest.csv", "preprocess_manifest_passenger_130.csv")

    run_step(
        "06 crop Passenger 130 64x64",
        [
            PYTHON,
            str(PROJECT_ROOT / "src" / "06_crop_ship_chips.py"),
            "--records_csv",
            str(RECORDS_CSV),
            "--preprocess_manifest",
            str(METADATA_DIR / "preprocess_manifest_passenger_130.csv"),
            "--output_patch_dir",
            str(PATCH_DIR),
            "--patch_size",
            str(args.patch_size),
        ],
    )
    copy_manifest("crop_manifest.csv", "crop_manifest_passenger_130_64.csv")

    run_step(
        "07 make Patch_Cal Passenger 130",
        [
            PYTHON,
            str(PROJECT_ROOT / "src" / "07_make_patch_cal.py"),
            "--patch_dir",
            str(PATCH_DIR),
            "--output_dir",
            str(PATCH_CAL_DIR),
        ],
    )
    copy_manifest("patch_cal_manifest.csv", "patch_cal_manifest_passenger_130_64.csv")

    run_step(
        "08 make Patch_Uint8 Passenger 130",
        [
            PYTHON,
            str(PROJECT_ROOT / "src" / "08_make_patch_uint8.py"),
            "--patch_cal_dir",
            str(PATCH_CAL_DIR),
            "--output_dir",
            str(PATCH_UINT8_DIR),
        ],
    )
    copy_manifest("patch_uint8_manifest.csv", "patch_uint8_manifest_passenger_130_64.csv")

    run_step(
        "09 make Patch_RGB Passenger 130 pseudo color",
        [
            PYTHON,
            str(PROJECT_ROOT / "src" / "09_make_patch_rgb.py"),
            "--patch_uint8_dir",
            str(PATCH_UINT8_DIR),
            "--output_dir",
            str(PATCH_RGB_DIR),
            "--style",
            args.rgb_style,
        ],
    )
    copy_manifest("patch_rgb_manifest.csv", "patch_rgb_manifest_passenger_130_64.csv")

    print("\nDONE Passenger 130 pipeline.", flush=True)
    print(f"Patch: {PATCH_DIR}", flush=True)
    print(f"Patch_Cal: {PATCH_CAL_DIR}", flush=True)
    print(f"Patch_Uint8: {PATCH_UINT8_DIR}", flush=True)
    print(f"Patch_RGB: {PATCH_RGB_DIR}", flush=True)


if __name__ == "__main__":
    main()
