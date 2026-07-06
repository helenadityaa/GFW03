import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DATASET_ROOT = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_CARGO_PASSENGER_64_FINAL"
)
GFW_REPORT_URL = "https://gateway.api.globalfishingwatch.org/v3/4wings/report"
GFW_PRESENCE_DATASET = "public-global-presence:latest"
WORLD_POLYGON = {
    "type": "Polygon",
    "coordinates": [[[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]],
}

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


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return math.nan
    return value if math.isfinite(value) else math.nan


def fmt_float(value, places=8):
    value = number(value)
    if not math.isfinite(value):
        return ""
    return f"{value:.{places}f}".rstrip("0").rstrip(".")


def parse_scene_datetime(scene):
    match = re.search(r"_(\d{8}T\d{6})_", clean(scene))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)


def parse_gfw_datetime(value):
    text = clean(value).replace("Z", "+00:00")
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            parsed = datetime.strptime(text, fmt)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def load_token(token_file):
    token = os.getenv("GFW_API_TOKEN", "").strip()
    if token:
        return token
    token_path = Path(token_file)
    if not token_path.is_absolute():
        token_path = REPO_ROOT / token_path
    text = token_path.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"API_TOKEN\s*=\s*'([^']+)'", text)
    if not match:
        raise RuntimeError(f"Token GFW tidak ditemukan di {token_path}")
    return match.group(1)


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


def initial_bearing(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, map(float, [lat1, lon1, lat2, lon2]))
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def cache_key(row, days):
    return "|".join(
        [
            clean(row.get("patch")),
            clean(row.get("gfw_vessel_id")),
            clean(row.get("MMSI")),
            clean(row.get("scene")),
            f"days={days}",
            "global_id_filter",
        ]
    )


def extract_report_rows(data):
    rows = []
    for entry in data.get("entries", []):
        if not isinstance(entry, dict):
            continue
        for value in entry.values():
            if isinstance(value, list):
                rows.extend(item for item in value if isinstance(item, dict))
    return rows


def query_global_presence(token, row, days, retries, retry_wait):
    scene_dt = parse_scene_datetime(row.get("scene"))
    vessel_id = clean(row.get("gfw_vessel_id"))
    if scene_dt is None:
        raise RuntimeError("timestamp scene tidak dapat dibaca")
    if not vessel_id:
        raise RuntimeError("gfw_vessel_id kosong")

    start = (scene_dt - timedelta(days=days)).date().isoformat()
    end = (scene_dt + timedelta(days=days + 1)).date().isoformat()
    params = {
        "datasets[0]": GFW_PRESENCE_DATASET,
        "date-range": f"{start},{end}",
        "spatial-resolution": "LOW",
        "temporal-resolution": "HOURLY",
        "spatial-aggregation": "false",
        "format": "JSON",
        "filters[0]": f"id='{vessel_id}'",
    }
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    last_error = ""
    for attempt in range(1, retries + 1):
        try:
            response = requests.post(
                GFW_REPORT_URL,
                headers=headers,
                params=params,
                json={"geojson": WORLD_POLYGON},
                timeout=240,
            )
            if response.status_code == 429 and attempt < retries:
                wait = int(response.headers.get("Retry-After", retry_wait))
                time.sleep(wait)
                continue
            if response.ok:
                return {
                    "rows": extract_report_rows(response.json()),
                    "error": "",
                    "date_range": f"{start},{end}",
                    "days_each_side": days,
                }
            last_error = f"HTTP {response.status_code}: {response.text[:500]}"
        except requests.RequestException as exc:
            last_error = str(exc)
        if attempt < retries:
            time.sleep(retry_wait)
    return {
        "rows": [],
        "error": last_error or "GFW report request gagal",
        "date_range": f"{start},{end}",
        "days_each_side": days,
    }


def point_from_row(item):
    dt = parse_gfw_datetime(item.get("date"))
    lat = number(item.get("lat"))
    lon = number(item.get("lon"))
    if dt is None or not math.isfinite(lat) or not math.isfinite(lon):
        return None
    return {"dt": dt, "lat": lat, "lon": lon, "raw": item}


def select_motion_pair(points, scene_dt):
    points = sorted(points, key=lambda point: point["dt"])
    before = [point for point in points if point["dt"] <= scene_dt]
    after = [point for point in points if point["dt"] >= scene_dt]
    if before and after:
        start = max(before, key=lambda point: point["dt"])
        end = min(after, key=lambda point: point["dt"])
        if start["dt"] != end["dt"]:
            return start, end, "bracketing_before_after_global_vessel"
    pairs = []
    for idx in range(len(points) - 1):
        start = points[idx]
        end = points[idx + 1]
        if start["dt"] == end["dt"]:
            continue
        midpoint = start["dt"] + (end["dt"] - start["dt"]) / 2
        pairs.append((abs((scene_dt - midpoint).total_seconds()), start, end))
    if not pairs:
        return None, None, ""
    _, start, end = min(pairs, key=lambda item: item[0])
    return start, end, "nearest_consecutive_pair_global_vessel"


def build_result(row, rows, source_cache):
    scene_dt = parse_scene_datetime(row.get("scene"))
    points = [point_from_row(item) for item in rows]
    points = [point for point in points if point is not None]
    if scene_dt is None:
        return {"retry_status": "UNRESOLVED_SCENE_TIME_INVALID"}
    if not points:
        return {"retry_status": "UNRESOLVED_GLOBAL_ID_FILTER_NO_ROWS"}

    nearest = min(points, key=lambda point: abs((point["dt"] - scene_dt).total_seconds()))
    gap_hours = abs((nearest["dt"] - scene_dt).total_seconds()) / 3600.0
    center_distance_km = haversine_km(
        row.get("Center_latitude"),
        row.get("Center_longitude"),
        nearest["lat"],
        nearest["lon"],
    )
    start, end, method = select_motion_pair(points, scene_dt)

    sog = ""
    cog = ""
    motion_hours = ""
    motion_distance_km = ""
    if start is not None and end is not None:
        hours = (end["dt"] - start["dt"]).total_seconds() / 3600.0
        distance = haversine_km(start["lat"], start["lon"], end["lat"], end["lon"])
        if hours > 0 and math.isfinite(distance):
            motion_hours = fmt_float(hours, 6)
            motion_distance_km = fmt_float(distance, 6)
            sog = fmt_float(distance / hours / 1.852, 6)
            if distance > 0.001:
                cog = fmt_float(initial_bearing(start["lat"], start["lon"], end["lat"], end["lon"]), 6)

    return {
        "retry_status": "FOUND_GFW_GLOBAL_ID_FILTER",
        "AIS_Longitude": fmt_float(nearest["lon"], 8),
        "AIS_Latitude": fmt_float(nearest["lat"], 8),
        "Sog": sog,
        "Cog": cog,
        "AIS_update_status": "filled_best_available_global_vessel_retry",
        "AIS_update_source_kind": "GFW_REPORT_AIS_PRESENCE_HOURLY_GLOBAL_ID_FILTER",
        "AIS_update_source_dataset": GFW_PRESENCE_DATASET,
        "AIS_update_source_file": str(source_cache),
        "AIS_update_source_cache": str(source_cache),
        "AIS_update_datetime": nearest["dt"].isoformat(),
        "AIS_update_time_gap_hours": fmt_float(gap_hours, 6),
        "AIS_update_note": (
            "Best available global GFW AIS Vessel Presence point for same gfw_vessel_id; "
            "check AIS_update_time_gap_hours and retry_center_distance_km before treating it as scene-coincident."
        ),
        "SOG_COG_method": method,
        "retry_center_distance_km": fmt_float(center_distance_km, 6),
        "retry_raw_row_json": json.dumps(nearest["raw"], ensure_ascii=False, sort_keys=True),
        "motion_start_datetime": start["dt"].isoformat() if start else "",
        "motion_start_lat": fmt_float(start["lat"], 8) if start else "",
        "motion_start_lon": fmt_float(start["lon"], 8) if start else "",
        "motion_end_datetime": end["dt"].isoformat() if end else "",
        "motion_end_lat": fmt_float(end["lat"], 8) if end else "",
        "motion_end_lon": fmt_float(end["lon"], 8) if end else "",
        "motion_hours": motion_hours,
        "motion_distance_km": motion_distance_km,
        "retry_unresolved_reason": "",
    }


def backup_metadata_and_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_global_retry_ais_update_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    return backup_dir


def write_metadata_files(df, dataset_root):
    for name in SHIP_METADATA_FILES:
        df.to_csv(dataset_root / "metadata" / name, index=False)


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


def retry(args):
    dataset_root = Path(args.dataset_root)
    metadata_path = dataset_root / "metadata" / "metadata.csv"
    df = pd.read_csv(metadata_path, dtype=str, keep_default_na=False).fillna("")
    unresolved = df[df["AIS_Longitude"].astype(str).str.strip().eq("")].copy()
    cache_path = Path(args.cache_json)
    if not cache_path.is_absolute():
        cache_path = PROJECT_ROOT / cache_path
    cache = {}
    if cache_path.exists():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))

    token = load_token(args.token_file)
    results = {}
    for idx, (_, row) in enumerate(unresolved.iterrows(), start=1):
        patch = clean(row.get("patch"))
        selected_entry = None
        query_errors = []
        for days in args.day_windows:
            key = cache_key(row, days)
            if key not in cache or args.force_query:
                cache[key] = query_global_presence(
                    token,
                    row,
                    days=days,
                    retries=args.retries,
                    retry_wait=args.retry_wait_seconds,
                )
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
                if args.sleep_seconds:
                    time.sleep(args.sleep_seconds)
            entry = cache[key]
            if entry.get("rows"):
                selected_entry = entry
                break
            query_errors.append(clean(entry.get("error")) or f"NO_ROWS_days_{days}")

        if selected_entry is None:
            results[patch] = {
                "retry_status": "UNRESOLVED_GLOBAL_ID_FILTER_NO_ROWS",
                "retry_unresolved_reason": "; ".join(query_errors),
            }
        else:
            results[patch] = build_result(row, selected_entry["rows"], cache_path)
            results[patch]["retry_date_range"] = selected_entry.get("date_range", "")
            results[patch]["retry_days_each_side"] = clean(selected_entry.get("days_each_side"))

        if idx % args.progress_every == 0 or idx == len(unresolved):
            print(f"Global vessel AIS retry progress: {idx}/{len(unresolved)}")

    backup_dir = backup_metadata_and_xml(dataset_root)
    rows = []
    for row in df.to_dict(orient="records"):
        patch = clean(row.get("patch"))
        result = results.get(patch)
        if result and result.get("retry_status") == "FOUND_GFW_GLOBAL_ID_FILTER":
            for column in [
                "AIS_Longitude",
                "AIS_Latitude",
                "Sog",
                "Cog",
                "AIS_update_status",
                "AIS_update_source_kind",
                "AIS_update_source_dataset",
                "AIS_update_source_file",
                "AIS_update_source_cache",
                "AIS_update_datetime",
                "AIS_update_time_gap_hours",
                "AIS_update_note",
                "SOG_COG_method",
            ]:
                row[column] = result.get(column, "")
        rows.append(row)
    updated = pd.DataFrame(rows).fillna("")
    write_metadata_files(updated, dataset_root)
    run_xml_builders(dataset_root)

    metrics = PROJECT_ROOT / "outputs" / "metrics"
    metrics.mkdir(parents=True, exist_ok=True)
    report_rows = []
    for _, row in unresolved.iterrows():
        patch = clean(row.get("patch"))
        out = {
            "category": clean(row.get("category")),
            "patch": patch,
            "MMSI": clean(row.get("MMSI")),
            "Name": clean(row.get("Name")),
            "scene": clean(row.get("scene")),
            "gfw_vessel_id": clean(row.get("gfw_vessel_id")),
            "Center_longitude": clean(row.get("Center_longitude")),
            "Center_latitude": clean(row.get("Center_latitude")),
        }
        out.update(results.get(patch, {}))
        report_rows.append(out)
    report = pd.DataFrame(report_rows).fillna("")
    report_path = metrics / "fcp64_unresolved_33_global_vessel_retry_report.csv"
    found_path = metrics / "fcp64_unresolved_33_global_vessel_retry_found_rows.csv"
    still_path = metrics / "fcp64_unresolved_33_global_vessel_retry_still_unresolved.csv"
    report.to_csv(report_path, index=False)
    report[report["retry_status"] == "FOUND_GFW_GLOBAL_ID_FILTER"].to_csv(found_path, index=False)
    report[report["retry_status"] != "FOUND_GFW_GLOBAL_ID_FILTER"].to_csv(still_path, index=False)

    total_filled = int(updated["AIS_Longitude"].astype(str).str.strip().ne("").sum())
    found_retry = int((report["retry_status"] == "FOUND_GFW_GLOBAL_ID_FILTER").sum())
    summary_path = metrics / "fcp64_unresolved_33_global_vessel_retry_summary.md"
    summary_path.write_text(
        "\n".join(
            [
                "# FCP64 Unresolved 33 AIS Global Vessel Retry Summary",
                "",
                f"- Dataset: `{dataset_root}`",
                f"- Backup metadata/XML: `{backup_dir}`",
                f"- Retried rows: {len(unresolved)}",
                f"- Newly found by global `gfw_vessel_id` filter: {found_retry}",
                f"- Still unresolved after retry: {len(unresolved) - found_retry}",
                f"- Dataset AIS lat/lon filled after retry: {total_filled}/{len(updated)}",
                f"- Cache: `{cache_path}`",
                "",
                "Source: GFW AIS Vessel Presence `public-global-presence:latest` via 4wings report API, filtered by exact `gfw_vessel_id`.",
                "",
                "Important: these retry rows are global best-available positions for the same GFW vessel id. Use `AIS_update_time_gap_hours` and `retry_center_distance_km` from the report before treating them as scene-coincident.",
                "",
                f"- Full report: `{report_path}`",
                f"- Found rows: `{found_path}`",
                f"- Still unresolved: `{still_path}`",
            ]
        ),
        encoding="utf-8",
    )

    print(f"Dataset: {dataset_root}")
    print(f"Backup metadata/XML: {backup_dir}")
    print(f"Newly found: {found_retry}/{len(unresolved)}")
    print(f"Dataset AIS_Longitude filled: {total_filled}/{len(updated)}")
    print(f"Output: {summary_path}")
    print(f"Output: {report_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    parser.add_argument(
        "--cache_json",
        default="outputs/cache/gfw_ais_presence_unresolved_33_global_vessel_retry_cache.json",
    )
    parser.add_argument("--token_file", default="ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py")
    parser.add_argument("--day_windows", type=int, nargs="+", default=[0, 7, 30])
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry_wait_seconds", type=int, default=10)
    parser.add_argument("--sleep_seconds", type=float, default=0.2)
    parser.add_argument("--progress_every", type=int, default=5)
    parser.add_argument("--force_query", action="store_true")
    args = parser.parse_args()
    retry(args)


if __name__ == "__main__":
    main()
