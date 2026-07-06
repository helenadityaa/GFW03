import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OPENSAR_ROOT = PROJECT_ROOT / "data" / "opensarship_like"
SOURCE_ROOT = OPENSAR_ROOT / "FULL_FISHING_BUNKER_CARGO_MIXED_64_FINAL"
DEST_ROOT = OPENSAR_ROOT / "FULL_FISHING_CARGO_PASSENGER_64_FINAL"
KEEP_CATEGORIES = {"Fishing", "Cargo", "Passenger"}

SHIP_METADATA_FILES = [
    "metadata_with_vv_vh_gfw_ais_identity.csv",
    "metadata_gfw_ais_identity.csv",
    "metadata.csv",
    "dataset_metadata.csv",
]

PATCH_FILE_COLUMNS = {
    "patch_file": "Patch",
    "patch_cal_file": "Patch_Cal",
    "patch_uint8_file": "Patch_Uint8",
    "patch_rgb_file": "Patch_RGB",
}


def read_csv(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def relative_dataset_path(dest_root, subdir, filename):
    rel = Path("data") / "opensarship_like" / dest_root.name / subdir / filename
    return str(rel)


def resolve_source_path(path_text):
    path = Path(path_text)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def ensure_new_output(dest_root):
    if dest_root.exists():
        existing = list(dest_root.iterdir())
        if existing:
            raise FileExistsError(
                f"Folder target sudah ada dan tidak kosong: {dest_root}"
            )
    for name in ["metadata", "XML", "Patch", "Patch_Cal", "Patch_Uint8", "Patch_RGB"]:
        (dest_root / name).mkdir(parents=True, exist_ok=True)


def filter_ship_metadata(source_root, dest_root):
    metadata_dir = source_root / "metadata"
    dest_metadata_dir = dest_root / "metadata"
    counts = {}

    for filename in SHIP_METADATA_FILES:
        source_csv = metadata_dir / filename
        if not source_csv.exists():
            continue

        df = read_csv(source_csv)
        if "category" not in df.columns:
            raise ValueError(f"Kolom category tidak ada di {source_csv}")

        subset = df[df["category"].isin(KEEP_CATEGORIES)].copy()
        if "source_dataset" in subset.columns:
            subset["source_dataset"] = dest_root.name
        subset.to_csv(dest_metadata_dir / filename, index=False)
        counts[filename] = subset["category"].value_counts().to_dict()

    return counts


def copy_patch_files_and_metadata(source_root, dest_root):
    patch_csv = source_root / "metadata" / "patch_dataset_metadata.csv"
    patch_df = read_csv(patch_csv)
    if "category_name" not in patch_df.columns:
        raise ValueError(f"Kolom category_name tidak ada di {patch_csv}")

    subset = patch_df[patch_df["category_name"].isin(KEEP_CATEGORIES)].copy()
    copied = {subdir: set() for subdir in PATCH_FILE_COLUMNS.values()}

    for column, subdir in PATCH_FILE_COLUMNS.items():
        if column not in subset.columns:
            raise ValueError(f"Kolom {column} tidak ada di {patch_csv}")

        new_values = []
        for path_text in subset[column].astype(str):
            source_path = resolve_source_path(path_text)
            if not source_path.exists():
                raise FileNotFoundError(source_path)

            dest_path = dest_root / subdir / source_path.name
            if source_path not in copied[subdir]:
                shutil.copy2(source_path, dest_path)
                copied[subdir].add(source_path)
            new_values.append(relative_dataset_path(dest_root, subdir, source_path.name))

        subset[column] = new_values

    subset.to_csv(dest_root / "metadata" / "patch_dataset_metadata.csv", index=False)
    return subset


def run_xml_builders(dest_root):
    metadata_dir = dest_root / "metadata"
    xml_dir = dest_root / "XML"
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


def write_summary(dest_root, ship_counts, patch_df):
    rows = []
    for category in sorted(KEEP_CATEGORIES):
        rows.append(
            {
                "category": category,
                "ship_rows": int(
                    next(iter(ship_counts.values()), {}).get(category, 0)
                ),
                "patch_rows": int((patch_df["category_name"] == category).sum()),
            }
        )
    summary = pd.DataFrame(rows)
    summary.to_csv(dest_root / "metadata" / "subset_no_bunker_summary.csv", index=False)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source_root", default=str(SOURCE_ROOT))
    parser.add_argument("--dest_root", default=str(DEST_ROOT))
    args = parser.parse_args()

    source_root = Path(args.source_root)
    dest_root = Path(args.dest_root)

    if not source_root.exists():
        raise FileNotFoundError(source_root)

    ensure_new_output(dest_root)
    ship_counts = filter_ship_metadata(source_root, dest_root)
    patch_df = copy_patch_files_and_metadata(source_root, dest_root)
    run_xml_builders(dest_root)
    summary = write_summary(dest_root, ship_counts, patch_df)

    print(f"Dataset tanpa Bunker: {dest_root}")
    print("Ship rows:")
    print(summary[["category", "ship_rows"]].to_string(index=False))
    print("Patch rows:")
    print(summary[["category", "patch_rows"]].to_string(index=False))


if __name__ == "__main__":
    main()
