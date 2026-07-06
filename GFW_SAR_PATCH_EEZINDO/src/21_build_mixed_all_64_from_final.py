import argparse
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import rasterio
    from PIL import Image
    from rasterio.windows import Window
except ModuleNotFoundError as exc:
    raise SystemExit(
        f"ERROR: library '{exc.name}' belum terinstall. "
        "Install requirements.txt terlebih dahulu."
    ) from None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL"
)
DEFAULT_OUTPUT = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_FINAL"
)
TARGET_SIZE = 64


PAIR_COLUMNS = {
    "Patch": ("patch_vv_actual_file", "patch_vh_actual_file"),
    "Patch_Cal": ("patch_cal_vv_actual_file", "patch_cal_vh_actual_file"),
}


def clean_text(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def ensure_new_output(output_root, overwrite=False):
    if output_root.exists() and any(output_root.iterdir()):
        if not overwrite:
            raise RuntimeError(
                f"Output folder sudah ada dan tidak kosong: {output_root}\n"
                "Pakai --overwrite kalau memang mau membuat ulang folder ini."
            )
        shutil.rmtree(output_root)
    for subdir in ["Patch", "Patch_Cal", "Patch_Uint8", "Patch_RGB", "metadata"]:
        (output_root / subdir).mkdir(parents=True, exist_ok=True)


def validate_tif_size(path, expected_size):
    with rasterio.open(path) as src:
        if src.width != expected_size or src.height != expected_size:
            raise RuntimeError(f"ukuran tidak sesuai {path}: {src.width}x{src.height}")


def center_crop_tif(src_file, dst_file, size):
    src_file = Path(src_file)
    dst_file = Path(dst_file)
    dst_file.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.open(src_file) as src:
        if src.width == size and src.height == size:
            shutil.copy2(src_file, dst_file)
            return src.width, src.height
        if src.width < size or src.height < size:
            raise RuntimeError(f"source lebih kecil dari {size}: {src_file}")

        col_off = (src.width - size) // 2
        row_off = (src.height - size) // 2
        window = Window(col_off=col_off, row_off=row_off, width=size, height=size)
        data = src.read(window=window)
        profile = src.profile.copy()
        profile.update(
            {
                "driver": "GTiff",
                "height": size,
                "width": size,
                "transform": src.window_transform(window),
            }
        )

    with rasterio.open(dst_file, "w", **profile) as dst:
        dst.write(data)
    validate_tif_size(dst_file, size)
    return src.width, src.height


def robust_uint8(data):
    data = data.astype("float32")
    finite_mask = np.isfinite(data)
    if not finite_mask.any():
        raise RuntimeError("patch tidak memiliki nilai finite")

    valid = data[finite_mask]
    p2, p98 = np.percentile(valid, [2, 98])
    if not np.isfinite(p2) or not np.isfinite(p98) or p98 <= p2:
        p2 = float(np.nanmin(valid))
        p98 = float(np.nanmax(valid))
    if not np.isfinite(p2) or not np.isfinite(p98) or p98 <= p2:
        return np.zeros(data.shape, dtype="uint8")

    clipped = np.clip(data, p2, p98)
    scaled = (clipped - p2) / (p98 - p2)
    scaled = np.where(np.isfinite(scaled), scaled, 0)
    return np.clip(np.round(scaled * 255), 0, 255).astype("uint8")


def write_uint8_from_cal(cal_file, dst_file):
    dst_file = Path(dst_file)
    dst_file.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(cal_file) as src:
        data = src.read(1)
        profile = src.profile.copy()

    uint8 = robust_uint8(data)
    profile.update(
        {
            "driver": "GTiff",
            "count": 1,
            "dtype": "uint8",
            "compress": "deflate",
            "nodata": None,
        }
    )
    with rasterio.open(dst_file, "w", **profile) as dst:
        dst.write(uint8, 1)
    validate_tif_size(dst_file, TARGET_SIZE)


def to_opensarship_rgb(data):
    data = data.astype("uint8")
    red = data
    green = np.clip(np.sqrt(data.astype("float32") / 255.0) * 255.0, 0, 255).astype("uint8")
    blue = np.clip(255 - (data.astype("uint16") // 2), 0, 255).astype("uint8")
    return np.dstack([red, green, blue])


def write_rgb_from_uint8(uint8_file, dst_file):
    dst_file = Path(dst_file)
    dst_file.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(uint8_file) as src:
        data = src.read(1)
    rgb = to_opensarship_rgb(data)
    Image.fromarray(rgb, mode="RGB").save(dst_file)
    with Image.open(dst_file) as image:
        if image.mode != "RGB" or image.size != (TARGET_SIZE, TARGET_SIZE):
            raise RuntimeError(f"PNG RGB tidak valid: {dst_file}")


def path_for(source_root, stage, name):
    name = clean_text(name)
    if not name:
        return None
    return source_root / stage / name


def process_stage_pair(row, source_root, output_root, stage, manifest_row, conversion_rows):
    vv_col, vh_col = PAIR_COLUMNS[stage]
    category = clean_text(row.get("category"))
    for pol, column in [("vv", vv_col), ("vh", vh_col)]:
        filename = clean_text(row.get(column))
        src_file = path_for(source_root, stage, filename)
        dst_file = output_root / stage / filename
        if src_file is None or not src_file.exists():
            raise FileNotFoundError(f"file tidak ditemukan: {src_file}")
        source_width, source_height = center_crop_tif(src_file, dst_file, TARGET_SIZE)
        conversion_rows.append(
            {
                "scene": clean_text(row.get("scene")),
                "category": category,
                "polarization": pol,
                "stage": stage,
                "source_file": str(src_file.relative_to(PROJECT_ROOT)),
                "output_file": str(dst_file.relative_to(PROJECT_ROOT)),
                "source_width": source_width,
                "source_height": source_height,
                "output_width": TARGET_SIZE,
                "output_height": TARGET_SIZE,
            }
        )
        manifest_row[f"{stage.lower()}_{pol}_actual_file"] = filename


def process_uint8_and_rgb(row, output_root, conversion_rows):
    category = clean_text(row.get("category"))
    for pol, cal_col, uint8_col, rgb_col in [
        ("vv", "patch_cal_vv_actual_file", "patch_uint8_vv_actual_file", "patch_rgb_vv_actual_file"),
        ("vh", "patch_cal_vh_actual_file", "patch_uint8_vh_actual_file", "patch_rgb_vh_actual_file"),
    ]:
        cal_name = clean_text(row.get(cal_col))
        uint8_name = clean_text(row.get(uint8_col))
        rgb_name = clean_text(row.get(rgb_col))
        if not uint8_name:
            uint8_name = cal_name
        if not rgb_name:
            rgb_name = str(Path(uint8_name).with_suffix(".png"))

        cal_file = output_root / "Patch_Cal" / cal_name
        uint8_file = output_root / "Patch_Uint8" / uint8_name
        rgb_file = output_root / "Patch_RGB" / rgb_name

        write_uint8_from_cal(cal_file, uint8_file)
        write_rgb_from_uint8(uint8_file, rgb_file)

        conversion_rows.append(
            {
                "scene": clean_text(row.get("scene")),
                "category": category,
                "polarization": pol,
                "stage": "Patch_Uint8",
                "source_file": str(cal_file.relative_to(PROJECT_ROOT)),
                "output_file": str(uint8_file.relative_to(PROJECT_ROOT)),
                "source_width": TARGET_SIZE,
                "source_height": TARGET_SIZE,
                "output_width": TARGET_SIZE,
                "output_height": TARGET_SIZE,
            }
        )
        conversion_rows.append(
            {
                "scene": clean_text(row.get("scene")),
                "category": category,
                "polarization": pol,
                "stage": "Patch_RGB",
                "source_file": str(uint8_file.relative_to(PROJECT_ROOT)),
                "output_file": str(rgb_file.relative_to(PROJECT_ROOT)),
                "source_width": TARGET_SIZE,
                "source_height": TARGET_SIZE,
                "output_width": TARGET_SIZE,
                "output_height": TARGET_SIZE,
            }
        )


def build_dataset(source_root, output_root, overwrite):
    metadata_path = source_root / "metadata" / "metadata_with_vv_vh_gfw_ais_identity.csv"
    if not metadata_path.exists():
        raise FileNotFoundError(f"metadata tidak ditemukan: {metadata_path}")

    ensure_new_output(output_root, overwrite=overwrite)
    metadata = pd.read_csv(metadata_path)

    conversion_rows = []
    output_rows = []
    for row in metadata.to_dict(orient="records"):
        out_row = dict(row)
        for stage in ["Patch", "Patch_Cal"]:
            process_stage_pair(row, source_root, output_root, stage, out_row, conversion_rows)
        process_uint8_and_rgb(row, output_root, conversion_rows)
        out_row["patch_size"] = TARGET_SIZE
        out_row["source_dataset"] = source_root.name
        output_rows.append(out_row)

    output_metadata = pd.DataFrame(output_rows)
    output_metadata.to_csv(
        output_root / "metadata" / "metadata_with_vv_vh_gfw_ais_identity.csv",
        index=False,
    )
    output_metadata.to_csv(output_root / "metadata" / "metadata.csv", index=False)
    output_metadata.to_csv(output_root / "metadata" / "dataset_metadata.csv", index=False)
    pd.DataFrame(conversion_rows).to_csv(
        output_root / "metadata" / "all64_conversion_manifest.csv",
        index=False,
    )

    if (source_root / "XML").exists():
        shutil.copytree(source_root / "XML", output_root / "XML", dirs_exist_ok=True)

    print(f"Source: {source_root}")
    print(f"Output: {output_root}")
    print(f"Rows: {len(output_metadata)}")
    print(output_metadata["category"].value_counts(dropna=False).to_string())
    print("Patch size: 64x64")
    print("RGB style: opensarship")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source_root", default=str(DEFAULT_SOURCE))
    parser.add_argument("--output_root", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    build_dataset(
        source_root=Path(args.source_root),
        output_root=Path(args.output_root),
        overwrite=args.overwrite,
    )


if __name__ == "__main__":
    main()
