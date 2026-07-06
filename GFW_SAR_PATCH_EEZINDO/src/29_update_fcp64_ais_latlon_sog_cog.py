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
OLD_AIS_REPORT = PROJECT_ROOT / "outputs" / "metrics" / "fcp64_ais_best_available_report.csv"
GFW_REPORT_URL = "https://gateway.api.globalfishingwatch.org/v3/4wings/report"
GFW_PRESENCE_DATASET = "public-global-presence:latest"

SHIP_METADATA_FILES = [
    "metadata_with_vv_vh_gfw_ais_identity.csv",
    "metadata_gfw_ais_identity.csv",
    "metadata.csv",
    "dataset_metadata.csv",
]

PROVENANCE_COLUMNS = [
    "AIS_update_status",
    "AIS_update_source_kind",
    "AIS_update_source_dataset",
    "AIS_update_source_file",
    "AIS_update_source_cache",
    "AIS_update_datetime",
    "AIS_update_time_gap_hours",
    "AIS_update_note",
    "SOG_COG_method",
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


def mmsi_text(value):
    text = clean(value)
    if not text:
        return ""
    try:
        value = float(text)
    except ValueError:
        return text
    if math.isfinite(value) and value.is_integer():
        return str(int(value))
    return text


def parse_scene_datetime(scene):
    match = re.search(r"_(\d{8}T\d{6})_", clean(scene))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)


def parse_gfw_datetime(value):
    text = clean(value)
    if not text:
        return None
    text = text.replace("Z", "+00:00")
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


def iso_datetime(value):
    dt = parse_gfw_datetime(value)
    if dt is None:
        return clean(value)
    return dt.isoformat()


def fmt_float(value, places=6):
    if not math.isfinite(number(value)):
        return ""
    return f"{float(value):.{places}f}".rstrip("0").rstrip(".")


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


def extract_report_rows(data):
    rows = []
    for entry in data.get("entries", []):
        if not isinstance(entry, dict):
            continue
        for value in entry.values():
            if isinstance(value, list):
                rows.extend(item for item in value if isinstance(item, dict))
    return rows


def report_date_range(scene_dt, days):
    start = (scene_dt - timedelta(days=days)).date()
    end = (scene_dt + timedelta(days=days + 1)).date()
    return start.isoformat(), end.isoformat()


def request_presence_rows(token, row, bbox_half_degrees, days, use_flag, retries, retry_wait):
    scene_dt = parse_scene_datetime(row.get("scene"))
    if scene_dt is None:
        raise RuntimeError("timestamp scene tidak dapat dibaca")
    lat = number(row.get("Center_latitude"))
    lon = number(row.get("Center_longitude"))
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise RuntimeError("Center_latitude/Center_longitude tidak valid")

    start_date, end_date = report_date_range(scene_dt, days)
    payload = {
        "geojson": {
            "type": "Polygon",
            "coordinates": [
                [
                    [lon - bbox_half_degrees, lat - bbox_half_degrees],
                    [lon + bbox_half_degrees, lat - bbox_half_degrees],
                    [lon + bbox_half_degrees, lat + bbox_half_degrees],
                    [lon - bbox_half_degrees, lat + bbox_half_degrees],
                    [lon - bbox_half_degrees, lat - bbox_half_degrees],
                ]
            ],
        }
    }
    params = {
        "datasets[0]": GFW_PRESENCE_DATASET,
        "date-range": f"{start_date},{end_date}",
        "spatial-resolution": "HIGH",
        "temporal-resolution": "HOURLY",
        "spatial-aggregation": "false",
        "format": "JSON",
    }
    flag = clean(row.get("gfw_flag"))
    if use_flag and flag:
        params["filters[0]"] = f"flag='{flag}'"

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    last_error = ""
    for attempt in range(1, retries + 1):
        try:
            response = requests.post(
                GFW_REPORT_URL,
                headers=headers,
                params=params,
                json=payload,
                timeout=240,
            )
            if response.status_code == 429 and attempt < retries:
                wait = int(response.headers.get("Retry-After", retry_wait))
                time.sleep(wait)
                continue
            if response.ok:
                rows = extract_report_rows(response.json())
                mmsi = mmsi_text(row.get("MMSI"))
                return [
                    item
                    for item in rows
                    if mmsi_text(item.get("mmsi")) == mmsi
                ]
            last_error = f"HTTP {response.status_code}: {response.text[:500]}"
        except requests.RequestException as exc:
            last_error = str(exc)
        if attempt < retries:
            time.sleep(retry_wait)
    raise RuntimeError(last_error or "GFW report request gagal")


def query_presence_best_effort(token, row, retries, retry_wait):
    attempts = [
        (0.35, 1, True),
        (0.75, 1, True),
        (1.25, 3, True),
        (1.25, 3, False),
    ]
    errors = []
    for bbox_half, days, use_flag in attempts:
        try:
            rows = request_presence_rows(
                token,
                row,
                bbox_half_degrees=bbox_half,
                days=days,
                use_flag=use_flag,
                retries=retries,
                retry_wait=retry_wait,
            )
        except RuntimeError as exc:
            errors.append(str(exc))
            continue
        if rows:
            return {
                "rows": rows,
                "error": "",
                "query": {
                    "bbox_half_degrees": bbox_half,
                    "days_each_side": days,
                    "used_flag_filter": use_flag,
                },
            }
    return {"rows": [], "error": "; ".join(errors) or "NO_GFW_REPORT_ROWS", "query": {}}


def cache_key(row):
    return "|".join(
        [
            clean(row.get("scene")),
            mmsi_text(row.get("MMSI")),
            clean(row.get("Center_latitude")),
            clean(row.get("Center_longitude")),
            clean(row.get("gfw_vessel_id")),
        ]
    )


def point_from_report_row(item):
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
            return start, end, "bracketing_before_after"

    if len(points) < 2:
        return None, None, ""

    pairs = []
    for idx in range(len(points) - 1):
        start = points[idx]
        end = points[idx + 1]
        if start["dt"] == end["dt"]:
            continue
        midpoint_gap = abs(
            (
                scene_dt
                - (start["dt"] + (end["dt"] - start["dt"]) / 2)
            ).total_seconds()
        )
        pairs.append((midpoint_gap, start, end))
    if not pairs:
        return None, None, ""
    _, start, end = min(pairs, key=lambda item: item[0])
    return start, end, "nearest_consecutive_pair"


def build_result_from_presence(row, presence_rows, source_cache):
    scene_dt = parse_scene_datetime(row.get("scene"))
    if scene_dt is None:
        return {"search_result": "UNRESOLVED_SCENE_TIME_INVALID"}

    points = [point_from_report_row(item) for item in presence_rows]
    points = [point for point in points if point is not None]
    if not points:
        return {"search_result": "UNRESOLVED_NO_VALID_GFW_REPORT_POINTS"}

    nearest = min(points, key=lambda point: abs((point["dt"] - scene_dt).total_seconds()))
    time_gap_hours = abs((nearest["dt"] - scene_dt).total_seconds()) / 3600.0
    start, end, motion_method = select_motion_pair(points, scene_dt)
    sog = ""
    cog = ""
    motion_hours = ""
    motion_distance_km = ""
    if start is not None and end is not None:
        hours = (end["dt"] - start["dt"]).total_seconds() / 3600.0
        distance = haversine_km(start["lat"], start["lon"], end["lat"], end["lon"])
        if hours > 0 and math.isfinite(distance):
            motion_hours = fmt_float(hours)
            motion_distance_km = fmt_float(distance)
            sog = fmt_float(distance / hours / 1.852)
            if distance > 0.001:
                cog = fmt_float(initial_bearing(start["lat"], start["lon"], end["lat"], end["lon"]))

    return {
        "search_result": "FOUND_GFW_REPORT_AIS_PRESENCE_HOURLY",
        "found_AIS_Longitude": fmt_float(nearest["lon"], places=8),
        "found_AIS_Latitude": fmt_float(nearest["lat"], places=8),
        "found_AIS_datetime": nearest["dt"].isoformat(),
        "found_AIS_time_gap_hours": fmt_float(time_gap_hours),
        "found_AIS_source_kind": "GFW_REPORT_AIS_PRESENCE_HOURLY",
        "found_AIS_source_dataset": GFW_PRESENCE_DATASET,
        "found_AIS_source_cache": source_cache,
        "found_AIS_query_source": "GFW 4wings report API queried for cargo extra50 after merge",
        "found_AIS_raw_row_json": json.dumps(nearest["raw"], ensure_ascii=False, sort_keys=True),
        "SOG_knots_best_available": sog,
        "COG_degrees_best_available": cog,
        "SOG_COG_method": motion_method if sog or cog else "",
        "motion_start_datetime": start["dt"].isoformat() if start else "",
        "motion_start_lat": fmt_float(start["lat"], places=8) if start else "",
        "motion_start_lon": fmt_float(start["lon"], places=8) if start else "",
        "motion_end_datetime": end["dt"].isoformat() if end else "",
        "motion_end_lat": fmt_float(end["lat"], places=8) if end else "",
        "motion_end_lon": fmt_float(end["lon"], places=8) if end else "",
        "motion_hours": motion_hours,
        "motion_distance_km": motion_distance_km,
        "unresolved_reason": "",
    }


def backup_metadata_and_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_ais_latlon_sog_cog_update_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    return backup_dir


def load_old_report(path):
    if not path.exists():
        return {}
    report = pd.read_csv(path, dtype=str, keep_default_na=False).fillna("")
    out = {}
    for row in report.to_dict(orient="records"):
        patch = clean(row.get("patch"))
        if patch:
            out[patch] = row
    return out


def is_extra50_cargo(row):
    return clean(row.get("category")) == "Cargo" and Path(clean(row.get("patch"))).stem.endswith("_vv")


def result_from_old_report(row, old_by_patch):
    patch = clean(row.get("patch"))
    old = old_by_patch.get(patch)
    if not old:
        return None
    result = dict(old)
    if clean(old.get("found_AIS_Longitude")) and clean(old.get("found_AIS_Latitude")):
        result["AIS_update_source_file"] = str(OLD_AIS_REPORT)
        return result
    result["AIS_update_source_file"] = str(OLD_AIS_REPORT)
    return result


def update_row_from_result(row, result, source_file, source_cache):
    found_lon = clean(result.get("found_AIS_Longitude"))
    found_lat = clean(result.get("found_AIS_Latitude"))
    if found_lon and found_lat:
        row["AIS_Longitude"] = found_lon
        row["AIS_Latitude"] = found_lat
        row["AIS_update_status"] = "filled_best_available"
        row["AIS_update_source_kind"] = clean(result.get("found_AIS_source_kind"))
        row["AIS_update_source_dataset"] = clean(result.get("found_AIS_source_dataset"))
        row["AIS_update_source_file"] = source_file
        row["AIS_update_source_cache"] = source_cache or clean(result.get("found_AIS_source_cache"))
        row["AIS_update_datetime"] = iso_datetime(result.get("found_AIS_datetime"))
        row["AIS_update_time_gap_hours"] = clean(result.get("found_AIS_time_gap_hours"))
        row["AIS_update_note"] = (
            "Best available from GFW AIS Vessel Presence hourly positions; "
            "not original onboard AIS broadcast columns."
        )
    else:
        row["AIS_update_status"] = clean(result.get("search_result")) or "unresolved"
        row["AIS_update_source_file"] = source_file
        row["AIS_update_source_cache"] = source_cache or clean(result.get("found_AIS_source_cache"))
        row["AIS_update_note"] = clean(result.get("unresolved_reason")) or "AIS lat/lon not found"

    sog = clean(result.get("SOG_knots_best_available"))
    cog = clean(result.get("COG_degrees_best_available"))
    if sog:
        row["Sog"] = sog
    if cog:
        row["Cog"] = cog
    row["SOG_COG_method"] = clean(result.get("SOG_COG_method"))
    return row


def query_extra50_results(metadata, cache_path, token, args):
    cache = {}
    if cache_path.exists():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))

    results = {}
    extra_rows = [row for row in metadata.to_dict(orient="records") if is_extra50_cargo(row)]
    for index, row in enumerate(extra_rows, start=1):
        patch = clean(row.get("patch"))
        key = cache_key(row)
        if key not in cache or args.force_query:
            cache[key] = query_presence_best_effort(
                token,
                row,
                retries=args.retries,
                retry_wait=args.retry_wait_seconds,
            )
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
            if args.sleep_seconds:
                time.sleep(args.sleep_seconds)
        cached = cache.get(key, {})
        if cached.get("rows"):
            results[patch] = build_result_from_presence(row, cached["rows"], str(cache_path))
        else:
            results[patch] = {
                "search_result": "UNRESOLVED_GFW_REPORT_NO_ROWS",
                "found_AIS_source_kind": "GFW_REPORT_AIS_PRESENCE_HOURLY",
                "found_AIS_source_dataset": GFW_PRESENCE_DATASET,
                "found_AIS_source_cache": str(cache_path),
                "unresolved_reason": clean(cached.get("error")) or "NO_GFW_REPORT_ROWS",
            }
        if index % args.progress_every == 0 or index == len(extra_rows):
            print(f"Cargo extra50 AIS query/apply progress: {index}/{len(extra_rows)}")
    return results


def write_metadata_files(metadata, dataset_root):
    metadata_dir = dataset_root / "metadata"
    for name in SHIP_METADATA_FILES:
        metadata.to_csv(metadata_dir / name, index=False)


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


def report_row_from_metadata(row, result):
    fields = [
        "category",
        "patch",
        "scene",
        "MMSI",
        "Name",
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
    ]
    out = {field: clean(row.get(field)) for field in fields}
    out.update(
        {
            "search_result": clean(result.get("search_result")),
            "found_AIS_raw_row_json": clean(result.get("found_AIS_raw_row_json")),
            "motion_start_datetime": clean(result.get("motion_start_datetime")),
            "motion_start_lat": clean(result.get("motion_start_lat")),
            "motion_start_lon": clean(result.get("motion_start_lon")),
            "motion_end_datetime": clean(result.get("motion_end_datetime")),
            "motion_end_lat": clean(result.get("motion_end_lat")),
            "motion_end_lon": clean(result.get("motion_end_lon")),
            "motion_hours": clean(result.get("motion_hours")),
            "motion_distance_km": clean(result.get("motion_distance_km")),
            "unresolved_reason": clean(result.get("unresolved_reason")),
        }
    )
    return out


def write_reports(updated, applied_results, backup_dir, cache_path, args):
    metrics = PROJECT_ROOT / "outputs" / "metrics"
    metrics.mkdir(parents=True, exist_ok=True)
    rows = [
        report_row_from_metadata(row, applied_results.get(clean(row.get("patch")), {}))
        for row in updated.to_dict(orient="records")
    ]
    report = pd.DataFrame(rows)
    report_path = metrics / "fcp64_after_cargo_extra50_ais_latlon_sog_cog_report.csv"
    found_path = metrics / "fcp64_after_cargo_extra50_ais_latlon_sog_cog_found_rows.csv"
    unresolved_path = metrics / "fcp64_after_cargo_extra50_ais_latlon_sog_cog_unresolved_rows.csv"
    report.to_csv(report_path, index=False)
    report[report["AIS_update_status"] == "filled_best_available"].to_csv(found_path, index=False)
    report[report["AIS_update_status"] != "filled_best_available"].to_csv(unresolved_path, index=False)

    total = len(updated)
    ais_filled = int(updated["AIS_Longitude"].astype(str).str.strip().ne("").sum())
    sog_filled = int(updated["Sog"].astype(str).str.strip().ne("").sum())
    cog_filled = int(updated["Cog"].astype(str).str.strip().ne("").sum())
    extra = updated[updated.apply(is_extra50_cargo, axis=1)]
    extra_ais = int(extra["AIS_Longitude"].astype(str).str.strip().ne("").sum())
    extra_sog = int(extra["Sog"].astype(str).str.strip().ne("").sum())
    extra_cog = int(extra["Cog"].astype(str).str.strip().ne("").sum())

    summary_path = metrics / "fcp64_after_cargo_extra50_ais_latlon_sog_cog_summary.md"
    summary_path.write_text(
        "\n".join(
            [
                "# FCP64 AIS Lat/Lon SOG/COG Update Summary",
                "",
                f"- Dataset: `{args.dataset_root}`",
                f"- Backup metadata/XML: `{backup_dir}`",
                f"- Total rows: {total}",
                f"- AIS lat/lon filled: {ais_filled}",
                f"- SOG filled: {sog_filled}",
                f"- COG filled: {cog_filled}",
                f"- Still unresolved AIS lat/lon: {total - ais_filled}",
                f"- Cargo extra50 AIS lat/lon filled: {extra_ais}/50",
                f"- Cargo extra50 SOG filled: {extra_sog}/50",
                f"- Cargo extra50 COG filled: {extra_cog}/50",
                "",
                "## Sources",
                "",
                f"- Old 534-row best available report: `{OLD_AIS_REPORT}`",
                f"- New cargo extra50 GFW cache: `{cache_path}`",
                f"- GFW AIS Vessel Presence dataset: `{GFW_PRESENCE_DATASET}` via `{GFW_REPORT_URL}`",
                "",
                "Note: `Sog` and `Cog` are best-available values derived from GFW hourly AIS Vessel Presence point pairs when possible. They are not raw onboard AIS broadcast SOG/COG fields.",
                "",
                "## Files",
                "",
                f"- Full report: `{report_path}`",
                f"- Found rows: `{found_path}`",
                f"- Unresolved rows: `{unresolved_path}`",
            ]
        ),
        encoding="utf-8",
    )
    return report_path, found_path, unresolved_path, summary_path


def update(args):
    dataset_root = Path(args.dataset_root)
    metadata_path = dataset_root / "metadata" / "metadata.csv"
    metadata = pd.read_csv(metadata_path, dtype=str, keep_default_na=False).fillna("")

    for column in PROVENANCE_COLUMNS:
        if column not in metadata.columns:
            metadata[column] = ""

    backup_dir = backup_metadata_and_xml(dataset_root)
    old_by_patch = load_old_report(Path(args.old_report))
    cache_path = Path(args.cache_json)
    if not cache_path.is_absolute():
        cache_path = PROJECT_ROOT / cache_path

    token = load_token(args.token_file)
    extra_results = query_extra50_results(metadata, cache_path, token, args)

    applied_results = {}
    rows = []
    for row in metadata.to_dict(orient="records"):
        patch = clean(row.get("patch"))
        result = None
        source_file = ""
        source_cache = ""
        if patch in extra_results:
            result = extra_results[patch]
            source_file = str(cache_path)
            source_cache = str(cache_path)
        else:
            result = result_from_old_report(row, old_by_patch)
            if result is not None:
                source_file = str(Path(args.old_report))
                source_cache = clean(result.get("found_AIS_source_cache"))

        if result is None:
            result = {
                "search_result": "UNRESOLVED_NOT_IN_AIS_SEARCH_REPORT",
                "unresolved_reason": "row tidak ada di old AIS report dan bukan cargo extra50",
            }
            source_file = str(Path(args.old_report))

        row = update_row_from_result(row, result, source_file, source_cache)
        applied_results[patch] = result
        rows.append(row)

    updated = pd.DataFrame(rows).fillna("")
    write_metadata_files(updated, dataset_root)
    run_xml_builders(dataset_root)
    outputs = write_reports(updated, applied_results, backup_dir, cache_path, args)

    print(f"Dataset: {dataset_root}")
    print(f"Backup metadata/XML: {backup_dir}")
    print(f"AIS_Longitude filled: {updated['AIS_Longitude'].astype(str).str.strip().ne('').sum()}/{len(updated)}")
    print(f"Sog filled: {updated['Sog'].astype(str).str.strip().ne('').sum()}/{len(updated)}")
    print(f"Cog filled: {updated['Cog'].astype(str).str.strip().ne('').sum()}/{len(updated)}")
    for path in outputs:
        print(f"Output: {path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    parser.add_argument("--old_report", default=str(OLD_AIS_REPORT))
    parser.add_argument(
        "--cache_json",
        default="outputs/cache/gfw_ais_presence_cargo_extra50_after_merge_cache.json",
    )
    parser.add_argument("--token_file", default="ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry_wait_seconds", type=int, default=10)
    parser.add_argument("--sleep_seconds", type=float, default=0.2)
    parser.add_argument("--progress_every", type=int, default=10)
    parser.add_argument("--force_query", action="store_true")
    args = parser.parse_args()
    update(args)


if __name__ == "__main__":
    main()
