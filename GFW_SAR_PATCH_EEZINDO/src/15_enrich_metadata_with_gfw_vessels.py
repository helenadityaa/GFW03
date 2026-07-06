import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests


GFW_SEARCH_URL = "https://gateway.api.globalfishingwatch.org/v3/vessels/search"
GFW_DATASET = "public-global-vessel-identity:latest"


STANDARD_OUTPUTS = {
    "metadata.csv": "metadata_gfw_ais_identity.csv",
    "metadata_with_vv_vh.csv": "metadata_with_vv_vh_gfw_ais_identity.csv",
}


GFW_COLUMNS = [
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
    "gfw_error",
]


def is_blank(value):
    if value is None:
        return True
    if pd.isna(value):
        return True
    text = str(value).strip()
    return text == "" or text.lower() == "nan"


def clean_text(value):
    if is_blank(value):
        return ""
    text = str(value).strip()
    if re.fullmatch(r"\d+\.0", text):
        return text[:-2]
    return text


def parse_scene_datetime(scene):
    text = clean_text(scene)
    match = re.search(r"_(\d{8}T\d{6})_", text)
    if not match:
        return None
    return datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(
        tzinfo=timezone.utc
    )


def parse_gfw_datetime(value):
    if is_blank(value):
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def period_contains(item, target_dt):
    if target_dt is None:
        return False
    start = parse_gfw_datetime(
        item.get("transmissionDateFrom")
        or item.get("dateFrom")
        or item.get("period", {}).get("dateFrom")
    )
    end = parse_gfw_datetime(
        item.get("transmissionDateTo")
        or item.get("dateTo")
        or item.get("period", {}).get("dateTo")
    )
    if start is not None and target_dt < start:
        return False
    if end is not None and target_dt > end:
        return False
    return start is not None or end is not None


def sortable_end_date(item):
    value = (
        item.get("transmissionDateTo")
        or item.get("dateTo")
        or item.get("period", {}).get("dateTo")
    )
    parsed = parse_gfw_datetime(value)
    return parsed or datetime.min.replace(tzinfo=timezone.utc)


def load_token(token_file):
    token = os.getenv("GFW_API_TOKEN", "").strip()
    if token:
        return token

    if token_file and Path(token_file).exists():
        text = Path(token_file).read_text(encoding="utf-8", errors="ignore")
        match = re.search(r"API_TOKEN\s*=\s*'([^']+)'", text)
        if match:
            return match.group(1)

    raise RuntimeError(
        "Token GFW tidak ditemukan. Set env GFW_API_TOKEN atau berikan --token_file."
    )


def valid_mmsi_values(metadata_paths):
    values = []
    seen = set()
    for path in metadata_paths:
        df = pd.read_csv(path, dtype=str)
        if "MMSI" not in df.columns:
            raise ValueError(f"Kolom MMSI tidak ada di {path}")
        for value in df["MMSI"].tolist():
            mmsi = clean_text(value)
            if not mmsi or mmsi in seen:
                continue
            seen.add(mmsi)
            values.append(mmsi)
    return values


def request_mmsi(session, token, mmsi, retries, retry_wait):
    params = {
        "query": mmsi,
        "datasets[0]": GFW_DATASET,
        "includes[0]": "MATCH_CRITERIA",
        "includes[1]": "OWNERSHIP",
        "includes[2]": "AUTHORIZATIONS",
    }
    headers = {"Authorization": f"Bearer {token}"}

    for attempt in range(1, retries + 1):
        try:
            response = session.get(
                GFW_SEARCH_URL, headers=headers, params=params, timeout=60
            )
            if response.status_code == 429 and attempt < retries:
                wait = int(response.headers.get("Retry-After", retry_wait))
                time.sleep(wait)
                continue
            if response.status_code >= 500 and attempt < retries:
                time.sleep(retry_wait)
                continue
            if response.ok:
                return response.json()
            return {
                "_lookup_error": f"HTTP {response.status_code}: {response.text[:500]}"
            }
        except requests.RequestException as exc:
            if attempt == retries:
                return {"_lookup_error": str(exc)}
            time.sleep(retry_wait)

    return {"_lookup_error": "unknown request failure"}


def load_or_query_raw(args, metadata_paths):
    raw_path = Path(args.output_raw_json)
    raw = {}
    if raw_path.exists() and not args.force:
        raw = json.loads(raw_path.read_text(encoding="utf-8"))

    mmsis = valid_mmsi_values(metadata_paths)
    missing = [mmsi for mmsi in mmsis if mmsi not in raw]
    if args.limit:
        missing = missing[: args.limit]

    if missing:
        token = load_token(args.token_file)
        session = requests.Session()
        for index, mmsi in enumerate(missing, start=1):
            raw[mmsi] = request_mmsi(
                session, token, mmsi, args.retries, args.retry_wait_seconds
            )
            if index % args.progress_every == 0 or index == len(missing):
                print(f"GFW lookup progress: {index}/{len(missing)}")
            if args.sleep_seconds:
                time.sleep(args.sleep_seconds)

        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        print("GFW raw cache sudah lengkap untuk input ini.")

    return raw


def entries_from_raw(raw_item):
    if not isinstance(raw_item, dict) or raw_item.get("_lookup_error"):
        return []
    return raw_item.get("entries") or []


def entry_exact_score(entry, mmsi):
    score = 0
    for info in entry.get("selfReportedInfo") or []:
        if clean_text(info.get("ssvid")) == mmsi:
            score += 10
            if info.get("latestVesselInfo"):
                score += 2
    for match in entry.get("matchCriteria") or []:
        for item in match.get("matches") or []:
            if clean_text(item.get("value")) == mmsi:
                score += 5
    return score


def select_entry(raw_item, mmsi, scene_dt):
    entries = entries_from_raw(raw_item)
    if not entries:
        return {}

    def score(entry):
        value = entry_exact_score(entry, mmsi)
        exact_self = [
            item
            for item in entry.get("selfReportedInfo") or []
            if clean_text(item.get("ssvid")) == mmsi
        ]
        if any(period_contains(item, scene_dt) for item in exact_self):
            value += 100000000
        if any(item.get("latestVesselInfo") for item in exact_self):
            value += 100000
        if exact_self:
            value += int(sortable_end_date(max(exact_self, key=sortable_end_date)).timestamp() // 86400)
        return value

    return max(entries, key=score)


def select_self_reported(entry, mmsi, scene_dt):
    exact = [
        item
        for item in entry.get("selfReportedInfo") or []
        if clean_text(item.get("ssvid")) == mmsi
    ]
    if not exact:
        return {}

    in_period = [item for item in exact if period_contains(item, scene_dt)]
    if in_period:
        return max(in_period, key=sortable_end_date)

    latest = [item for item in exact if item.get("latestVesselInfo")]
    if latest:
        return max(latest, key=sortable_end_date)

    return max(exact, key=sortable_end_date)


def pick_named_period(items, scene_year):
    if not items:
        return "", ""

    valid_items = []
    for item in items:
        name = clean_text(item.get("name"))
        if not name or name.upper() in {"NA", "N/A", "UNKNOWN"}:
            continue
        valid_items.append(item)

    if not valid_items:
        return "", ""

    def in_year(item):
        start = item.get("yearFrom")
        end = item.get("yearTo")
        if scene_year is None:
            return False
        if start is not None and scene_year < int(start):
            return False
        if end is not None and scene_year > int(end):
            return False
        return start is not None or end is not None

    candidates = [item for item in valid_items if in_year(item)]
    selected = max(
        candidates or valid_items,
        key=lambda item: (
            item.get("yearTo") or -1,
            item.get("yearFrom") or -1,
        ),
    )
    return clean_text(selected.get("name")), clean_text(selected.get("source"))


def select_combined(entry, vessel_id, scene_year):
    combined = entry.get("combinedSourcesInfo") or []
    if vessel_id:
        exact = [item for item in combined if clean_text(item.get("vesselId")) == vessel_id]
        if exact:
            combined = exact

    if not combined:
        return "", "", "", ""

    def has_year(item):
        for group in ("shiptypes", "geartypes"):
            for detail in item.get(group) or []:
                try:
                    start = detail.get("yearFrom")
                    end = detail.get("yearTo")
                    if scene_year is not None and start <= scene_year <= end:
                        return True
                except TypeError:
                    pass
        return False

    selected = next((item for item in combined if has_year(item)), combined[0])
    shiptype, shiptype_source = pick_named_period(selected.get("shiptypes"), scene_year)
    geartype, geartype_source = pick_named_period(selected.get("geartypes"), scene_year)
    return shiptype, shiptype_source, geartype, geartype_source


def select_registry(entry, mmsi, self_info, scene_dt):
    registry = entry.get("registryInfo") or []
    if not registry:
        return {}, ""

    exact_mmsi = [item for item in registry if clean_text(item.get("ssvid")) == mmsi]
    if exact_mmsi:
        in_period = [item for item in exact_mmsi if period_contains(item, scene_dt)]
        return (in_period or exact_mmsi)[0], "registry_ssvid_exact"

    self_imo = clean_text(self_info.get("imo"))
    if self_imo:
        same_imo = [
            item for item in registry if clean_text(item.get("imo")) == self_imo
        ]
        if same_imo:
            in_period = [item for item in same_imo if period_contains(item, scene_dt)]
            return (in_period or same_imo)[0], "registry_imo_match"

    return {}, ""


def row_gfw_summary(row, raw_item):
    mmsi = clean_text(row.get("MMSI"))
    scene_dt = parse_scene_datetime(row.get("scene"))
    scene_year = scene_dt.year if scene_dt is not None else None

    if not mmsi:
        return {"gfw_lookup_status": "skipped_blank_mmsi"}

    if not isinstance(raw_item, dict):
        return {"gfw_lookup_status": "failed", "gfw_error": "missing raw response"}

    if raw_item.get("_lookup_error"):
        return {
            "gfw_lookup_status": "failed",
            "gfw_error": raw_item.get("_lookup_error", ""),
        }

    entries = entries_from_raw(raw_item)
    if not entries:
        return {"gfw_lookup_status": "not_found", "gfw_total": raw_item.get("total", 0)}

    entry = select_entry(raw_item, mmsi, scene_dt)
    self_info = select_self_reported(entry, mmsi, scene_dt)
    if not self_info:
        return {
            "gfw_lookup_status": "no_exact_mmsi_match",
            "gfw_total": raw_item.get("total", len(entries)),
        }

    vessel_id = clean_text(self_info.get("id"))
    shiptype, shiptype_source, geartype, geartype_source = select_combined(
        entry, vessel_id, scene_year
    )
    registry, registry_match = select_registry(entry, mmsi, self_info, scene_dt)

    return {
        "gfw_lookup_status": "matched",
        "gfw_total": raw_item.get("total", len(entries)),
        "gfw_vessel_id": vessel_id,
        "gfw_ssvid": clean_text(self_info.get("ssvid")),
        "gfw_name": clean_text(self_info.get("shipname")),
        "gfw_flag": clean_text(self_info.get("flag")),
        "gfw_callsign": clean_text(self_info.get("callsign")),
        "gfw_imo": clean_text(self_info.get("imo")),
        "gfw_shiptype": shiptype,
        "gfw_shiptype_source": shiptype_source,
        "gfw_geartype": geartype,
        "gfw_geartype_source": geartype_source,
        "gfw_self_period_from": clean_text(self_info.get("transmissionDateFrom")),
        "gfw_self_period_to": clean_text(self_info.get("transmissionDateTo")),
        "gfw_registry_match": registry_match,
        "gfw_registry_ssvid": clean_text(registry.get("ssvid")),
        "gfw_registry_name": clean_text(registry.get("shipname")),
        "gfw_registry_flag": clean_text(registry.get("flag")),
        "gfw_registry_imo": clean_text(registry.get("imo")),
        "gfw_registry_length_m": clean_text(registry.get("lengthM")),
        "gfw_registry_width_m": clean_text(
            registry.get("widthM") or registry.get("breadthM")
        ),
        "gfw_registry_draught_m": clean_text(
            registry.get("draughtM") or registry.get("draftM")
        ),
        "gfw_registry_tonnage_gt": clean_text(registry.get("tonnageGt")),
        "gfw_registry_deadweight": clean_text(registry.get("deadweight")),
        "gfw_error": "",
    }


def fill_if_blank(row, target, value):
    if target in row.index and is_blank(row.get(target)) and not is_blank(value):
        row[target] = value


def enrich_metadata(metadata_path, output_path, raw):
    df = pd.read_csv(metadata_path, dtype=str).fillna("")
    summaries = []
    enriched_rows = []

    for _, row in df.iterrows():
        row = row.copy()
        mmsi = clean_text(row.get("MMSI"))
        summary = row_gfw_summary(row, raw.get(mmsi, {}))
        summaries.append(summary)

        fill_if_blank(row, "Name", summary.get("gfw_name"))
        fill_if_blank(row, "Ship_Type", summary.get("gfw_shiptype"))
        fill_if_blank(row, "Length_overall", summary.get("gfw_registry_length_m"))
        fill_if_blank(row, "Breadth_extreme", summary.get("gfw_registry_width_m"))
        fill_if_blank(row, "Draught", summary.get("gfw_registry_draught_m"))
        fill_if_blank(row, "Gross_tonnage", summary.get("gfw_registry_tonnage_gt"))
        fill_if_blank(row, "Deadweight", summary.get("gfw_registry_deadweight"))

        for column in GFW_COLUMNS:
            row[column] = summary.get(column, "")

        enriched_rows.append(row)

    out = pd.DataFrame(enriched_rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(output_path, index=False)

    status = pd.Series([item.get("gfw_lookup_status", "") for item in summaries])
    return out, status.value_counts(dropna=False).to_dict()


def lookup_rows(raw):
    rows = []
    for mmsi in sorted(raw.keys()):
        item = raw[mmsi]
        dummy_row = pd.Series({"MMSI": mmsi, "scene": ""})
        summary = row_gfw_summary(dummy_row, item)
        row = {"MMSI": mmsi}
        for column in GFW_COLUMNS:
            row[column] = summary.get(column, "")
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--metadata_dir",
        default=(
            "data/opensarship_like/"
            "FULL_FISHING_BUNKER_CARGO_MIXED_64_128_FINAL/metadata"
        ),
    )
    parser.add_argument(
        "--token_file",
        default="../ARSIP_TAMBAHAN_API_MAP_20260512/plotapi.py",
        help="Fallback token source. GFW_API_TOKEN env tetap diprioritaskan.",
    )
    parser.add_argument("--output_raw_json", default=None)
    parser.add_argument("--output_lookup_csv", default=None)
    parser.add_argument("--sleep_seconds", type=float, default=0.15)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry_wait_seconds", type=int, default=10)
    parser.add_argument("--progress_every", type=int, default=25)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    metadata_dir = Path(args.metadata_dir)
    args.token_file = str((Path.cwd() / args.token_file).resolve())
    args.output_raw_json = args.output_raw_json or str(
        metadata_dir / "gfw_vessel_identity_raw.json"
    )
    args.output_lookup_csv = args.output_lookup_csv or str(
        metadata_dir / "gfw_vessel_identity_lookup.csv"
    )

    inputs = [
        metadata_dir / name for name in STANDARD_OUTPUTS.keys() if (metadata_dir / name).exists()
    ]
    if not inputs:
        raise FileNotFoundError(f"Tidak menemukan metadata.csv di {metadata_dir}")

    raw = load_or_query_raw(args, inputs)

    lookup = lookup_rows(raw)
    lookup_path = Path(args.output_lookup_csv)
    lookup_path.parent.mkdir(parents=True, exist_ok=True)
    lookup.to_csv(lookup_path, index=False)
    print(f"Lookup CSV: {lookup_path}")
    print(f"Lookup rows: {len(lookup)}")
    print("Lookup status:")
    print(lookup["gfw_lookup_status"].value_counts(dropna=False).to_string())

    for input_path in inputs:
        output_name = STANDARD_OUTPUTS[input_path.name]
        output_path = metadata_dir / output_name
        out, counts = enrich_metadata(input_path, output_path, raw)
        print(f"Enriched metadata: {output_path}")
        print(f"Rows: {len(out)}")
        print(f"Status: {counts}")


if __name__ == "__main__":
    main()
