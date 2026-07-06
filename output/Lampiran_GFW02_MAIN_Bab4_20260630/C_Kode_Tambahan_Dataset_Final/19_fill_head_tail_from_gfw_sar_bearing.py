import argparse
import importlib.util
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mapbox_vector_tile
import mercantile
import pandas as pd
import rasterio
import requests


BASE_SCRIPT = Path(__file__).with_name("16_fill_head_tail_from_sar_ais.py")
SPEC = importlib.util.spec_from_file_location("head_tail_base", BASE_SCRIPT)
BASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BASE)

GFW_POSITION_TILE_URL = (
    "https://gateway.api.globalfishingwatch.org/v3/4wings/tile/position/{z}/{x}/{y}"
)
GFW_SAR_PRESENCE_DATASET = "public-global-sar-presence:latest"
EVIDENCE_COLUMNS = [
    "gfw_sar_bearing_status",
    "gfw_sar_bearing",
    "gfw_sar_bearing_feature_id",
    "gfw_sar_bearing_timestamp",
    "gfw_sar_bearing_match_distance_m",
    "gfw_sar_bearing_existing_head_difference_deg",
    "gfw_sar_bearing_error",
]


def row_key(row):
    return "|".join(
        [
            BASE.clean_text(row.get("scene")),
            BASE.clean_text(row.get("Center_x")),
            BASE.clean_text(row.get("Center_y")),
            BASE.clean_text(row.get("category")).lower(),
        ]
    )


def tile_cache_key(scene_dt, tile):
    hour_start = scene_dt.replace(minute=0, second=0, microsecond=0)
    return f"{hour_start.isoformat()}|{tile.z}|{tile.x}|{tile.y}"


def parse_scene_datetimes(scene):
    values = re.findall(r"_(\d{8}T\d{6})", BASE.clean_text(scene))
    datetimes = []
    for value in values[:2]:
        parsed = datetime.strptime(value, "%Y%m%dT%H%M%S").replace(
            tzinfo=timezone.utc
        )
        if parsed not in datetimes:
            datetimes.append(parsed)
    return datetimes


def feature_parts(feature):
    properties = feature.get("properties", {})
    feature_id = BASE.clean_text(properties.get("id"))
    parts = feature_id.split(";")
    if len(parts) < 3:
        return None
    try:
        lon = float(parts[-2])
        lat = float(parts[-1])
        bearing = float(properties.get("bearing"))
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(value) for value in [lon, lat, bearing]):
        return None
    return {
        "scene": ";".join(parts[:-2]),
        "lon": lon,
        "lat": lat,
        "bearing": bearing % 360.0,
        "feature_id": feature_id,
        "timestamp": properties.get("stime", ""),
    }


def decode_tile(content):
    decoded = mapbox_vector_tile.decode(content)
    features = []
    for layer in decoded.values():
        for feature in layer.get("features", []):
            parsed = feature_parts(feature)
            if parsed is not None:
                features.append(parsed)
    return features


def fetch_tile(token, scene_dt, tile, retries, retry_wait_seconds):
    hour_start = scene_dt.replace(minute=0, second=0, microsecond=0)
    hour_end = hour_start + timedelta(hours=1)
    params = [
        ("datasets[0]", GFW_SAR_PRESENCE_DATASET),
        ("format", "MVT"),
        ("properties[0]", "bearing"),
        (
            "date-range",
            f"{hour_start.strftime('%Y-%m-%dT%H:%M:%SZ')},"
            f"{hour_end.strftime('%Y-%m-%dT%H:%M:%SZ')}",
        ),
        ("max-points", "5000"),
    ]
    headers = {"Authorization": f"Bearer {token}"}
    url = GFW_POSITION_TILE_URL.format(z=tile.z, x=tile.x, y=tile.y)
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=120)
            response.raise_for_status()
            return decode_tile(response.content)
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(retry_wait_seconds)
    raise RuntimeError(f"GFW SAR position tile gagal: {last_error}")


def build_tile_jobs(df, zoom):
    jobs = {}
    for _, row in df.iterrows():
        lon = BASE.number(row.get("Center_longitude"))
        lat = BASE.number(row.get("Center_latitude"))
        scene_datetimes = parse_scene_datetimes(row.get("scene"))
        if not scene_datetimes or not math.isfinite(lon) or not math.isfinite(lat):
            continue
        tile = mercantile.tile(lon, lat, zoom)
        for scene_dt in scene_datetimes:
            key = tile_cache_key(scene_dt, tile)
            jobs.setdefault(key, (scene_dt, tile))
    return jobs


def query_missing_tiles(df, token, cache, args):
    jobs = build_tile_jobs(df, args.zoom)
    missing = {
        key: job
        for key, job in jobs.items()
        if key not in cache or BASE.clean_text(cache[key].get("error"))
    }
    if not missing:
        print("Cache GFW SAR bearing sudah lengkap.")
        return

    completed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                fetch_tile,
                token,
                scene_dt,
                tile,
                args.retries,
                args.retry_wait_seconds,
            ): key
            for key, (scene_dt, tile) in missing.items()
        }
        for future in as_completed(futures):
            key = futures[future]
            try:
                cache[key] = {"features": future.result(), "error": ""}
            except Exception as exc:
                cache[key] = {"features": [], "error": str(exc)}
            completed += 1
            if completed % args.progress_every == 0 or completed == len(missing):
                BASE.save_cache(cache, args.cache_json)
                print(f"GFW SAR bearing tile progress: {completed}/{len(missing)}")


def find_exact_feature(row, cache, args):
    scene = BASE.clean_text(row.get("scene"))
    scene_datetimes = parse_scene_datetimes(scene)
    lon = BASE.number(row.get("Center_longitude"))
    lat = BASE.number(row.get("Center_latitude"))
    if not scene_datetimes:
        raise RuntimeError("timestamp scene tidak dapat dibaca")
    if not math.isfinite(lon) or not math.isfinite(lat):
        raise RuntimeError("koordinat pusat tidak valid")

    tile = mercantile.tile(lon, lat, args.zoom)
    candidates = []
    errors = []
    for scene_dt in scene_datetimes:
        cache_entry = cache.get(tile_cache_key(scene_dt, tile))
        if cache_entry is None:
            errors.append("tile belum ada di cache")
            continue
        if BASE.clean_text(cache_entry.get("error")):
            errors.append(cache_entry["error"])
            continue
        for feature in cache_entry.get("features", []):
            if BASE.clean_text(feature.get("scene")) != scene:
                continue
            distance_km = BASE.haversine_km(
                lat,
                lon,
                feature.get("lat"),
                feature.get("lon"),
            )
            if math.isfinite(distance_km):
                candidate = dict(feature)
                candidate["distance_km"] = distance_km
                candidates.append(candidate)
    if not candidates:
        if errors:
            raise RuntimeError("; ".join(sorted(set(errors))))
        raise RuntimeError("fitur GFW SAR dengan scene ID yang sama tidak ditemukan")

    selected = min(candidates, key=lambda feature: feature["distance_km"])
    if selected["distance_km"] > args.max_match_distance_km:
        raise RuntimeError(
            "fitur scene sama terlalu jauh dari Center_longitude/Center_latitude: "
            f"{selected['distance_km'] * 1000:.3f} m"
        )
    return selected


def existing_head_bearing(row):
    center_x = BASE.number(row.get("Center_x"))
    center_y = BASE.number(row.get("Center_y"))
    head_x = BASE.number(row.get("Head_x"))
    head_y = BASE.number(row.get("Head_y"))
    if not all(math.isfinite(value) for value in [center_x, center_y, head_x, head_y]):
        return math.nan
    dx = head_x - center_x
    dy = head_y - center_y
    if dx == 0 and dy == 0:
        return math.nan
    return (math.degrees(math.atan2(dx, -dy)) + 360.0) % 360.0


def angular_difference(angle_a, angle_b):
    return abs((float(angle_a) - float(angle_b) + 180.0) % 360.0 - 180.0)


def calculate_result(row, dataset_root, feature):
    manual_length = BASE.number(row.get("Manual_Length"))
    center_x = BASE.number(row.get("Center_x"))
    center_y = BASE.number(row.get("Center_y"))
    if not all(math.isfinite(value) for value in [manual_length, center_x, center_y]):
        raise RuntimeError("Center_x, Center_y, atau Manual_Length tidak valid")
    if manual_length <= 0:
        raise RuntimeError("Manual_Length tidak lebih besar dari nol")

    patch_file = BASE.patch_file_for_row(dataset_root, row)
    with rasterio.open(patch_file) as src:
        pixel_resolution = abs(float(src.res[0]))
    if not math.isfinite(pixel_resolution) or pixel_resolution <= 0:
        raise RuntimeError("resolusi pixel patch tidak valid")

    length_pixels = manual_length / pixel_resolution
    half_length = length_pixels / 2.0
    bearing = float(feature["bearing"])
    bearing_radians = math.radians(bearing)
    dx = math.sin(bearing_radians)
    dy = -math.cos(bearing_radians)

    result = {
        "Head_x": int(round(center_x + dx * half_length)),
        "Head_y": int(round(center_y + dy * half_length)),
        "Tail_x": int(round(center_x - dx * half_length)),
        "Tail_y": int(round(center_y - dy * half_length)),
        "head_tail_status": "filled",
        "head_tail_method": "GFW_SAR_position_tile_bearing_plus_GFW_SAR_length",
        "head_tail_confidence": "official_source_exact_scene_position",
        "head_tail_pixel_resolution_m": pixel_resolution,
        "head_tail_length_pixels": length_pixels,
        "head_tail_error": "",
        "gfw_sar_bearing_status": "exact_scene_position_match",
        "gfw_sar_bearing": bearing,
        "gfw_sar_bearing_feature_id": feature["feature_id"],
        "gfw_sar_bearing_timestamp": feature.get("timestamp", ""),
        "gfw_sar_bearing_match_distance_m": feature["distance_km"] * 1000.0,
        "gfw_sar_bearing_error": "",
    }
    old_bearing = existing_head_bearing(row)
    result["gfw_sar_bearing_existing_head_difference_deg"] = (
        ""
        if not math.isfinite(old_bearing)
        else angular_difference(bearing, old_bearing)
    )
    return result


def build_results(df, dataset_root, cache, args):
    results = {}
    for _, row in df.iterrows():
        key = row_key(row)
        try:
            feature = find_exact_feature(row, cache, args)
            results[key] = calculate_result(row, dataset_root, feature)
        except Exception as exc:
            results[key] = {
                "gfw_sar_bearing_status": "not_matched",
                "gfw_sar_bearing_error": str(exc),
            }
    return results


def apply_results(df, results, preserve_existing=True):
    output_rows = []
    for _, original in df.iterrows():
        row = original.copy()
        result = results.get(row_key(row), {})
        for column in EVIDENCE_COLUMNS:
            row[column] = result.get(column, "")

        has_existing = all(
            BASE.clean_text(row.get(column))
            for column in ["Head_x", "Head_y", "Tail_x", "Tail_y"]
        )
        if result.get("gfw_sar_bearing_status") == "exact_scene_position_match":
            if not (preserve_existing and has_existing):
                for column in [
                    "Head_x",
                    "Head_y",
                    "Tail_x",
                    "Tail_y",
                    "head_tail_status",
                    "head_tail_method",
                    "head_tail_confidence",
                    "head_tail_pixel_resolution_m",
                    "head_tail_length_pixels",
                    "head_tail_error",
                ]:
                    row[column] = result[column]
        output_rows.append(row)
    return pd.DataFrame(output_rows)


def make_evidence(df):
    columns = [
        "scene",
        "Center_x",
        "Center_y",
        "Center_longitude",
        "Center_latitude",
        "patch",
        "category",
        "Head_x",
        "Head_y",
        "Tail_x",
        "Tail_y",
        "Manual_Length",
        "head_tail_status",
        "head_tail_method",
        "head_tail_confidence",
        "head_tail_pixel_resolution_m",
        "head_tail_length_pixels",
    ] + EVIDENCE_COLUMNS
    return df[[column for column in columns if column in df.columns]].copy()


def print_summary(output):
    required = ["Head_x", "Head_y", "Tail_x", "Tail_y"]
    filled = output[required].apply(
        lambda column: column.astype(str).str.strip().ne("")
    ).all(axis=1)
    print(f"Rows: {len(output)}")
    print(f"Head/Tail lengkap: {int(filled.sum())}")
    print(f"Head/Tail masih kosong: {int((~filled).sum())}")
    print("Status exact GFW SAR bearing:")
    print(output["gfw_sar_bearing_status"].value_counts(dropna=False).to_string())
    print("Head/Tail lengkap berdasarkan kategori:")
    print(output.loc[filled, "category"].value_counts().to_string())
    known = pd.to_numeric(
        output["gfw_sar_bearing_existing_head_difference_deg"], errors="coerce"
    ).dropna()
    if not known.empty:
        print("Validasi bearing GFW vs Head existing:")
        print(
            known.describe(percentiles=[0.5, 0.9, 0.95, 0.99]).to_string()
        )
    errors = output.loc[
        output["gfw_sar_bearing_status"] != "exact_scene_position_match",
        "gfw_sar_bearing_error",
    ]
    if not errors.empty:
        print("Alasan bearing belum cocok:")
        print(errors.value_counts().head(20).to_string())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset_root",
        default=(
            "data/opensarship_like/"
            "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL"
        ),
    )
    parser.add_argument("--metadata_csv", default="")
    parser.add_argument("--metadata_with_vv_vh_csv", default="")
    parser.add_argument("--output_csv", default="")
    parser.add_argument("--output_with_vv_vh_csv", default="")
    parser.add_argument(
        "--evidence_csv",
        default="outputs/metrics/gfw_sar_bearing_head_tail_evidence.csv",
    )
    parser.add_argument(
        "--cache_json",
        default="outputs/cache/gfw_sar_bearing_tiles.json",
    )
    parser.add_argument(
        "--token_file",
        default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py",
    )
    parser.add_argument("--zoom", type=int, default=12)
    parser.add_argument("--max_match_distance_km", type=float, default=0.05)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry_wait_seconds", type=int, default=5)
    parser.add_argument("--progress_every", type=int, default=10)
    parser.add_argument("--replace_existing", action="store_true")
    args = parser.parse_args()

    dataset_root = Path(args.dataset_root)
    metadata_dir = dataset_root / "metadata"
    metadata_path = (
        Path(args.metadata_csv)
        if args.metadata_csv
        else metadata_dir / "metadata_gfw_ais_identity.csv"
    )
    metadata_vv_vh_path = (
        Path(args.metadata_with_vv_vh_csv)
        if args.metadata_with_vv_vh_csv
        else metadata_dir / "metadata_with_vv_vh_gfw_ais_identity.csv"
    )
    output_path = (
        Path(args.output_csv)
        if args.output_csv
        else metadata_dir / "metadata_gfw_ais_identity_gfw_sar_bearing_candidate.csv"
    )
    output_vv_vh_path = (
        Path(args.output_with_vv_vh_csv)
        if args.output_with_vv_vh_csv
        else metadata_dir
        / "metadata_with_vv_vh_gfw_ais_identity_gfw_sar_bearing_candidate.csv"
    )

    df = pd.read_csv(metadata_path, dtype=str).fillna("")
    cache = BASE.load_cache(args.cache_json)
    token_file = (Path.cwd() / args.token_file).resolve()
    token = BASE.load_token(token_file)
    query_missing_tiles(df, token, cache, args)
    BASE.save_cache(cache, args.cache_json)

    results = build_results(df, dataset_root, cache, args)
    output = apply_results(df, results, preserve_existing=not args.replace_existing)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False)

    if metadata_vv_vh_path.exists():
        vv_vh = pd.read_csv(metadata_vv_vh_path, dtype=str).fillna("")
        output_vv_vh = apply_results(
            vv_vh,
            results,
            preserve_existing=not args.replace_existing,
        )
        output_vv_vh.to_csv(output_vv_vh_path, index=False)

    evidence = make_evidence(output)
    evidence_path = Path(args.evidence_csv)
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence.to_csv(evidence_path, index=False)

    print(f"Output kandidat metadata: {output_path}")
    print(f"Output kandidat metadata VV/VH: {output_vv_vh_path}")
    print(f"Bukti pencocokan: {evidence_path}")
    print_summary(output)


if __name__ == "__main__":
    main()
