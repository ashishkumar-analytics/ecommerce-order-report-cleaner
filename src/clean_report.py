#!/usr/bin/env python3
"""
Clean a marketplace order report into one fixed, pivot-ready table.

Usage:
    python3 clean_report.py <input_file> [--portal auto|amazon] [--out <folder>] [--tz Asia/Kolkata]

Writes:
    <name>_clean.xlsx  -> sheet "Orders" (Excel Table "tblOrders") + sheet "Summary"
    <name>_clean.csv   -> same Orders data, for Google Sheets / Power Query
Prints a short check summary (rows, orders, qty, amount by status).

Part of https://github.com/ashishkumar-analytics/ecommerce-order-report-cleaner

To add a portal: write a detect_<portal>(cols) and a map_<portal>(df, tz) function
returning a DataFrame with exactly FIXED_COLUMNS, then register it in PORTALS.
"""
import argparse
import os
import sys

import pandas as pd

# ---------------------------------------------------------------- fixed schema
FIXED_COLUMNS = [
    "Portal",          # Amazon / Flipkart / Myntra ...
    "Order_Date",      # local date (IST by default)
    "Order_Time",      # local time HH:MM:SS
    "Order_Month",     # YYYY-MM, for quick monthly pivots
    "Order_ID",
    "Order_Item_ID",
    "SKU",
    "Product_ID",      # ASIN / FSN / Style ID
    "Product_Name",
    "Qty",
    "Item_Amount",     # gross item value for the line (all units, incl. GST)
    "Shipping_Amount", # shipping + gift wrap charged to buyer
    "Discount",        # item promo + shipping promo (positive number)
    "Net_Amount",      # Item_Amount + Shipping_Amount - Discount
    "Status",          # normalised: Shipped / Pending / Cancelled / Delivered / Returned
    "Portal_Status",   # raw status from the portal, for audit
    "Fulfillment",     # FBA / Seller
    "Channel",         # Amazon.in / Non-Amazon (MCF) ...
    "Ship_State",
    "Ship_City",
    "Pincode",
]
NUMERIC = ["Qty", "Item_Amount", "Shipping_Amount", "Discount", "Net_Amount"]


def num(s):
    """Text -> number; blanks become 0. Discounts may come signed, so callers abs() them."""
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip(), errors="coerce").fillna(0)


def read_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str).fillna("")
    else:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            head = f.readline()
        sep = "\t" if head.count("\t") > head.count(",") else ","
        df = pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False,
                         encoding="utf-8-sig", encoding_errors="replace")
    df.columns = df.columns.str.strip()           # Amazon has "is-prime " with a trailing space
    return df


# ---------------------------------------------------------------- Amazon
AMAZON_SIGNATURE = {"amazon-order-id", "purchase-date", "order-status", "item-status", "sku", "asin"}


def detect_amazon(cols):
    return AMAZON_SIGNATURE.issubset(set(cols))


def amazon_status(order_status, item_status):
    o, i = order_status.strip().lower(), item_status.strip().lower()
    if o == "cancelled" or i == "cancelled":
        return "Cancelled"
    if i == "shipped":
        return "Shipped"
    if i in ("unshipped", "shipping", "pending") or o in ("pending", "shipping", "unshipped"):
        return "Pending"
    return item_status.strip().title() or order_status.strip().title() or "Unknown"


def map_amazon(df, tz):
    ts = pd.to_datetime(df["purchase-date"], utc=True, errors="coerce").dt.tz_convert(tz)
    out = pd.DataFrame({
        "Portal": "Amazon",
        "Order_Date": ts.dt.date,
        "Order_Time": ts.dt.strftime("%H:%M:%S"),
        "Order_Month": ts.dt.strftime("%Y-%m"),
        "Order_ID": df["amazon-order-id"].str.strip(),
        "Order_Item_ID": df["order-item-id"].str.strip().replace("0", ""),
        "SKU": df["sku"].str.strip(),
        "Product_ID": df["asin"].str.strip(),
        "Product_Name": df["product-name"].str.strip(),
        "Qty": num(df["quantity"]).astype(int),
        "Item_Amount": num(df["item-price"]),
        "Shipping_Amount": num(df["shipping-price"]) + num(df.get("gift-wrap-price", pd.Series("", index=df.index))),
        "Discount": num(df["item-promotion-discount"]).abs() + num(df["ship-promotion-discount"]).abs(),
    })
    out["Net_Amount"] = (out["Item_Amount"] + out["Shipping_Amount"] - out["Discount"]).round(2)
    out["Status"] = [amazon_status(o, i) for o, i in zip(df["order-status"], df["item-status"])]
    out["Portal_Status"] = df["order-status"].str.strip() + " / " + df["item-status"].str.strip()
    out["Fulfillment"] = df["fulfillment-channel"].str.strip().map({"Amazon": "FBA", "Merchant": "Seller"}).fillna(df["fulfillment-channel"])
    out["Channel"] = df["sales-channel"].str.strip().replace({"Non-Amazon": "Non-Amazon (MCF)"})
    out["Ship_State"] = df["ship-state"].str.strip().str.upper()
    out["Ship_City"] = df["ship-city"].str.strip().str.upper()
    out["Pincode"] = df["ship-postal-code"].str.strip()
    return out


PORTALS = {
    "amazon": (detect_amazon, map_amazon),
    # "flipkart": (detect_flipkart, map_flipkart),   # add next
}


# ---------------------------------------------------------------- output
def summary_table(clean):
    g = clean.groupby(["Channel", "Status"]).agg(
        Lines=("Order_ID", "size"),
        Orders=("Order_ID", "nunique"),
        Qty=("Qty", "sum"),
        Net_Amount=("Net_Amount", "sum"),
    ).reset_index()
    total = pd.DataFrame([{"Channel": "TOTAL", "Status": "", "Lines": g["Lines"].sum(),
                           "Orders": clean["Order_ID"].nunique(),
                           "Qty": g["Qty"].sum(), "Net_Amount": g["Net_Amount"].sum()}])
    return pd.concat([g, total], ignore_index=True)


def write_outputs(clean, summ, base, out_dir, portal, src_name):
    os.makedirs(out_dir, exist_ok=True)
    xlsx = os.path.join(out_dir, f"{base}_clean.xlsx")
    csv = os.path.join(out_dir, f"{base}_clean.csv")
    clean.to_csv(csv, index=False, encoding="utf-8-sig")

    with pd.ExcelWriter(xlsx, engine="xlsxwriter", datetime_format="dd-mmm-yyyy", date_format="dd-mmm-yyyy") as xw:
        wb = xw.book
        money = wb.add_format({"num_format": "#,##0.00"})
        intf = wb.add_format({"num_format": "#,##0"})
        datef = wb.add_format({"num_format": "dd-mmm-yyyy"})
        bold = wb.add_format({"bold": True})

        clean.to_excel(xw, sheet_name="Orders", index=False, startrow=1, header=False)
        ws = xw.sheets["Orders"]
        n, m = len(clean), len(clean.columns)
        ws.add_table(0, 0, max(n, 1), m - 1, {
            "name": "tblOrders", "style": "Table Style Medium 2",
            "columns": [{"header": c} for c in clean.columns]})
        widths = {"Order_Date": 12, "Order_Time": 10, "Order_Month": 10, "Order_ID": 21, "Order_Item_ID": 16,
                  "SKU": 28, "Product_ID": 12, "Product_Name": 40, "Status": 11, "Portal_Status": 22,
                  "Channel": 16, "Ship_State": 18, "Ship_City": 18}
        for j, c in enumerate(clean.columns):
            fmt = money if c in ("Item_Amount", "Shipping_Amount", "Discount", "Net_Amount") else \
                  intf if c == "Qty" else datef if c == "Order_Date" else None
            ws.set_column(j, j, widths.get(c, 11), fmt)
        ws.freeze_panes(1, 0)

        summ.to_excel(xw, sheet_name="Summary", index=False, startrow=3)
        ss = xw.sheets["Summary"]
        ss.write(0, 0, f"{portal.title()} order report - cleaned", bold)
        ss.write(1, 0, f"Source: {src_name} | Dates {clean['Order_Date'].min()} to {clean['Order_Date'].max()} (local time)")
        ss.set_column(0, 1, 18); ss.set_column(2, 4, 10, intf); ss.set_column(5, 5, 14, money)
    return xlsx, csv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--portal", default="auto")
    ap.add_argument("--out", default=".")
    ap.add_argument("--tz", default="Asia/Kolkata")
    a = ap.parse_args()

    raw = read_any(a.input)
    portal = a.portal.lower()
    if portal == "auto":
        portal = next((p for p, (det, _) in PORTALS.items() if det(raw.columns)), None)
        if not portal:
            sys.exit("UNKNOWN_PORTAL: headers did not match any known portal. Columns found:\n" + "\n".join(raw.columns))
    _, mapper = PORTALS[portal]

    clean = mapper(raw, a.tz)[FIXED_COLUMNS]
    clean = clean.sort_values(["Order_Date", "Order_Time", "Order_ID"]).reset_index(drop=True)
    summ = summary_table(clean)

    base = os.path.splitext(os.path.basename(a.input))[0]
    xlsx, csv = write_outputs(clean, summ, base, a.out, portal, os.path.basename(a.input))

    print(f"PORTAL={portal}  raw_rows={len(raw)}  clean_rows={len(clean)}  raw_cols={len(raw.columns)} -> {len(FIXED_COLUMNS)}")
    print(f"DATES {clean['Order_Date'].min()} .. {clean['Order_Date'].max()}  ({a.tz})")
    print(summ.to_string(index=False))
    print("XLSX", xlsx)
    print("CSV ", csv)


if __name__ == "__main__":
    main()
