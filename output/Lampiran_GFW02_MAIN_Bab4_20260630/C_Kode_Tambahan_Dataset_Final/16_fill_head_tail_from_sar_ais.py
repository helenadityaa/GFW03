import argparse
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import rasterio
import requests


GFW_REPORT_URL = "https://gateway.api.globalfishingwatch.org/v3/4wings/report"
GFW_PRESENCE_DATASET = "public-global-presence:latest"
EVIDENCE_COLUMNS = [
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
]


def clean_text(value):
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() == "nan":
        return ""
    if re.fullmatch(r"\d+\.0", text):
        return text[:-2]
    return text


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def parse_scene_datetime(scene):
    match = re.search(r"_(\d{8}T\d{6})_", clean_text(scene))
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(
        tzinfo=timezone.utc
    )


def parse_gfw_datetime(value):
    text = clean_text(value)
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def load_token(token_file):
    env_token = os.getenv("GFW_API_TOKEN", "").strip()
    if env_token:
        return env_token
    text = Path(token_file).read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"API_TOKEN\s*=\s*'([^']+)'", text)
    if not match:
        raise RuntimeError("Token GFW tidak ditemukan")
    return match.group(1)


def haversine_km(lat1, lon1, lat2, lon2):
    values = [lat1, lon1, lat2, lon2]
    if any(not math.isfinite(number(value)) for value in values):
        return math.nan
    lat1, lon1, lat2, lon2 = map(math.radians, map(float, values))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 6371.0088 * 2 * math.asin(math.sqrt(a))


def initial_bearing(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, map(float, [lat1, lon1, lat2, lon2]))
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(
        dlon
    )
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def angular_difference_mod180(angle_a, angle_b):
    diff = abs((float(angle_a) % 180.0) - (float(angle_b) % 180.0))
    return min(diff, 180.0 - diff)


def circular_mean_mod180(angles):
    radians = np.radians(np.asarray(angles, dtype=float) * 2.0)
    value = math.degrees(
        math.atan2(float(np.sin(radians).mean()), float(np.cos(radians).mean()))
    )
    return (value / 2.0) % 180.0


def component_orientation(high_pass, percentile, center_x, center_y, max_center_distance):
    threshold = float(np.percentile(high_pass, percentile))
    mask = (high_pass >= threshold).astype(np.uint8)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
    candidates = []

    for label_id in range(1, count):
        area = int(stats[label_id, cv2.CC_STAT_AREA])
        if area < 4:
            continue
        centroid_x, centroid_y = centroids[label_id]
        center_distance = math.hypot(centroid_x - center_x, centroid_y - center_y)
        if center_distance > max_center_distance:
            continue

        yx = np.column_stack(np.where(labels == label_id))
        xy = yx[:, [1, 0]].astype(float)
        weights = high_pass[labels == label_id].astype(float) + 1.0
        mean = np.average(xy, axis=0, weights=weights)
        centered = xy - mean
        covariance = np.cov(centered.T, aweights=weights)
        eigenvalues, eigenvectors = np.linalg.eigh(covariance)
        major_index = int(np.argmax(eigenvalues))
        major_vector = eigenvectors[:, major_index]
        major = max(float(eigenvalues[major_index]), 0.0)
        minor = max(float(eigenvalues[1 - major_index]), 0.0)
        elongation = (major + 1e-6) / (minor + 1e-6)
        bearing_mod180 = (
            math.degrees(math.atan2(float(major_vector[0]), -float(major_vector[1])))
            + 360.0
        ) % 180.0
        score = elongation * math.sqrt(area) / (1.0 + center_distance)
        candidates.append(
            {
                "percentile": percentile,
                "area": area,
                "center_distance": center_distance,
                "elongation": elongation,
                "bearing_mod180": bearing_mod180,
                "score": score,
            }
        )

    if not candidates:
        return None
    return max(candidates, key=lambda item: item["score"])


def detect_sar_axis(patch_file, expected_length_pixels):
    patch_file = Path(patch_file)
    with rasterio.open(patch_file) as src:
        data = src.read(1).astype(float)
        pixel_resolution = abs(float(src.res[0]))

    finite = np.isfinite(data)
    if not finite.any():
        raise RuntimeError("patch tidak memiliki pixel valid")
    minimum = float(np.nanmin(data[finite]))
    data[~finite] = minimum
    data = np.maximum(data, max(minimum, 1e-10))
    db = 10.0 * np.log10(data)
    normalized = cv2.normalize(db, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    background = cv2.medianBlur(normalized, 9)
    high_pass = cv2.subtract(normalized, background)

    height, width = data.shape
    center_x = width // 2
    center_y = height // 2
    max_center_distance = max(6.0, min(width, height) * 0.12, expected_length_pixels * 0.35)
    detections = [
        component_orientation(
            high_pass, percentile, center_x, center_y, max_center_distance
        )
        for percentile in (99.5, 99.0, 98.5, 98.0)
    ]
    detections = [item for item in detections if item is not None]
    if len(detections) < 3:
        raise RuntimeError("sumbu SAR tidak stabil pada beberapa threshold")

    angles = [item["bearing_mod180"] for item in detections]
    mean_angle = circular_mean_mod180(angles)
    consistency = max(angular_difference_mod180(angle, mean_angle) for angle in angles)
    selected = max(detections, key=lambda item: item["score"])
    selected = dict(selected)
    selected["bearing_mod180"] = mean_angle
    selected["consistency_deg"] = consistency
    selected["pixel_resolution_m"] = pixel_resolution
    return selected


def extract_report_rows(data):
    rows = []
    for entry in data.get("entries", []):
        if isinstance(entry, dict):
            for value in entry.values():
                if isinstance(value, list):
                    rows.extend(item for item in value if isinstance(item, dict))
    return rows


def report_date_range(scene_dt):
    start = scene_dt.date()
    end = start + timedelta(days=1)
    if scene_dt.hour < 3:
        start -= timedelta(days=1)
    if scene_dt.hour > 20:
        end += timedelta(days=1)
    return start.isoformat(), end.isoformat()


def request_presence_rows(token, row, bbox_half_degrees, retries=3):
    scene_dt = parse_scene_datetime(row.get("scene"))
    if scene_dt is None:
        raise RuntimeError("timestamp scene tidak dapat dibaca")
    lat = number(row.get("Center_latitude"))
    lon = number(row.get("Center_longitude"))
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise RuntimeError("koordinat pusat tidak valid")

    start_date, end_date = report_date_range(scene_dt)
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
    flag = clean_text(row.get("gfw_flag"))
    if flag:
        params["filters[0]"] = f"flag='{flag}'"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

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
            if response.ok:
                mmsi = clean_text(row.get("MMSI"))
                target = [
                    item
                    for item in extract_report_rows(response.json())
                    if clean_text(item.get("mmsi")) == mmsi
                ]
                return target
            last_error = f"HTTP {response.status_code}: {response.text[:500]}"
        except requests.RequestException as exc:
            last_error = str(exc)
        if attempt < retries:
            time.sleep(attempt * 5)
    raise RuntimeError(last_error or "GFW Presence request gagal")


def cache_key(row):
    return "|".join(
        [
            clean_text(row.get("scene")),
            clean_text(row.get("MMSI")),
            clean_text(row.get("Center_latitude")),
            clean_text(row.get("Center_longitude")),
        ]
    )


def query_presence_with_fallback(token, row):
    rows = request_presence_rows(token, row, bbox_half_degrees=0.35)
    if len(rows) >= 2:
        return rows
    return request_presence_rows(token, row, bbox_half_degrees=0.75)


def build_motion_evidence(row, presence_rows):
    scene_dt = parse_scene_datetime(row.get("scene"))
    scene_lat = number(row.get("Center_latitude"))
    scene_lon = number(row.get("Center_longitude"))
    points = []
    for item in presence_rows:
        point_dt = parse_gfw_datetime(item.get("date"))
        lat = number(item.get("lat"))
        lon = number(item.get("lon"))
        if point_dt is None or not math.isfinite(lat) or not math.isfinite(lon):
            continue
        points.append({"dt": point_dt, "lat": lat, "lon": lon})

    before = [point for point in points if point["dt"] <= scene_dt]
    after = [point for point in points if point["dt"] >= scene_dt]
    if not before or not after:
        raise RuntimeError("AIS Presence tidak mengapit waktu scene")
    before_point = max(before, key=lambda point: point["dt"])
    after_point = min(after, key=lambda point: point["dt"])
    if before_point["dt"] == after_point["dt"]:
        earlier = [point for point in before if point["dt"] < before_point["dt"]]
        later = [point for point in after if point["dt"] > after_point["dt"]]
        if earlier:
            before_point = max(earlier, key=lambda point: point["dt"])
        elif later:
            after_point = min(later, key=lambda point: point["dt"])

    before_gap = abs((scene_dt - before_point["dt"]).total_seconds()) / 3600.0
    after_gap = abs((after_point["dt"] - scene_dt).total_seconds()) / 3600.0
    if before_gap > 2.5 or after_gap > 2.5:
        raise RuntimeError("AIS Presence terdekat lebih dari 2.5 jam dari scene")

    motion_distance = haversine_km(
        before_point["lat"],
        before_point["lon"],
        after_point["lat"],
        after_point["lon"],
    )
    if not math.isfinite(motion_distance) or motion_distance < 2.0:
        raise RuntimeError("pergerakan AIS terlalu kecil untuk menentukan kepala")

    nearest_scene_distance = min(
        haversine_km(scene_lat, scene_lon, point["lat"], point["lon"]) for point in points
    )
    if nearest_scene_distance > 25.0:
        raise RuntimeError("posisi AIS Presence terlalu jauh dari deteksi SAR")

    return {
        "bearing": initial_bearing(
            before_point["lat"],
            before_point["lon"],
            after_point["lat"],
            after_point["lon"],
        ),
        "distance_km": motion_distance,
        "before": before_point,
        "after": after_point,
        "nearest_scene_distance_km": nearest_scene_distance,
    }


def patch_file_for_row(dataset_root, row):
    patch_name = clean_text(row.get("patch"))
    if not patch_name:
        raise RuntimeError("nama patch kosong")
    path = Path(dataset_root) / "Patch" / patch_name
    if not path.exists():
        raise FileNotFoundError(f"patch tidak ditemukan: {path}")
    return path


def blank_evidence(status, error=""):
    evidence = {column: "" for column in EVIDENCE_COLUMNS}
    evidence["head_tail_status"] = status
    evidence["head_tail_error"] = error
    return evidence


def calculate_head_tail(row, dataset_root, presence_rows, args):
    manual_length = number(row.get("Manual_Length"))
    center_x = number(row.get("Center_x"))
    center_y = number(row.get("Center_y"))
    if not all(math.isfinite(value) for value in [manual_length, center_x, center_y]):
        return blank_evidence("not_filled", "center atau Manual_Length tidak valid")

    patch_file = patch_file_for_row(dataset_root, row)
    with rasterio.open(patch_file) as src:
        pixel_resolution = abs(float(src.res[0]))
    expected_length_pixels = manual_length / pixel_resolution
    if expected_length_pixels < 2.0:
        return blank_evidence("not_filled", "panjang kapal kurang dari 2 pixel")

    try:
        axis = detect_sar_axis(patch_file, expected_length_pixels)
        motion = build_motion_evidence(row, presence_rows)
    except Exception as exc:
        return blank_evidence("not_filled", str(exc))

    angle_diff = angular_difference_mod180(axis["bearing_mod180"], motion["bearing"])
    if axis["elongation"] < args.min_elongation:
        return blank_evidence("not_filled", "elongation sumbu SAR terlalu rendah")
    if axis["consistency_deg"] > args.max_axis_consistency_deg:
        return blank_evidence("not_filled", "orientasi SAR tidak stabil antar-threshold")
    if angle_diff > args.max_axis_ais_difference_deg:
        return blank_evidence("not_filled", "sumbu SAR tidak sejajar dengan arah AIS")

    motion_radians = math.radians(motion["bearing"])
    motion_dx = math.sin(motion_radians)
    motion_dy = -math.cos(motion_radians)
    axis_radians = math.radians(axis["bearing_mod180"])
    axis_dx = math.sin(axis_radians)
    axis_dy = -math.cos(axis_radians)
    if axis_dx * motion_dx + axis_dy * motion_dy < 0:
        axis_dx *= -1
        axis_dy *= -1

    half_length = expected_length_pixels / 2.0
    head_x = int(round(center_x + axis_dx * half_length))
    head_y = int(round(center_y + axis_dy * half_length))
    tail_x = int(round(center_x - axis_dx * half_length))
    tail_y = int(round(center_y - axis_dy * half_length))

    confidence = "high"
    if (
        angle_diff > 20.0
        or axis["consistency_deg"] > 12.0
        or axis["elongation"] < 4.0
        or motion["nearest_scene_distance_km"] > 10.0
    ):
        confidence = "medium"
    if args.only_high_confidence and confidence != "high":
        return blank_evidence("not_filled", "confidence bukan high")

    before = motion["before"]
    after = motion["after"]
    evidence = {
        "Head_x": head_x,
        "Head_y": head_y,
        "Tail_x": tail_x,
        "Tail_y": tail_y,
        "head_tail_status": "filled",
        "head_tail_method": "SAR_axis_plus_GFW_AIS_presence_motion",
        "head_tail_confidence": confidence,
        "head_tail_pixel_resolution_m": pixel_resolution,
        "head_tail_length_pixels": expected_length_pixels,
        "sar_axis_bearing_mod180": axis["bearing_mod180"],
        "sar_axis_elongation": axis["elongation"],
        "sar_axis_component_area": axis["area"],
        "sar_axis_threshold_percentile": axis["percentile"],
        "sar_axis_consistency_deg": axis["consistency_deg"],
        "ais_motion_bearing": motion["bearing"],
        "ais_motion_distance_km": motion["distance_km"],
        "ais_before_timestamp": before["dt"].isoformat(),
        "ais_after_timestamp": after["dt"].isoformat(),
        "ais_before_lat": before["lat"],
        "ais_before_lon": before["lon"],
        "ais_after_lat": after["lat"],
        "ais_after_lon": after["lon"],
        "ais_nearest_scene_distance_km": motion["nearest_scene_distance_km"],
        "axis_ais_angle_difference_deg": angle_diff,
        "head_tail_error": "",
    }
    return evidence


def load_cache(path):
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_cache(cache, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def query_missing_presence(df, dataset_root, token, cache, args):
    rows_by_key = {}
    for _, row in df.iterrows():
        key = cache_key(row)
        rows_by_key.setdefault(key, row)
    missing = []
    for key, row in rows_by_key.items():
        cached_error = clean_text(cache.get(key, {}).get("error"))
        if key in cache and (not cached_error or cached_error.startswith("IMAGE_SKIP:")):
            continue
        try:
            manual_length = number(row.get("Manual_Length"))
            patch_file = patch_file_for_row(dataset_root, row)
            with rasterio.open(patch_file) as src:
                pixel_resolution = abs(float(src.res[0]))
            if not math.isfinite(manual_length) or manual_length <= 0:
                raise RuntimeError("Manual_Length tidak valid")
            axis = detect_sar_axis(patch_file, manual_length / pixel_resolution)
            if axis["elongation"] < args.min_elongation:
                raise RuntimeError("elongation sumbu SAR terlalu rendah")
            if axis["consistency_deg"] > args.max_axis_consistency_deg:
                raise RuntimeError("orientasi SAR tidak stabil antar-threshold")
            missing.append((key, row))
        except Exception as exc:
            cache[key] = {"rows": [], "error": f"IMAGE_SKIP: {exc}"}
    if args.limit:
        missing = missing[: args.limit]
    if not missing:
        print("Cache AIS Presence sudah lengkap untuk input yang diproses.")
        return

    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(query_presence_with_fallback, token, row): key
            for key, row in missing
        }
        for future in as_completed(futures):
            key = futures[future]
            try:
                cache[key] = {"rows": future.result(), "error": ""}
            except Exception as exc:
                cache[key] = {"rows": [], "error": str(exc)}
            completed += 1
            if completed % args.progress_every == 0 or completed == len(missing):
                print(f"AIS Presence progress: {completed}/{len(missing)}")
                save_cache(cache, args.cache_json)


def apply_head_tail(df, dataset_root, cache, args):
    output_rows = []
    for _, row in df.iterrows():
        row = row.copy()
        key = cache_key(row)
        cached = cache.get(key)
        if cached is None:
            evidence = blank_evidence("not_processed", "belum ada cache AIS Presence")
        elif cached.get("error"):
            evidence = blank_evidence("not_filled", cached.get("error"))
        else:
            evidence = calculate_head_tail(row, dataset_root, cached.get("rows", []), args)

        for column in ["Head_x", "Head_y", "Tail_x", "Tail_y"]:
            if column in evidence:
                row[column] = evidence[column]
        for column in EVIDENCE_COLUMNS:
            row[column] = evidence.get(column, "")
        output_rows.append(row)
    return pd.DataFrame(output_rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset_root",
        default=(
            "data/opensarship_like/"
            "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL"
        ),
    )
    parser.add_argument(
        "--metadata_csv",
        default=(
            "data/opensarship_like/"
            "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL/metadata/"
            "metadata_gfw_ais_identity.csv"
        ),
    )
    parser.add_argument(
        "--metadata_with_vv_vh_csv",
        default=(
            "data/opensarship_like/"
            "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL/metadata/"
            "metadata_with_vv_vh_gfw_ais_identity.csv"
        ),
    )
    parser.add_argument("--output_csv", default="")
    parser.add_argument("--output_with_vv_vh_csv", default="")
    parser.add_argument("--cache_json", default="")
    parser.add_argument(
        "--token_file",
        default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py",
    )
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--progress_every", type=int, default=10)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--min_elongation", type=float, default=2.5)
    parser.add_argument("--max_axis_consistency_deg", type=float, default=20.0)
    parser.add_argument("--max_axis_ais_difference_deg", type=float, default=30.0)
    parser.add_argument("--only_high_confidence", action="store_true")
    args = parser.parse_args()

    dataset_root = Path(args.dataset_root)
    metadata_path = Path(args.metadata_csv)
    metadata_vv_vh_path = Path(args.metadata_with_vv_vh_csv)
    metadata_dir = metadata_path.parent
    args.cache_json = args.cache_json or str(
        Path("outputs") / "cache" / "gfw_ais_presence_head_tail_cache.json"
    )
    args.output_csv = args.output_csv or str(
        metadata_dir / "metadata_gfw_ais_identity_head_tail.csv"
    )
    args.output_with_vv_vh_csv = args.output_with_vv_vh_csv or str(
        metadata_dir / "metadata_with_vv_vh_gfw_ais_identity_head_tail.csv"
    )
    token_file = (Path.cwd() / args.token_file).resolve()

    df = pd.read_csv(metadata_path, dtype=str).fillna("")
    cache = load_cache(args.cache_json)
    token = load_token(token_file)
    query_missing_presence(df, dataset_root, token, cache, args)
    save_cache(cache, args.cache_json)

    output = apply_head_tail(df, dataset_root, cache, args)
    Path(args.output_csv).parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(args.output_csv, index=False)

    if metadata_vv_vh_path.exists():
        vv_vh = pd.read_csv(metadata_vv_vh_path, dtype=str).fillna("")
        output_vv_vh = apply_head_tail(vv_vh, dataset_root, cache, args)
        output_vv_vh.to_csv(args.output_with_vv_vh_csv, index=False)

    print(f"Output metadata: {args.output_csv}")
    print(f"Output metadata VV/VH: {args.output_with_vv_vh_csv}")
    print("Head/tail status:")
    print(output["head_tail_status"].value_counts(dropna=False).to_string())
    print("Head/tail confidence:")
    print(output["head_tail_confidence"].replace("", "<blank>").value_counts().to_string())
    errors = output.loc[
        output["head_tail_status"] != "filled", "head_tail_error"
    ].replace("", "<blank>")
    if not errors.empty:
        print("Top reasons not filled:")
        print(errors.value_counts().head(15).to_string())


if __name__ == "__main__":
    main()
