import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from utils import ensure_parent, timestamp_now_utc


FIELDS = [
    "source_row_index",
    "original_scene_id",
    "stac_item_id",
    "timestamp",
    "lat",
    "lon",
    "category_name",
    "original_matched_category",
    "polarization",
    "center_x",
    "center_y",
    "patch_file",
    "patch_cal_file",
    "patch_uint8_file",
    "patch_rgb_file",
    "patch_status",
]

AIS_FIELDS = [
    "Head_x",
    "Head_y",
    "Tail_x",
    "Tail_y",
    "UpperLeft_x",
    "UpperLeft_y",
    "LowerRight_x",
    "LowerRight_y",
    "UpperLeft_LowerRight_status",
    "UpperLeft_LowerRight_source",
    "Manual_Length",
    "MMSI",
    "IMO",
    "GT",
    "DWT",
    "IMO_source",
    "GT_source",
    "DWT_source",
    "IMO_source_url",
    "GT_source_url",
    "DWT_source_url",
    "Name",
    "Ship_Type",
    "Length_overall",
    "Breadth_extreme",
    "Draught",
    "Gross_tonnage",
    "Deadweight",
    "gfw_dataset",
    "gfw_lookup_status",
    "gfw_total",
    "gfw_vessel_id",
    "gfw_ssvid",
    "gfw_name",
    "gfw_flag",
    "gfw_callsign",
    "gfw_imo",
    "gfw_shiptype",
    "gfw_shiptype_source",
    "gfw_geartype",
    "gfw_geartype_source",
    "gfw_self_period_from",
    "gfw_self_period_to",
    "gfw_registry_match",
    "gfw_registry_ssvid",
    "gfw_registry_name",
    "gfw_registry_flag",
    "gfw_registry_imo",
    "gfw_registry_length_m",
    "gfw_registry_width_m",
    "gfw_registry_draught_m",
    "gfw_registry_tonnage_gt",
    "gfw_registry_deadweight",
    "gfw_registry_tonnage_gt_source",
    "gfw_registry_deadweight_source",
    "gfw_error",
    "vesselfinder_gt",
    "vesselfinder_imo",
    "vesselfinder_mmsi",
    "vesselfinder_name",
    "vesselfinder_source_url",
    "vesselfinder_gt_status",
    "vesselfinder_imo_status",
    "boat_agent_imo",
    "boat_agent_gt",
    "boat_agent_name",
    "boat_agent_source_url",
    "boat_agent_imo_status",
    "shipxplorer_imo",
    "shipxplorer_gt",
    "shipxplorer_dwt",
    "shipxplorer_name",
    "shipxplorer_source_url",
    "shipxplorer_status",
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
    "head_tail_pass2_status",
    "head_tail_pass2_error",
    "head_tail_axis_source",
    "head_tail_vv_axis_bearing_mod180",
    "head_tail_vh_axis_bearing_mod180",
    "head_tail_cross_pol_difference_deg",
    "gfw_sar_bearing_status",
    "gfw_sar_bearing",
    "gfw_sar_bearing_feature_id",
    "gfw_sar_bearing_timestamp",
    "gfw_sar_bearing_match_distance_m",
    "gfw_sar_bearing_existing_head_difference_deg",
    "gfw_sar_bearing_error",
    "Sog",
    "AIS_Longitude",
    "AIS_Latitude",
    "Cog",
    "AIS_update_status",
    "AIS_update_source_kind",
    "AIS_update_source_dataset",
    "AIS_update_source_file",
    "AIS_update_source_cache",
    "AIS_update_source_url",
    "AIS_update_fetch_time_utc",
    "AIS_update_datetime",
    "AIS_update_time_gap_hours",
    "AIS_update_note",
    "AIS_update_candidate_gfw_vessel_id",
    "AIS_update_candidate_name",
    "AIS_update_candidate_match_note",
    "AIS_update_center_distance_km",
    "SOG_COG_method",
]


def text_value(value):
    if pd.isna(value):
        return ""
    return str(value)


def normalized_text(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def add_merge_key(df, scene_column, center_x_column, center_y_column, category_column):
    out = df.copy()
    out["_ship_xml_scene_key"] = out[scene_column].map(normalized_text)
    out["_ship_xml_center_x_key"] = out[center_x_column].map(normalized_text)
    out["_ship_xml_center_y_key"] = out[center_y_column].map(normalized_text)
    out["_ship_xml_category_key"] = out[category_column].map(normalized_text).str.lower()
    return out


def merge_ais_metadata(ship_df, ais_metadata_csv):
    if not ais_metadata_csv:
        return ship_df

    ais_path = Path(ais_metadata_csv)
    if not ais_path.exists():
        raise FileNotFoundError(f"Metadata AIS tidak ditemukan: {ais_path}")

    ais = pd.read_csv(ais_path, dtype=str).fillna("")
    required = ["scene", "Center_x", "Center_y", "category"]
    missing = [column for column in required if column not in ais.columns]
    if missing:
        raise ValueError(f"Kolom wajib metadata AIS tidak lengkap: {missing}")

    source_scene = "original_scene_id" if "original_scene_id" in ship_df.columns else "scene_id"
    keyed_ship = add_merge_key(
        ship_df,
        source_scene,
        "center_x",
        "center_y",
        "category_name",
    )
    keyed_ais = add_merge_key(
        ais,
        "scene",
        "Center_x",
        "Center_y",
        "category",
    )

    available_ais_fields = [column for column in AIS_FIELDS if column in keyed_ais.columns]
    merge_columns = [
        "_ship_xml_scene_key",
        "_ship_xml_center_x_key",
        "_ship_xml_center_y_key",
        "_ship_xml_category_key",
    ] + available_ais_fields
    keyed_ais = keyed_ais[merge_columns].drop_duplicates(
        subset=[
            "_ship_xml_scene_key",
            "_ship_xml_center_x_key",
            "_ship_xml_center_y_key",
            "_ship_xml_category_key",
        ],
        keep="first",
    )

    merged = keyed_ship.merge(
        keyed_ais,
        on=[
            "_ship_xml_scene_key",
            "_ship_xml_center_x_key",
            "_ship_xml_center_y_key",
            "_ship_xml_category_key",
        ],
        how="left",
        validate="many_to_one",
    )
    return merged.drop(
        columns=[
            "_ship_xml_scene_key",
            "_ship_xml_center_x_key",
            "_ship_xml_center_y_key",
            "_ship_xml_category_key",
        ]
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--metadata_csv",
        default="data/opensarship_like/metadata/dataset_metadata.csv",
    )
    parser.add_argument("--ais_metadata_csv", default="")
    parser.add_argument("--output_xml", default="data/opensarship_like/XML/Ship.xml")
    args = parser.parse_args()

    df = pd.read_csv(args.metadata_csv, dtype=str).fillna("")
    if "patch_status" in df.columns:
        ship_df = df[df["patch_status"].astype(str).str.lower() == "success"].copy()
    else:
        ship_df = df.copy()

    ship_df = merge_ais_metadata(ship_df, args.ais_metadata_csv)

    root = ET.Element("ShipPatchDataset")
    root.set("generated_at_utc", timestamp_now_utc())
    root.set("description", "Dataset patch metadata generated by pipeline, not original Sentinel-1 XML")
    if args.ais_metadata_csv:
        root.set("ais_metadata_csv", str(args.ais_metadata_csv))

    for index, row in ship_df.iterrows():
        ship = ET.SubElement(root, "Ship")
        ship.set("id", str(index))
        ship.set("patch_name", text_value(row.get("patch_name", "")))
        ship.set("category", text_value(row.get("category_name", "")))
        ship.set("polarization", text_value(row.get("polarization", "")))

        for field in FIELDS:
            element = ET.SubElement(ship, field)
            element.text = text_value(row.get(field, ""))

        if args.ais_metadata_csv:
            ais_element = ET.SubElement(ship, "AIS_GFW")
            for field in AIS_FIELDS:
                element = ET.SubElement(ais_element, field)
                element.text = text_value(row.get(field, ""))

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    output_xml = Path(args.output_xml)
    ensure_parent(output_xml)
    tree.write(output_xml, encoding="utf-8", xml_declaration=True)
    print(f"Ship XML: {output_xml}")
    print(f"Jumlah patch sukses dalam XML: {len(ship_df)}")


if __name__ == "__main__":
    main()
