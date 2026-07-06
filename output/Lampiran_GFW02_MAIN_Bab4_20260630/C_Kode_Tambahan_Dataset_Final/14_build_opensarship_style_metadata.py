import argparse
from pathlib import Path

import pandas as pd


OPENSARSHIP_COLUMNS = [
    "scene",
    "Center_x",
    "Center_y",
    "patch",
    "patch_cal",
    "patch_rgb_vv",
    "patch_rgb_vh",
    "category",
    "Head_x",
    "Head_y",
    "Tail_x",
    "Tail_y",
    "UpperLeft_x",
    "UpperLeft_y",
    "LowerRight_x",
    "LowerRight_y",
    "Manual_Length",
    "Center_longitude",
    "Center_latitude",
    "North_Direction",
    "Chip_Direction",
    "Incidence",
    "Elevation",
    "Slant_Range_Time",
    "MMSI",
    "Nav_Status",
    "Rot",
    "Sog",
    "AIS_Longitude",
    "AIS_Latitude",
    "Projected_Latitude",
    "Projected_Longitude",
    "Cog",
    "True_Head",
    "AIS_Length",
    "AIS_Width",
    "Draught",
    "Name",
    "Ship_Type",
    "Length_overall",
    "Breadth_extreme",
    "Elaborated_type",
    "Gross_tonnage",
    "Deadweight",
]


def clean_value(value):
    if pd.isna(value):
        return ""
    return value


def file_name(value):
    value = clean_value(value)
    if value == "":
        return ""
    return Path(str(value)).name


def text_or_blank(row, column):
    if column not in row or pd.isna(row[column]):
        return ""
    return row[column]


def mmsi_value(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return text


def build_rows(dataset_metadata):
    df = pd.read_csv(dataset_metadata)
    df = df[df["patch_status"].astype(str).str.lower() == "success"].copy()
    if "patch_name" not in df.columns or "polarization" not in df.columns:
        raise ValueError("dataset metadata wajib memiliki kolom patch_name dan polarization")

    rows = []
    for patch_name, group in df.groupby("patch_name", sort=True):
        by_pol = {
            str(row["polarization"]).lower(): row
            for _, row in group.iterrows()
            if str(row.get("polarization", "")).lower() in {"vv", "vh"}
        }
        if "vv" not in by_pol or "vh" not in by_pol:
            raise RuntimeError(f"pasangan VV/VH tidak lengkap untuk patch_name={patch_name}")

        vv = by_pol["vv"]
        vh = by_pol["vh"]
        scene = text_or_blank(vv, "original_scene_id") or text_or_blank(vv, "scene_id")

        output = {column: "" for column in OPENSARSHIP_COLUMNS}
        output.update(
            {
                "scene": scene,
                "Center_x": text_or_blank(vv, "center_x"),
                "Center_y": text_or_blank(vv, "center_y"),
                # Schema contoh hanya punya satu kolom patch/patch_cal.
                # Pipeline ini menyimpan VV dan VH sebagai file terpisah,
                # jadi metadata OpenSARShip-style memakai VV sebagai referensi utama.
                "patch": file_name(vv.get("patch_file", "")),
                "patch_cal": file_name(vv.get("patch_cal_file", "")),
                "patch_rgb_vv": file_name(vv.get("patch_rgb_file", "")),
                "patch_rgb_vh": file_name(vh.get("patch_rgb_file", "")),
                "category": "Fishing",
                "Manual_Length": text_or_blank(vv, "length_m"),
                "Center_longitude": text_or_blank(vv, "lon"),
                "Center_latitude": text_or_blank(vv, "lat"),
                "MMSI": mmsi_value(vv.get("mmsi", "")),
                "Elaborated_type": "Fishing",
            }
        )
        rows.append(output)

    return pd.DataFrame(rows, columns=OPENSARSHIP_COLUMNS)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset_metadata",
        default="data/opensarship_like/FULL_FISHING_64_FINAL/metadata/dataset_metadata.csv",
    )
    parser.add_argument(
        "--output_csv",
        default="data/opensarship_like/FULL_FISHING_64_FINAL/metadata/metadata.csv",
    )
    args = parser.parse_args()

    output = build_rows(args.dataset_metadata)
    output_path = Path(args.output_csv)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False)

    print(f"OpenSARShip-style metadata: {output_path}")
    print(f"Rows: {len(output)}")
    print(f"Columns: {len(output.columns)}")


if __name__ == "__main__":
    main()
