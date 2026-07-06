import argparse
import importlib.util
import json
import math
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import rasterio


BASE_SCRIPT = Path(__file__).with_name("16_fill_head_tail_from_sar_ais.py")
SPEC = importlib.util.spec_from_file_location("head_tail_base", BASE_SCRIPT)
BASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BASE)


def high_pass_image(path):
    with rasterio.open(path) as src:
        data = src.read(1).astype(float)
        resolution = abs(float(src.res[0]))
    finite = np.isfinite(data)
    minimum = float(np.nanmin(data[finite]))
    data[~finite] = minimum
    data = np.maximum(data, max(minimum, 1e-10))
    db = 10.0 * np.log10(data)
    low, high = np.percentile(db, [1.0, 99.8])
    normalized = np.clip((db - low) / (high - low + 1e-6) * 255, 0, 255).astype(
        np.uint8
    )
    return cv2.subtract(normalized, cv2.medianBlur(normalized, 9)), resolution


def detect_fused_mode_axis(image, expected_length_pixels):
    height, width = image.shape
    center_x = width // 2
    center_y = height // 2
    max_center_distance = max(
        6.0, min(width, height) * 0.12, expected_length_pixels * 0.35
    )
    detections = [
        BASE.component_orientation(
            image, percentile, center_x, center_y, max_center_distance
        )
        for percentile in (99.7, 99.5, 99.0, 98.5, 98.0, 97.5)
    ]
    detections = [item for item in detections if item is not None]
    if len(detections) < 4:
        return None
    bearing = BASE.circular_mean_mod180(
        [item["bearing_mod180"] for item in detections]
    )
    consistency = max(
        BASE.angular_difference_mod180(item["bearing_mod180"], bearing)
        for item in detections
    )
    best = dict(max(detections, key=lambda item: item["score"]))
    best["bearing_mod180"] = bearing
    best["consistency_deg"] = consistency
    return best


def fused_axis_evidence(row, dataset_root):
    patch_path = BASE.patch_file_for_row(dataset_root, row)
    vh_path = patch_path.with_name(f"{patch_path.stem}_vh{patch_path.suffix}")
    vv, resolution = high_pass_image(patch_path)
    vh, _ = high_pass_image(vh_path)
    expected_length_pixels = BASE.number(row.get("Manual_Length")) / resolution
    if expected_length_pixels < 3.0:
        raise RuntimeError("panjang kapal kurang dari 3 pixel")

    fusion_modes = {
        "mean": ((vv.astype(float) + vh.astype(float)) / 2.0).astype(np.uint8),
        "maximum": np.maximum(vv, vh),
        "minimum": np.minimum(vv, vh),
        "geometric": np.sqrt(vv.astype(float) * vh.astype(float)).astype(np.uint8),
    }
    mode_axes = {
        name: detect_fused_mode_axis(image, expected_length_pixels)
        for name, image in fusion_modes.items()
    }
    good_axes = {
        name: axis
        for name, axis in mode_axes.items()
        if axis is not None
        and axis["elongation"] >= 4.0
        and axis["consistency_deg"] <= 10.0
    }
    if len(good_axes) < 3:
        raise RuntimeError("kurang dari 3 metode fusi menghasilkan sumbu kuat")

    bearing = BASE.circular_mean_mod180(
        [axis["bearing_mod180"] for axis in good_axes.values()]
    )
    cross_mode_difference = max(
        BASE.angular_difference_mod180(axis["bearing_mod180"], bearing)
        for axis in good_axes.values()
    )
    if cross_mode_difference > 8.0:
        raise RuntimeError("arah antar-metode fusi tidak konsisten")

    return {
        "bearing_mod180": bearing,
        "cross_mode_difference_deg": cross_mode_difference,
        "mode_count": len(good_axes),
        "minimum_elongation": min(
            axis["elongation"] for axis in good_axes.values()
        ),
        "maximum_consistency_deg": max(
            axis["consistency_deg"] for axis in good_axes.values()
        ),
        "length_pixels": expected_length_pixels,
        "pixel_resolution_m": resolution,
        "patch_path": patch_path,
        "mode_axes": good_axes,
    }


def orient_axis(axis_bearing, motion_bearing):
    motion_radians = math.radians(motion_bearing)
    motion_dx = math.sin(motion_radians)
    motion_dy = -math.cos(motion_radians)
    axis_radians = math.radians(axis_bearing)
    axis_dx = math.sin(axis_radians)
    axis_dy = -math.cos(axis_radians)
    if axis_dx * motion_dx + axis_dy * motion_dy < 0:
        axis_dx *= -1
        axis_dy *= -1
    return axis_dx, axis_dy


def candidate_key(row):
    return "|".join(
        [
            BASE.clean_text(row.get("scene")),
            BASE.clean_text(row.get("MMSI")),
            BASE.clean_text(row.get("patch")),
        ]
    )


def query_wide_presence(token, row):
    rows = BASE.request_presence_rows(token, row, bbox_half_degrees=0.75)
    try:
        BASE.build_motion_evidence(row, rows)
        return rows, 0.75
    except Exception:
        rows = BASE.request_presence_rows(token, row, bbox_half_degrees=1.25)
        return rows, 1.25


def presence_summary(row, presence_rows, bbox_half_degrees):
    scene_dt = BASE.parse_scene_datetime(row.get("scene"))
    scene_lat = BASE.number(row.get("Center_latitude"))
    scene_lon = BASE.number(row.get("Center_longitude"))
    points = []
    for item in presence_rows:
        point_dt = BASE.parse_gfw_datetime(item.get("date"))
        lat = BASE.number(item.get("lat"))
        lon = BASE.number(item.get("lon"))
        if point_dt is None or not math.isfinite(lat) or not math.isfinite(lon):
            continue
        offset_hours = (point_dt - scene_dt).total_seconds() / 3600.0
        points.append(
            {
                "offset_hours": offset_hours,
                "distance_km": BASE.haversine_km(scene_lat, scene_lon, lat, lon),
            }
        )

    before = [point for point in points if point["offset_hours"] <= 0]
    after = [point for point in points if point["offset_hours"] >= 0]
    return {
        "fishing_ais_bbox_half_degrees": bbox_half_degrees,
        "fishing_ais_position_count": len(points),
        "fishing_ais_before_count": len(before),
        "fishing_ais_after_count": len(after),
        "fishing_ais_nearest_before_gap_hours": (
            "" if not before else abs(max(point["offset_hours"] for point in before))
        ),
        "fishing_ais_nearest_after_gap_hours": (
            "" if not after else min(point["offset_hours"] for point in after)
        ),
        "fishing_ais_nearest_position_distance_km": (
            "" if not points else min(point["distance_km"] for point in points)
        ),
    }


def make_result(row, axis, presence_rows, bbox_half_degrees):
    motion = BASE.build_motion_evidence(row, presence_rows)
    if motion["distance_km"] < 5.0:
        raise RuntimeError("pergerakan AIS kurang dari 5 km")
    if motion["nearest_scene_distance_km"] > 7.5:
        raise RuntimeError("posisi AIS terdekat lebih dari 7.5 km")

    axis_difference = BASE.angular_difference_mod180(
        axis["bearing_mod180"], motion["bearing"]
    )
    if axis_difference > 10.0:
        raise RuntimeError("sumbu fusi SAR berbeda lebih dari 10 derajat dari AIS")

    axis_dx, axis_dy = orient_axis(axis["bearing_mod180"], motion["bearing"])
    center_x = BASE.number(row.get("Center_x"))
    center_y = BASE.number(row.get("Center_y"))
    half_length = axis["length_pixels"] / 2.0
    before = motion["before"]
    after = motion["after"]
    return {
        "scene": row.get("scene", ""),
        "patch": row.get("patch", ""),
        "category": row.get("category", ""),
        "MMSI": row.get("MMSI", ""),
        "Manual_Length": row.get("Manual_Length", ""),
        "Head_x": int(round(center_x + axis_dx * half_length)),
        "Head_y": int(round(center_y + axis_dy * half_length)),
        "Tail_x": int(round(center_x - axis_dx * half_length)),
        "Tail_y": int(round(center_y - axis_dy * half_length)),
        "fishing_validation_status": "validated",
        "fishing_validation_method": "SAR_VV_VH_multifusion_plus_wide_GFW_AIS",
        "fishing_fusion_mode_count": axis["mode_count"],
        "fishing_fusion_axis_bearing_mod180": axis["bearing_mod180"],
        "fishing_fusion_cross_mode_difference_deg": axis[
            "cross_mode_difference_deg"
        ],
        "fishing_fusion_minimum_elongation": axis["minimum_elongation"],
        "fishing_fusion_maximum_consistency_deg": axis[
            "maximum_consistency_deg"
        ],
        "fishing_length_pixels": axis["length_pixels"],
        "fishing_ais_bbox_half_degrees": bbox_half_degrees,
        "fishing_ais_motion_bearing": motion["bearing"],
        "fishing_axis_ais_difference_deg": axis_difference,
        "fishing_ais_motion_distance_km": motion["distance_km"],
        "fishing_ais_nearest_scene_distance_km": motion[
            "nearest_scene_distance_km"
        ],
        "fishing_ais_before_timestamp": before["dt"].isoformat(),
        "fishing_ais_after_timestamp": after["dt"].isoformat(),
        "fishing_ais_before_lat": before["lat"],
        "fishing_ais_before_lon": before["lon"],
        "fishing_ais_after_lat": after["lat"],
        "fishing_ais_after_lon": after["lon"],
        "fishing_validation_error": "",
    }


def render_overlay(row, result, dataset_root, output_path):
    patch_path = BASE.patch_file_for_row(dataset_root, row)
    with rasterio.open(patch_path) as src:
        data = src.read(1).astype(float)
    finite = np.isfinite(data)
    minimum = float(np.nanmin(data[finite]))
    data[~finite] = minimum
    data = np.maximum(data, max(minimum, 1e-10))
    db = 10.0 * np.log10(data)
    image = cv2.normalize(db, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)

    center_x = BASE.number(row.get("Center_x"))
    center_y = BASE.number(row.get("Center_y"))
    local_center = (image.shape[1] // 2, image.shape[0] // 2)

    def local_point(x, y):
        return (
            int(round(local_center[0] + BASE.number(x) - center_x)),
            int(round(local_center[1] + BASE.number(y) - center_y)),
        )

    head = local_point(result["Head_x"], result["Head_y"])
    tail = local_point(result["Tail_x"], result["Tail_y"])
    cv2.line(image, tail, head, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.circle(image, head, 3, (0, 255, 0), -1, cv2.LINE_AA)
    cv2.circle(image, tail, 3, (0, 0, 255), -1, cv2.LINE_AA)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), image)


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
    parser.add_argument(
        "--cache_json",
        default="outputs/cache/gfw_ais_presence_fishing_wide_cache.json",
    )
    parser.add_argument(
        "--output_csv",
        default="outputs/metrics/fishing_head_tail_fused_wide_ais_evidence.csv",
    )
    parser.add_argument(
        "--overlay_dir",
        default="outputs/figures/fishing_head_tail_fused_wide_ais_overlays",
    )
    parser.add_argument(
        "--token_file",
        default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py",
    )
    parser.add_argument("--skip_queries", action="store_true")
    args = parser.parse_args()

    dataset_root = Path(args.dataset_root)
    metadata_path = (
        Path(args.metadata_csv)
        if args.metadata_csv
        else dataset_root / "metadata" / "metadata_gfw_ais_identity.csv"
    )
    df = pd.read_csv(metadata_path, dtype=str).fillna("")
    fishing = df[
        (df["category"] == "Fishing") & (df["head_tail_status"] != "filled")
    ].copy()

    eligible = {}
    evidence_rows = []
    for _, row in fishing.iterrows():
        try:
            eligible[candidate_key(row)] = (row, fused_axis_evidence(row, dataset_root))
        except Exception as exc:
            evidence_rows.append(
                {
                    "scene": row.get("scene", ""),
                    "patch": row.get("patch", ""),
                    "category": row.get("category", ""),
                    "MMSI": row.get("MMSI", ""),
                    "Manual_Length": row.get("Manual_Length", ""),
                    "fishing_validation_status": "not_validated",
                    "fishing_validation_error": str(exc),
                }
            )

    cache_path = Path(args.cache_json)
    if cache_path.exists():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        cache = {}

    token = None
    if not args.skip_queries:
        token = BASE.load_token((Path.cwd() / args.token_file).resolve())

    overlay_dir = Path(args.overlay_dir)
    validated = []
    for index, (key, (row, axis)) in enumerate(eligible.items(), start=1):
        if key not in cache and not args.skip_queries:
            try:
                presence_rows, bbox = query_wide_presence(token, row)
                cache[key] = {"rows": presence_rows, "bbox": bbox, "error": ""}
            except Exception as exc:
                cache[key] = {"rows": [], "bbox": "", "error": str(exc)}
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"Wide AIS Fishing: {index}/{len(eligible)}")

        cached = cache.get(key, {})
        summary = presence_summary(row, cached.get("rows", []), cached.get("bbox", ""))
        try:
            if cached.get("error"):
                raise RuntimeError(cached["error"])
            result = make_result(row, axis, cached.get("rows", []), cached.get("bbox"))
            result.update(summary)
            validated.append(result)
            render_overlay(
                row,
                result,
                dataset_root,
                overlay_dir / f"{Path(row['patch']).stem}.png",
            )
            evidence_rows.append(result)
        except Exception as exc:
            evidence_rows.append(
                {
                    "scene": row.get("scene", ""),
                    "patch": row.get("patch", ""),
                    "category": row.get("category", ""),
                    "MMSI": row.get("MMSI", ""),
                    "Manual_Length": row.get("Manual_Length", ""),
                    "fishing_validation_status": "not_validated",
                    "fishing_fusion_mode_count": axis["mode_count"],
                    "fishing_fusion_axis_bearing_mod180": axis["bearing_mod180"],
                    "fishing_fusion_cross_mode_difference_deg": axis[
                        "cross_mode_difference_deg"
                    ],
                    "fishing_fusion_minimum_elongation": axis["minimum_elongation"],
                    "fishing_fusion_maximum_consistency_deg": axis[
                        "maximum_consistency_deg"
                    ],
                    "fishing_length_pixels": axis["length_pixels"],
                    "fishing_validation_error": str(exc),
                    **summary,
                }
            )

    output = pd.DataFrame(evidence_rows)
    output_path = Path(args.output_csv)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False)
    print(f"Evidence CSV: {output_path}")
    print(f"Fishing image-eligible: {len(eligible)}")
    print(f"Fishing validated: {len(validated)}")
    if validated:
        print(pd.DataFrame(validated).to_string(index=False))


if __name__ == "__main__":
    main()
