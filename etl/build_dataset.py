"""
Turns the PhonePe Pulse JSON dump into a few flat CSVs that Power BI can load.

Usage:
    git clone --depth 1 https://github.com/PhonePe/pulse.git
    python etl/build_dataset.py --pulse ./pulse/data --out ./data/processed

What comes out (all quarterly, Q1 2018 to the latest quarter in the dump):
    dim_state.csv             36 states / UTs with region and type
    dim_district.csv          one row per (state, district)
    fact_district_quarter.csv transactions, value, registered users and merchants per district
    fact_state_category.csv   transaction count per state per category (P2P / Retail / Utility)
"""
import argparse
import json
from pathlib import Path

import pandas as pd

# short codes + zonal council regions (A&N and Lakshadweep sit with the Southern council)
STATES = {
    "andaman & nicobar islands": ("AN", "Southern", "UT"),
    "andhra pradesh": ("AP", "Southern", "State"),
    "arunachal pradesh": ("AR", "North-Eastern", "State"),
    "assam": ("AS", "North-Eastern", "State"),
    "bihar": ("BR", "Eastern", "State"),
    "chandigarh": ("CH", "Northern", "UT"),
    "chhattisgarh": ("CG", "Central", "State"),
    "dadra & nagar haveli & daman & diu": ("DH", "Western", "UT"),
    "delhi": ("DL", "Northern", "UT"),
    "goa": ("GA", "Western", "State"),
    "gujarat": ("GJ", "Western", "State"),
    "haryana": ("HR", "Northern", "State"),
    "himachal pradesh": ("HP", "Northern", "State"),
    "jammu & kashmir": ("JK", "Northern", "UT"),
    "jharkhand": ("JH", "Eastern", "State"),
    "karnataka": ("KA", "Southern", "State"),
    "kerala": ("KL", "Southern", "State"),
    "ladakh": ("LA", "Northern", "UT"),
    "lakshadweep": ("LD", "Southern", "UT"),
    "madhya pradesh": ("MP", "Central", "State"),
    "maharashtra": ("MH", "Western", "State"),
    "manipur": ("MN", "North-Eastern", "State"),
    "meghalaya": ("ML", "North-Eastern", "State"),
    "mizoram": ("MZ", "North-Eastern", "State"),
    "nagaland": ("NL", "North-Eastern", "State"),
    "odisha": ("OD", "Eastern", "State"),
    "puducherry": ("PY", "Southern", "UT"),
    "punjab": ("PB", "Northern", "State"),
    "rajasthan": ("RJ", "Northern", "State"),
    "sikkim": ("SK", "North-Eastern", "State"),
    "tamil nadu": ("TN", "Southern", "State"),
    "telangana": ("TS", "Southern", "State"),
    "tripura": ("TR", "North-Eastern", "State"),
    "uttar pradesh": ("UP", "Central", "State"),
    "uttarakhand": ("UK", "Central", "State"),
    "west bengal": ("WB", "Eastern", "State"),
}


def nice(name):
    """'north and middle andaman' -> 'North and Middle Andaman'"""
    small = {"&", "and", "of"}
    acronyms = {"ntr": "NTR", "ysr": "YSR", "sas": "SAS"}
    out = []
    for i, w in enumerate(name.split()):
        if w in acronyms:
            out.append(acronyms[w])
        elif w in small and i > 0:
            out.append(w)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def quarter_files(folder):
    # folder/<year>/<quarter>.json
    for f in sorted(folder.glob("*/*.json")):
        yield int(f.parent.name), int(f.stem), json.loads(f.read_text(encoding="utf-8"))


def state_folders(root):
    for d in sorted(root.iterdir()):
        name = d.name.replace("-", " ")
        if name not in STATES:
            raise ValueError(f"unknown state folder: {d.name}")
        yield name, d


def load_district_transactions(pulse):
    rows = []
    for state, folder in state_folders(pulse / "map/transaction/hover/country/india/state"):
        for year, q, js in quarter_files(folder):
            for item in js["data"]["hoverDataList"]:
                (m,) = item["metric"]  # always a single TOTAL entry
                rows.append((state, item["name"], year, q, m["count"], m["amount"]))
    return pd.DataFrame(rows, columns=["state", "district", "year", "quarter", "txn_count", "txn_value_inr"])


def load_district_registrations(pulse, kind, col):
    rows = []
    for state, folder in state_folders(pulse / f"map/{kind}/hover/country/india/state"):
        for year, q, js in quarter_files(folder):
            for district, v in js["data"]["hoverData"].items():
                rows.append((state, district, year, q, v["registeredCount"]))
    return pd.DataFrame(rows, columns=["state", "district", "year", "quarter", col])


def load_state_categories(pulse):
    rows = []
    for state, folder in state_folders(pulse / "aggregated/transaction/country/india/state"):
        for year, q, js in quarter_files(folder):
            for cat in js["data"]["transactionData"]:
                (pi,) = cat["paymentInstruments"]
                rows.append((state, cat["name"], year, q, pi["count"]))
    return pd.DataFrame(rows, columns=["state", "category", "year", "quarter", "txn_count"])


def load_state_totals(pulse):
    rows = []
    for year, q, js in quarter_files(pulse / "map/transaction/hover/country/india"):
        for item in js["data"]["hoverDataList"]:
            (m,) = item["metric"]
            rows.append((item["name"], year, q, m["count"], m["amount"]))
    return pd.DataFrame(rows, columns=["state", "year", "quarter", "txn_count", "txn_value_inr"])


def quarter_start(df):
    return pd.to_datetime(dict(year=df["year"], month=(df["quarter"] - 1) * 3 + 1, day=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pulse", required=True, help="path to the 'data' folder of the pulse repo")
    ap.add_argument("--out", default="data/processed")
    args = ap.parse_args()
    pulse, out = Path(args.pulse), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    txn = load_district_transactions(pulse)
    users = load_district_registrations(pulse, "user", "registered_users")
    merchants = load_district_registrations(pulse, "merchant", "registered_merchants")
    cats = load_state_categories(pulse)
    states = load_state_totals(pulse)

    keys = ["state", "district", "year", "quarter"]
    for name, df in [("txn", txn), ("users", users), ("merchants", merchants)]:
        assert not df.duplicated(keys).any(), f"duplicate rows in {name}"

    # ---- sanity checks: districts should add up to the state files, categories too
    by_state = txn.groupby(["state", "year", "quarter"])[["txn_count", "txn_value_inr"]].sum()
    chk = states.set_index(["state", "year", "quarter"]).join(by_state, rsuffix="_districts", how="outer")
    assert chk.isna().sum().sum() == 0
    assert (chk.txn_count == chk.txn_count_districts).all()
    assert ((chk.txn_value_inr - chk.txn_value_inr_districts).abs() < 1).all()

    cat_tot = cats.groupby(["state", "year", "quarter"]).txn_count.sum()
    assert (chk.txn_count == cat_tot.reindex(chk.index)).all(), "category split doesn't add up"
    print("checks passed: district totals and category totals match the state files")

    # ---- fact table at district x quarter
    fact = txn.merge(users, on=keys, how="outer").merge(merchants, on=keys, how="left")
    print(f"district-quarters with users but no transaction row: {fact.txn_count.isna().sum()}")
    print(f"district-quarters with no merchant figure: {fact.registered_merchants.isna().sum()}")

    dim_state = pd.DataFrame(
        [(code, nice(s), region, kind) for s, (code, region, kind) in STATES.items()],
        columns=["state_code", "state_name", "region", "state_type"],
    ).sort_values("state_name")

    fact["state_code"] = fact.state.map(lambda s: STATES[s][0])
    fact["district_name"] = fact.district.str.replace(r" district$", "", regex=True).map(nice)
    fact["district_key"] = fact.state_code + "|" + fact.district_name
    fact["quarter_start"] = quarter_start(fact).dt.date

    # a few names repeat across states (Bilaspur, Hamirpur, Pratapgarh), so charts use a label with the state code
    fact["district_label"] = fact.district_name + " (" + fact.state_code + ")"
    dim_district = (
        fact.groupby(["district_key", "district_name", "district_label", "state_code"], as_index=False)
        .agg(first_quarter=("quarter_start", "min"), last_quarter=("quarter_start", "max"))
        .sort_values("district_key")
    )

    fact_out = fact[[
        "district_key", "state_code", "quarter_start", "txn_count", "txn_value_inr",
        "registered_users", "registered_merchants",
    ]].sort_values(["quarter_start", "district_key"])
    fact_out["txn_value_inr"] = fact_out.txn_value_inr.round(2)
    for c in ["txn_count", "registered_users", "registered_merchants"]:
        fact_out[c] = fact_out[c].astype("Int64")

    cats["state_code"] = cats.state.map(lambda s: STATES[s][0])
    cats["quarter_start"] = quarter_start(cats).dt.date
    cat_out = cats[["state_code", "quarter_start", "category", "txn_count"]].sort_values(
        ["quarter_start", "state_code", "category"])

    dim_state.to_csv(out / "dim_state.csv", index=False)
    dim_district.to_csv(out / "dim_district.csv", index=False)
    fact_out.to_csv(out / "fact_district_quarter.csv", index=False)
    cat_out.to_csv(out / "fact_state_category.csv", index=False)

    print(f"states {len(dim_state)}, districts {len(dim_district)}, "
          f"district rows {len(fact_out)}, category rows {len(cat_out)}")
    print(f"quarters covered: {fact_out.quarter_start.min()} to {fact_out.quarter_start.max()}")


if __name__ == "__main__":
    main()
