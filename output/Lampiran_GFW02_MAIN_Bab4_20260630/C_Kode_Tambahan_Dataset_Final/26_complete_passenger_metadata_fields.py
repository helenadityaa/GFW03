import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = (
    PROJECT_ROOT
    / "data"
    / "opensarship_like"
    / "FULL_FISHING_BUNKER_CARGO_MIXED_64_FINAL"
)


PASSENGER_SOURCES = {
    "525002103": {
        "Name": "KMP.PERDANA NST",
        "IMO": "7378066",
        "Length_overall": "67.18",
        "Breadth_extreme": "12.02",
        "Gross_tonnage": "1645",
        "Deadweight": "395",
        "IMO_source": "VesselFinder MMSI/IMO exact match",
        "IMO_source_url": "https://www.vesselfinder.com/vessels/PERDANA-NUSANTARA-IMO-7378066-MMSI-525002103",
        "Length_overall_source": "VesselFinder vessel particulars",
        "Name_source": "VesselFinder AIS/vessel page",
    },
    "525101087": {
        "IMO": "9816957",
        "Length_overall": "68.5",
        "IMO_source": "ShipInfo MMSI/IMO exact match",
        "IMO_source_url": "https://shipinfo.net/vessels_map_imo_9816957",
        "Length_overall_source": "Universitas Hasanuddin thesis table for Sabuk Nusantara 81 LOA",
        "Length_overall_source_url": "https://repository.unhas.ac.id/35412/3/P092211006_tesis_20-02-2024%20Dapus.pdf",
    },
    "525100864": {
        "IMO": "8524650",
        "Length_overall": "35",
        "Breadth_extreme": "6",
        "Gross_tonnage": "168",
        "IMO_source": "Tradlinx MMSI/IMO exact match",
        "IMO_source_url": "https://www.tradlinx.com/en/vessel-tracking/132344-PUTRI-ANGGRENI-05-MMSI-525100864-IMO-8524650",
        "Length_overall_source": "Tradlinx Length/Width",
        "GT_source": "Dephub ISPS public list",
        "GT_source_url": "https://ppid.dephub.go.id/fileupload/informasi-berkala/20200729141655.DATA_KAPAL_YANG_TELAH_MENDAPATKAN_ISPS_CODE.pdf",
    },
    "525801704": {
        "Length_overall": "25",
        "Breadth_extreme": "8",
        "IMO_source": "No IMO listed on VesselFinder MMSI page",
        "IMO_source_url": "https://www.vesselfinder.com/vessels/details/525801704",
        "Length_overall_source": "VesselFinder AIS Length/Beam",
    },
    "525101082": {
        "IMO": "9799692",
        "Length_overall": "62.80",
        "Breadth_extreme": "12.00",
        "Gross_tonnage": "1259",
        "Deadweight": "455",
        "IMO_source": "VesselFinder MMSI/IMO exact match",
        "IMO_source_url": "https://www.vesselfinder.com/vessels/details/9799692",
        "Length_overall_source": "VesselFinder vessel particulars",
    },
    "525500160": {
        "IMO": "9900045",
        "Length_overall": "35",
        "Breadth_extreme": "10",
        "Gross_tonnage": "214",
        "IMO_source": "VesselFinder/ShipSpotting IMO match by vessel name",
        "IMO_source_url": "https://www.vesselfinder.com/vessels/details/9900045",
        "Length_overall_source": "MyShipTracking AIS Size",
        "Length_overall_source_url": "https://www.myshiptracking.com/vessels/herlin-19-mmsi-525500160-imo-",
    },
    "525601599": {
        "IMO": "9918066",
        "Gross_tonnage": "662",
        "Deadweight": "688",
        "IMO_source": "OffshoreShipAdvisor MMSI/IMO exact match",
        "IMO_source_url": "https://www.offshoreshipadvisor.com/oputa-yi-koo-9918066/",
    },
    "525001125": {
        "IMO": "9765665",
        "Length_overall": "100",
        "Breadth_extreme": "20",
        "Deadweight": "1157",
        "IMO_source": "Maritime Optima/Tradlinx MMSI/IMO exact match",
        "IMO_source_url": "https://maritimeoptima.com/public/vessels/pages/imo%3A9765665/mmsi%3A525001125/LEGUNDI.html",
        "Length_overall_source": "Maritime Optima LOA",
    },
    "525101056": {
        "IMO": "9828261",
        "Length_overall": "60.05",
        "Breadth_extreme": "11.89",
        "IMO_source": "Maritime Optima MMSI/IMO exact match; IMO checksum valid",
        "IMO_source_url": "https://maritimeoptima.com/public/vessels/pages/imo%3A9828261/mmsi%3A525101056/KN_BACAN.html",
        "Length_overall_source": "ShipXplorer AIS dimensions 197x39 ft converted to meters",
    },
    "525701713": {
        "Length_overall": "28",
        "Breadth_extreme": "8",
        "IMO_source": "MyShipTracking/VesselFinder list no IMO for MMSI",
        "IMO_source_url": "https://www.myshiptracking.com/vessels/triton-02-mmsi-525701713-imo-",
        "Length_overall_source": "VesselFinder/MyShipTracking AIS Size",
    },
    "535501062": {
        "Length_overall": "34",
        "Breadth_extreme": "6",
        "IMO_source": "MyShipTracking lists IMO as unavailable for exact MMSI",
        "IMO_source_url": "https://www.myshiptracking.com/vessels/mv-marina-exp-12-mmsi-535501062-imo-",
        "Length_overall_source": "MyShipTracking AIS Size",
    },
    "525119087": {
        "Length_overall": "68.5",
        "Breadth_extreme": "14",
        "IMO_source": "Existing GFW identity / vesseltracker corroboration",
        "IMO_source_url": "https://www.vesseltracker.com/en/Ships/Sabuk-Nusantara-77-9862267.html",
        "Length_overall_source": "Garuda Supplies shipyard principal dimensions",
        "Length_overall_source_url": "https://garudasupplies.com/en/product/sabuk-nusantara-77/",
    },
    "525119156": {
        "IMO_source": "VesselFinder MMSI page has no IMO/vessel particulars",
        "IMO_source_url": "https://www.vesselfinder.com/fr/vessels/details/525119156",
    },
    "525115025": {
        "IMO_source": "VesselFinder MMSI page has no IMO/vessel particulars",
        "IMO_source_url": "https://www.vesselfinder.com/vessels/details/525115025",
    },
    "50862783": {
        "IMO_source": "MyShipTracking/VesselFinder list no IMO for MMSI",
        "IMO_source_url": "https://www.myshiptracking.com/vessels/kmp-permata-lestari3-mmsi-50862783-imo-0",
    },
}


def clean(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "<na>"}:
        return ""
    return text


def mmsi_text(value):
    text = clean(value)
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return text


def numeric_text(value):
    text = clean(value)
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return str(number)


def ensure_columns(df, columns):
    for column in columns:
        if column not in df.columns:
            df[column] = ""
    return df


def backup_metadata_xml(dataset_root):
    stamp = pd.Timestamp.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "outputs" / f"backup_before_complete_passenger_metadata_{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for subdir in ["metadata", "XML"]:
        src = dataset_root / subdir
        if src.exists():
            shutil.copytree(src, backup_dir / subdir, dirs_exist_ok=True)
    print(f"Backup metadata/XML: {backup_dir}")


def fill_crop_bounds(df):
    for index, row in df.iterrows():
        cx = numeric_text(row.get("Center_x"))
        cy = numeric_text(row.get("Center_y"))
        if not cx or not cy:
            continue
        try:
            cx_i = int(float(cx))
            cy_i = int(float(cy))
        except ValueError:
            continue
        patch_size = int(float(clean(row.get("patch_size")) or 64))
        half = patch_size // 2
        df.at[index, "UpperLeft_x"] = str(cx_i - half)
        df.at[index, "UpperLeft_y"] = str(cy_i - half)
        df.at[index, "LowerRight_x"] = str(cx_i + half)
        df.at[index, "LowerRight_y"] = str(cy_i + half)
        df.at[index, "UpperLeft_LowerRight_status"] = "derived_from_crop_window"
        df.at[index, "UpperLeft_LowerRight_source"] = (
            f"Center_x/Center_y +/- patch_size/2; patch_size={patch_size}; "
            "LowerRight is exclusive crop-window edge"
        )
    return df


def complete_passenger_fields(df):
    source_rows = []
    for index, row in df.iterrows():
        if clean(row.get("category")) != "Passenger":
            continue

        mmsi = mmsi_text(row.get("MMSI"))
        source = PASSENGER_SOURCES.get(mmsi, {})

        for column in [
            "Name",
            "IMO",
            "Length_overall",
            "Breadth_extreme",
            "Gross_tonnage",
            "Deadweight",
        ]:
            value = source.get(column, "")
            current = clean(row.get(column))
            if value and (not current or (column == "IMO" and current == "NO_IMO_FOUND")):
                df.at[index, column] = value

        for column in [
            "IMO_source",
            "IMO_source_url",
            "GT_source",
            "GT_source_url",
            "Length_overall_source",
            "Length_overall_source_url",
            "Name_source",
        ]:
            value = source.get(column, "")
            current = clean(row.get(column))
            has_replaced_no_imo = (
                column.startswith("IMO_")
                and source.get("IMO")
                and clean(row.get("IMO")) == "NO_IMO_FOUND"
            )
            has_curated_imo_source = (
                column.startswith("IMO_")
                and source.get("IMO")
                and clean(df.at[index, "IMO"]) == clean(source.get("IMO"))
            )
            if value and (not current or has_replaced_no_imo or has_curated_imo_source):
                df.at[index, column] = value

        if not clean(df.at[index, "Name"]):
            fallback_name = clean(row.get("gfw_name")) or clean(row.get("vesselfinder_name"))
            if fallback_name:
                df.at[index, "Name"] = fallback_name
                df.at[index, "Name_source"] = "existing enriched metadata"

        if not clean(df.at[index, "IMO"]):
            fallback_imo = clean(row.get("gfw_imo")) or clean(row.get("gfw_registry_imo"))
            if fallback_imo:
                df.at[index, "IMO"] = fallback_imo
                df.at[index, "IMO_source"] = "GFW vessel identity API"

        if not clean(df.at[index, "GT"]):
            gt = clean(df.at[index, "Gross_tonnage"]) or clean(row.get("gfw_registry_tonnage_gt"))
            if gt:
                df.at[index, "GT"] = gt
                if not clean(df.at[index, "GT_source"]):
                    df.at[index, "GT_source"] = "GFW/external vessel metadata"

        if not clean(df.at[index, "DWT"]):
            dwt = clean(df.at[index, "Deadweight"]) or clean(row.get("gfw_registry_deadweight"))
            if dwt:
                df.at[index, "DWT"] = dwt
                if not clean(df.at[index, "DWT_source"]):
                    df.at[index, "DWT_source"] = "GFW/external vessel metadata"

        source_rows.append(
            {
                "scene": clean(row.get("scene")),
                "MMSI": mmsi,
                "Name": clean(df.at[index, "Name"]),
                "IMO": clean(df.at[index, "IMO"]),
                "Length_overall": clean(df.at[index, "Length_overall"]),
                "Name_source": clean(df.at[index, "Name_source"]),
                "IMO_source": clean(df.at[index, "IMO_source"]),
                "IMO_source_url": clean(df.at[index, "IMO_source_url"]),
                "Length_overall_source": clean(df.at[index, "Length_overall_source"]),
                "Length_overall_source_url": clean(df.at[index, "Length_overall_source_url"]),
            }
        )
    return df, pd.DataFrame(source_rows)


def build_passenger_source_report(df):
    rows = []
    for _, row in df.iterrows():
        if clean(row.get("category")) != "Passenger":
            continue
        rows.append(
            {
                "scene": clean(row.get("scene")),
                "MMSI": mmsi_text(row.get("MMSI")),
                "Name": clean(row.get("Name")),
                "IMO": clean(row.get("IMO")),
                "Length_overall": clean(row.get("Length_overall")),
                "Name_source": clean(row.get("Name_source")),
                "IMO_source": clean(row.get("IMO_source")),
                "IMO_source_url": clean(row.get("IMO_source_url")),
                "Length_overall_source": clean(row.get("Length_overall_source")),
                "Length_overall_source_url": clean(row.get("Length_overall_source_url")),
            }
        )
    return pd.DataFrame(rows)


def clear_unreliable_placeholders(df):
    for index, row in df.iterrows():
        if clean(row.get("category")) != "Passenger":
            continue

        if clean(row.get("IMO")) == "NO_IMO_FOUND":
            df.at[index, "IMO"] = ""
            df.at[index, "IMO_source"] = ""
            df.at[index, "IMO_source_url"] = ""

        if clean(row.get("Length_overall_source")).startswith(
            "GFW SAR detection length_m fallback"
        ):
            df.at[index, "Length_overall"] = ""
            df.at[index, "Length_overall_source"] = ""
            df.at[index, "Length_overall_source_url"] = ""

        if clean(row.get("Name_source")) == "Fallback from MMSI because no vessel name was found":
            df.at[index, "Name"] = ""
            df.at[index, "Name_source"] = ""

    return df


def write_metadata(df, dataset_root):
    metadata_dir = dataset_root / "metadata"
    for name in [
        "metadata_with_vv_vh_gfw_ais_identity.csv",
        "metadata_gfw_ais_identity.csv",
        "metadata.csv",
        "dataset_metadata.csv",
    ]:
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset_root", default=str(DATASET_ROOT))
    args = parser.parse_args()

    dataset_root = Path(args.dataset_root)
    metadata_path = dataset_root / "metadata" / "metadata_with_vv_vh_gfw_ais_identity.csv"
    if not metadata_path.exists():
        raise FileNotFoundError(metadata_path)

    backup_metadata_xml(dataset_root)
    df = pd.read_csv(metadata_path, dtype=str).fillna("")
    df = ensure_columns(
        df,
        [
            "Name_source",
            "Length_overall_source",
            "Length_overall_source_url",
            "GT_source_url",
        ],
    )
    df = fill_crop_bounds(df)
    df, _ = complete_passenger_fields(df)
    df = clear_unreliable_placeholders(df)
    source_report = build_passenger_source_report(df)
    write_metadata(df, dataset_root)

    report_path = (
        PROJECT_ROOT / "outputs" / "metrics" / "passenger_metadata_completion_sources.csv"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    source_report.to_csv(report_path, index=False)

    run_xml_builders(dataset_root)

    passenger = df[df["category"].astype(str).str.strip() == "Passenger"].copy()
    missing = {}
    for column in [
        "Name",
        "IMO",
        "Length_overall",
        "UpperLeft_x",
        "UpperLeft_y",
        "LowerRight_x",
        "LowerRight_y",
    ]:
        missing[column] = int(passenger[column].astype(str).str.strip().eq("").sum())

    print(f"Dataset: {dataset_root}")
    print(f"Passenger rows: {len(passenger)}")
    print("Passenger blank counts after completion:")
    for column, count in missing.items():
        print(f"{column}: {count}")
    print(f"Source report: {report_path}")


if __name__ == "__main__":
    main()
