import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_CARGO_PASSENGER_64_FINAL"
)
VESSELFINDER_URL = "https://www.vesselfinder.com/vessels/details/9403528"
TARGET_PATCH = "Cargo_x4533_y12327.tif"
SHIP_METADATA_FILES = [
    "metadata_with_vv_vh_gfw_ais_identity.csv",
    "metadata_gfw_ais_identity.csv",
    "metadata.csv",
    "dataset_metadata.csv",
]


def clean(value):
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "<na>"}:
        return ""
    return text


def parse_scene_datetime(scene):
    match = re.search(r"_(\d{8}T\d{6})_", clean(scene))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)


def fmt_float(value, places=8):
    value = float(value)
    return f"{value:.{places}f}".rstrip("0").rstrip(".")


def fetch_vesselfinder_current(url):
    fetched_at = datetime.now(timezone.utc)
    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=60,
    )
    response.raise_for_status()
    match = re.search(r"data-json='([^']+)'", response.text)
    if not match:
        raise RuntimeError("data-json VesselFinder tidak ditemukan")
    payload = json.loads(html.unescape(match.group(1)))
    required = ["ship_lat", "ship_lon", "ship_sog", "ship_cog"]
    missing = [field for field in required if field not in payload]
    if missing:
        raise RuntimeError(f"Field VesselFinder tidak lengkap: {missing}")
    return payload, fetched_at


def backup_metadata_and_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_true_champion_vesselfinder_update_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    return backup_dir


def write_metadata_files(df, dataset_root):
    metadata_dir = dataset_root / "metadata"
    for name in SHIP_METADATA_FILES:
        df.to_csv(metadata_dir / name, index=False)


def run_xml_builders(dataset_root):
    metadata_dir = dataset_root / "metadata"
    xml_dir = dataset_root / "XML"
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


def update(args):
    dataset_root = Path(args.dataset_root)
    metadata_path = dataset_root / "metadata" / "metadata.csv"
    df = pd.read_csv(metadata_path, dtype=str, keep_default_na=False).fillna("")
    for column in [
        "AIS_update_source_url",
        "AIS_update_fetch_time_utc",
        "AIS_update_candidate_gfw_vessel_id",
        "AIS_update_candidate_name",
        "AIS_update_candidate_match_note",
        "AIS_update_center_distance_km",
    ]:
        if column not in df.columns:
            df[column] = ""

    payload, fetched_at = fetch_vesselfinder_current(args.url)
    backup_dir = backup_metadata_and_xml(dataset_root)
    target = df["patch"].astype(str).eq(args.patch)
    if int(target.sum()) != 1:
        raise RuntimeError(f"Target patch tidak unik: {args.patch}, count={int(target.sum())}")

    scene_dt = parse_scene_datetime(df.loc[target, "scene"].iloc[0])
    ais_dt = fetched_at
    lrpd = clean(payload.get("lrpd"))
    rel_match = re.search(r"(\d+)\s*min", lrpd)
    if rel_match:
        ais_dt = fetched_at - timedelta(minutes=int(rel_match.group(1)))
    gap_hours = ""
    if scene_dt is not None:
        gap_hours = fmt_float(abs((ais_dt - scene_dt).total_seconds()) / 3600.0, 6)

    df.loc[target, "AIS_Longitude"] = fmt_float(payload["ship_lon"])
    df.loc[target, "AIS_Latitude"] = fmt_float(payload["ship_lat"])
    df.loc[target, "Sog"] = fmt_float(payload["ship_sog"], 6)
    df.loc[target, "Cog"] = fmt_float(payload["ship_cog"], 6)
    df.loc[target, "AIS_update_status"] = "filled_public_current_ais_not_scene_coincident"
    df.loc[target, "AIS_update_source_kind"] = "VESSELFINDER_PUBLIC_CURRENT_AIS_HTML"
    df.loc[target, "AIS_update_source_dataset"] = "VesselFinder public vessel page"
    df.loc[target, "AIS_update_source_file"] = ""
    df.loc[target, "AIS_update_source_cache"] = ""
    df.loc[target, "AIS_update_source_url"] = args.url
    df.loc[target, "AIS_update_fetch_time_utc"] = fetched_at.isoformat()
    df.loc[target, "AIS_update_datetime"] = ais_dt.isoformat()
    df.loc[target, "AIS_update_time_gap_hours"] = gap_hours
    df.loc[target, "AIS_update_note"] = (
        f"Current AIS from VesselFinder public HTML data-json, lrpd={lrpd!r}. "
        "This is not scene-coincident and should not be treated as the Sentinel-1 crop-time AIS position."
    )
    df.loc[target, "AIS_update_candidate_gfw_vessel_id"] = ""
    df.loc[target, "AIS_update_candidate_name"] = ""
    df.loc[target, "AIS_update_candidate_match_note"] = "current_public_ais_by_imo_mmsi_page"
    df.loc[target, "AIS_update_center_distance_km"] = ""
    df.loc[target, "SOG_COG_method"] = "VesselFinder current AIS speed/course fields"

    write_metadata_files(df, dataset_root)
    run_xml_builders(dataset_root)

    metrics = PROJECT_ROOT / "outputs" / "metrics"
    metrics.mkdir(parents=True, exist_ok=True)
    report_path = metrics / "fcp64_true_champion_vesselfinder_current_ais_update.csv"
    df.loc[target].to_csv(report_path, index=False)
    summary_path = metrics / "fcp64_true_champion_vesselfinder_current_ais_update_summary.md"
    summary_path.write_text(
        "\n".join(
            [
                "# TRUE CHAMPION VesselFinder Current AIS Update",
                "",
                f"- Dataset: `{dataset_root}`",
                f"- Backup metadata/XML: `{backup_dir}`",
                f"- Source URL: `{args.url}`",
                f"- Fetch time UTC: `{fetched_at.isoformat()}`",
                f"- VesselFinder lrpd: `{lrpd}`",
                f"- AIS lat/lon: `{payload['ship_lat']}`, `{payload['ship_lon']}`",
                f"- SOG/COG: `{payload['ship_sog']}`, `{payload['ship_cog']}`",
                "",
                "Important: this is public current AIS from VesselFinder, not the AIS position at Sentinel-1 scene time.",
                "",
                f"- Row report: `{report_path}`",
            ]
        ),
        encoding="utf-8",
    )

    print(f"Dataset: {dataset_root}")
    print(f"Backup metadata/XML: {backup_dir}")
    print(f"Source URL: {args.url}")
    print(f"Fetch time UTC: {fetched_at.isoformat()}")
    print(f"VesselFinder lrpd: {lrpd}")
    print(f"AIS lat/lon: {payload['ship_lat']}, {payload['ship_lon']}")
    print(f"SOG/COG: {payload['ship_sog']}, {payload['ship_cog']}")
    print(f"Output: {summary_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    parser.add_argument("--patch", default=TARGET_PATCH)
    parser.add_argument("--url", default=VESSELFINDER_URL)
    args = parser.parse_args()
    update(args)


if __name__ == "__main__":
    main()
