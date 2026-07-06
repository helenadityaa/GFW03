import argparse
import importlib.util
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


PASS2_COLUMNS = [
    "head_tail_pass2_status",
    "head_tail_pass2_error",
    "head_tail_axis_source",
    "head_tail_vv_axis_bearing_mod180",
    "head_tail_vh_axis_bearing_mod180",
    "head_tail_cross_pol_difference_deg",
]
PASS2_MIN_LENGTH_PIXELS = 3.0


def row_key(row):
    return "|".join(
        [
            BASE.clean_text(row.get("scene")),
            BASE.clean_text(row.get("Center_x")),
            BASE.clean_text(row.get("Center_y")),
            BASE.clean_text(row.get("category")).lower(),
        ]
    )


def axis_is_acceptable(axis):
    return (
        axis is not None
        and axis["elongation"] >= 2.5
        and axis["consistency_deg"] <= 20.0
    )


def axis_is_strong(axis):
    return (
        axis is not None
        and axis["elongation"] >= 4.0
        and axis["consistency_deg"] <= 12.0
    )


def detect_axis_or_none(path, expected_length_pixels):
    try:
        return BASE.detect_sar_axis(path, expected_length_pixels), ""
    except Exception as exc:
        return None, str(exc)


def build_axis_evidence(row, dataset_root):
    manual_length = BASE.number(row.get("Manual_Length"))
    center_x = BASE.number(row.get("Center_x"))
    center_y = BASE.number(row.get("Center_y"))
    if not all(math.isfinite(value) for value in [manual_length, center_x, center_y]):
        raise RuntimeError("center atau Manual_Length tidak valid")

    vv_path = BASE.patch_file_for_row(dataset_root, row)
    vh_path = vv_path.with_name(f"{vv_path.stem}_vh{vv_path.suffix}")
    if not vh_path.exists():
        raise RuntimeError(f"patch VH tidak ditemukan: {vh_path}")

    with rasterio.open(vv_path) as src:
        pixel_resolution = abs(float(src.res[0]))
    expected_length_pixels = manual_length / pixel_resolution
    if expected_length_pixels < PASS2_MIN_LENGTH_PIXELS:
        raise RuntimeError(
            f"panjang kapal kurang dari {PASS2_MIN_LENGTH_PIXELS:g} pixel untuk pass2"
        )

    vv_axis, vv_error = detect_axis_or_none(vv_path, expected_length_pixels)
    vh_axis, vh_error = detect_axis_or_none(vh_path, expected_length_pixels)

    if axis_is_acceptable(vv_axis) and axis_is_acceptable(vh_axis):
        cross_difference = BASE.angular_difference_mod180(
            vv_axis["bearing_mod180"], vh_axis["bearing_mod180"]
        )
        if cross_difference <= 10.0 and (
            axis_is_strong(vv_axis) or axis_is_strong(vh_axis)
        ):
            bearing = BASE.circular_mean_mod180(
                [vv_axis["bearing_mod180"], vh_axis["bearing_mod180"]]
            )
            best_axis = max(
                [vv_axis, vh_axis],
                key=lambda axis: axis["elongation"] / (1.0 + axis["consistency_deg"]),
            )
            return {
                "source": "VV_VH_consensus",
                "bearing_mod180": bearing,
                "best_axis": best_axis,
                "vv_axis": vv_axis,
                "vh_axis": vh_axis,
                "cross_difference_deg": cross_difference,
                "pixel_resolution_m": pixel_resolution,
                "length_pixels": expected_length_pixels,
                "vv_path": vv_path,
                "vh_path": vh_path,
            }
        raise RuntimeError("VV dan VH tidak memiliki konsensus arah yang kuat")

    if not axis_is_acceptable(vv_axis) and axis_is_strong(vh_axis):
        return {
            "source": "VH_rescue",
            "bearing_mod180": vh_axis["bearing_mod180"],
            "best_axis": vh_axis,
            "vv_axis": vv_axis,
            "vh_axis": vh_axis,
            "cross_difference_deg": "",
            "pixel_resolution_m": pixel_resolution,
            "length_pixels": expected_length_pixels,
            "vv_path": vv_path,
            "vh_path": vh_path,
        }

    reasons = []
    if vv_error:
        reasons.append(f"VV: {vv_error}")
    if vh_error:
        reasons.append(f"VH: {vh_error}")
    if not reasons:
        reasons.append("VV/VH tidak memenuhi kualitas minimum")
    raise RuntimeError("; ".join(reasons))


def orient_axis_to_motion(axis_bearing, motion_bearing):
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


def calculate_additional_evidence(row, axis_evidence, presence_rows):
    motion = BASE.build_motion_evidence(row, presence_rows)
    axis_difference = BASE.angular_difference_mod180(
        axis_evidence["bearing_mod180"], motion["bearing"]
    )

    if axis_evidence["source"] == "VV_VH_consensus":
        if axis_difference > 15.0:
            raise RuntimeError("konsensus VV/VH tidak sejajar kuat dengan arah AIS")
        if motion["nearest_scene_distance_km"] > 10.0:
            raise RuntimeError("posisi AIS terdekat lebih dari 10 km")
        method = "SAR_VV_VH_consensus_plus_GFW_AIS_presence_motion"
    else:
        if axis_difference > 12.0:
            raise RuntimeError("sumbu VH tidak sejajar kuat dengan arah AIS")
        if motion["nearest_scene_distance_km"] > 7.5:
            raise RuntimeError("posisi AIS terdekat lebih dari 7.5 km")
        if motion["distance_km"] < 5.0:
            raise RuntimeError("pergerakan AIS kurang dari 5 km untuk validasi VH")
        method = "SAR_VH_rescue_plus_GFW_AIS_presence_motion"

    center_x = BASE.number(row.get("Center_x"))
    center_y = BASE.number(row.get("Center_y"))
    half_length = axis_evidence["length_pixels"] / 2.0
    axis_dx, axis_dy = orient_axis_to_motion(
        axis_evidence["bearing_mod180"], motion["bearing"]
    )
    head_x = int(round(center_x + axis_dx * half_length))
    head_y = int(round(center_y + axis_dy * half_length))
    tail_x = int(round(center_x - axis_dx * half_length))
    tail_y = int(round(center_y - axis_dy * half_length))

    best_axis = axis_evidence["best_axis"]
    vv_axis = axis_evidence["vv_axis"]
    vh_axis = axis_evidence["vh_axis"]
    before = motion["before"]
    after = motion["after"]
    return {
        "Head_x": head_x,
        "Head_y": head_y,
        "Tail_x": tail_x,
        "Tail_y": tail_y,
        "head_tail_status": "filled",
        "head_tail_method": method,
        "head_tail_confidence": "high",
        "head_tail_pixel_resolution_m": axis_evidence["pixel_resolution_m"],
        "head_tail_length_pixels": axis_evidence["length_pixels"],
        "sar_axis_bearing_mod180": axis_evidence["bearing_mod180"],
        "sar_axis_elongation": best_axis["elongation"],
        "sar_axis_component_area": best_axis["area"],
        "sar_axis_threshold_percentile": best_axis["percentile"],
        "sar_axis_consistency_deg": best_axis["consistency_deg"],
        "ais_motion_bearing": motion["bearing"],
        "ais_motion_distance_km": motion["distance_km"],
        "ais_before_timestamp": before["dt"].isoformat(),
        "ais_after_timestamp": after["dt"].isoformat(),
        "ais_before_lat": before["lat"],
        "ais_before_lon": before["lon"],
        "ais_after_lat": after["lat"],
        "ais_after_lon": after["lon"],
        "ais_nearest_scene_distance_km": motion["nearest_scene_distance_km"],
        "axis_ais_angle_difference_deg": axis_difference,
        "head_tail_error": "",
        "head_tail_pass2_status": "filled",
        "head_tail_pass2_error": "",
        "head_tail_axis_source": axis_evidence["source"],
        "head_tail_vv_axis_bearing_mod180": (
            "" if vv_axis is None else vv_axis["bearing_mod180"]
        ),
        "head_tail_vh_axis_bearing_mod180": (
            "" if vh_axis is None else vh_axis["bearing_mod180"]
        ),
        "head_tail_cross_pol_difference_deg": axis_evidence[
            "cross_difference_deg"
        ],
    }


def apply_results(df, results):
    output_rows = []
    for _, original in df.iterrows():
        row = original.copy()
        for column in PASS2_COLUMNS:
            if column not in row:
                row[column] = ""
        if BASE.clean_text(row.get("head_tail_status")) == "filled":
            row["head_tail_pass2_status"] = "already_filled"
        else:
            result = results.get(row_key(row), {})
            for column, value in result.items():
                row[column] = value
        output_rows.append(row)
    return pd.DataFrame(output_rows)


def render_overlay(row, axis_source, dataset_root, output_dir):
    patch_name = BASE.clean_text(row.get("patch"))
    patch_path = Path(dataset_root) / "Patch" / patch_name
    if axis_source == "VH_rescue":
        patch_path = patch_path.with_name(f"{patch_path.stem}_vh{patch_path.suffix}")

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

    def local_point(global_x, global_y):
        return (
            int(round(local_center[0] + BASE.number(global_x) - center_x)),
            int(round(local_center[1] + BASE.number(global_y) - center_y)),
        )

    head = local_point(row.get("Head_x"), row.get("Head_y"))
    tail = local_point(row.get("Tail_x"), row.get("Tail_y"))
    cv2.line(image, tail, head, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.circle(image, head, 3, (0, 255, 0), -1, cv2.LINE_AA)
    cv2.circle(image, tail, 3, (0, 0, 255), -1, cv2.LINE_AA)
    cv2.putText(
        image,
        axis_source,
        (3, 12),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.3,
        (0, 255, 255),
        1,
        cv2.LINE_AA,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_dir / f"{Path(patch_name).stem}.png"), image)


def make_contact_sheet(overlay_dir, output_path):
    paths = sorted(overlay_dir.glob("*.png"))
    if not paths:
        return
    tiles = []
    for path in paths:
        image = cv2.imread(str(path))
        tiles.append(cv2.resize(image, (192, 192), interpolation=cv2.INTER_NEAREST))
    columns = 5
    rows = math.ceil(len(tiles) / columns)
    sheet = np.zeros((rows * 192, columns * 192, 3), dtype=np.uint8)
    for index, tile in enumerate(tiles):
        row = index // columns
        column = index % columns
        sheet[row * 192 : (row + 1) * 192, column * 192 : (column + 1) * 192] = tile
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), sheet)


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
        "--cache_json",
        default="outputs/cache/gfw_ais_presence_head_tail_cache.json",
    )
    parser.add_argument(
        "--token_file",
        default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py",
    )
    parser.add_argument(
        "--overlay_dir",
        default="outputs/figures/head_tail_pass2_overlays",
    )
    parser.add_argument(
        "--contact_sheet",
        default="outputs/figures/head_tail_pass2_contact_sheet.png",
    )
    parser.add_argument("--skip_queries", action="store_true")
    args = parser.parse_args()

    dataset_root = Path(args.dataset_root)
    metadata_dir = dataset_root / "metadata"
    metadata_path = Path(args.metadata_csv) if args.metadata_csv else (
        metadata_dir / "metadata_gfw_ais_identity.csv"
    )
    metadata_vv_vh_path = (
        Path(args.metadata_with_vv_vh_csv)
        if args.metadata_with_vv_vh_csv
        else metadata_dir / "metadata_with_vv_vh_gfw_ais_identity.csv"
    )
    output_path = Path(args.output_csv) if args.output_csv else (
        metadata_dir / "metadata_gfw_ais_identity_head_tail_pass2.csv"
    )
    output_vv_vh_path = (
        Path(args.output_with_vv_vh_csv)
        if args.output_with_vv_vh_csv
        else metadata_dir / "metadata_with_vv_vh_gfw_ais_identity_head_tail_pass2.csv"
    )

    df = pd.read_csv(metadata_path, dtype=str).fillna("")
    cache = BASE.load_cache(args.cache_json)
    axis_by_key = {}
    results = {}

    for _, row in df.iterrows():
        key = row_key(row)
        if BASE.clean_text(row.get("head_tail_status")) == "filled":
            continue
        try:
            axis_by_key[key] = build_axis_evidence(row, dataset_root)
            results[key] = {
                "head_tail_pass2_status": "axis_eligible",
                "head_tail_pass2_error": "",
            }
        except Exception as exc:
            results[key] = {
                "head_tail_pass2_status": "not_filled",
                "head_tail_pass2_error": str(exc),
            }

    missing_presence = []
    for _, row in df.iterrows():
        key = row_key(row)
        if key not in axis_by_key:
            continue
        cached_rows = cache.get(BASE.cache_key(row), {}).get("rows", [])
        if len(cached_rows) < 2:
            missing_presence.append(row)

    if missing_presence and not args.skip_queries:
        token_file = (Path.cwd() / args.token_file).resolve()
        token = BASE.load_token(token_file)
        for index, row in enumerate(missing_presence, start=1):
            cache_id = BASE.cache_key(row)
            try:
                cache[cache_id] = {
                    "rows": BASE.query_presence_with_fallback(token, row),
                    "error": "",
                }
            except Exception as exc:
                cache[cache_id] = {"rows": [], "error": str(exc)}
            if index % 5 == 0 or index == len(missing_presence):
                BASE.save_cache(cache, args.cache_json)
                print(f"AIS Presence pass2: {index}/{len(missing_presence)}")

    for _, row in df.iterrows():
        key = row_key(row)
        if key not in axis_by_key:
            continue
        cache_entry = cache.get(BASE.cache_key(row), {})
        try:
            results[key] = calculate_additional_evidence(
                row, axis_by_key[key], cache_entry.get("rows", [])
            )
        except Exception as exc:
            results[key] = {
                "head_tail_pass2_status": "not_filled",
                "head_tail_pass2_error": str(exc),
            }

    output = apply_results(df, results)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False)

    vv_vh = pd.read_csv(metadata_vv_vh_path, dtype=str).fillna("")
    output_vv_vh = apply_results(vv_vh, results)
    output_vv_vh.to_csv(output_vv_vh_path, index=False)

    overlay_dir = Path(args.overlay_dir)
    additional = output[output["head_tail_pass2_status"] == "filled"]
    for _, row in additional.iterrows():
        render_overlay(row, row["head_tail_axis_source"], dataset_root, overlay_dir)
    make_contact_sheet(overlay_dir, Path(args.contact_sheet))

    print(f"Output metadata pass2: {output_path}")
    print(f"Output metadata VV/VH pass2: {output_vv_vh_path}")
    print(f"Tambahan head/tail terisi: {len(additional)}")
    if not additional.empty:
        print("Tambahan berdasarkan kategori:")
        print(additional["category"].value_counts().to_string())
        print("Tambahan berdasarkan metode:")
        print(additional["head_tail_method"].value_counts().to_string())
    print("Alasan pass2 belum terisi:")
    print(
        output.loc[
            output["head_tail_pass2_status"] == "not_filled",
            "head_tail_pass2_error",
        ]
        .value_counts()
        .head(15)
        .to_string()
    )


if __name__ == "__main__":
    main()
