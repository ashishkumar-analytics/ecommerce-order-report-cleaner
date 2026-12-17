# 🛒 E-commerce Order Report Cleaner

**Turns messy marketplace order reports into one clean, pivot-ready table.**

Marketplace order reports are hard to analyse as downloaded. Amazon's *All Orders* report has 36+ columns, timestamps in UTC, line totals mixed with blanks, cancelled lines with no price, and rows from other sales channels mixed in. Every portal also uses its own column names and status words, so each dashboard ends up with its own cleanup steps.

This tool reads the raw report, **detects the portal automatically**, and writes **21 fixed columns** that are the same for every marketplace. Pivots, Power BI and Google Sheets dashboards can connect once and keep working when new data is added.

Built from the reporting work I do for fashion brands selling on Amazon, Flipkart, Myntra and other Indian marketplaces.

---

## ✨ What it does

| Problem in the raw report | What the cleaner does |
|---|---|
| 36+ columns, most not needed for sales analysis | Keeps **21 fixed columns**, drops URLs, tax splits, flags and IDs |
| Purchase time is in **UTC** | Converts to **IST**, so a 1:30 AM order lands on the right day and month |
| Order status and item status disagree on split orders | Applies **line-level status rules**: Shipped / Pending / Cancelled |
| Discounts come as negative numbers | Stores discounts as **positive** values and calculates **Net Amount** |
| Multi-channel fulfilment (MCF) rows have no price and big quantities | Labels them **`Non-Amazon (MCF)`** so they can be filtered out of portal sales |
| Header `is-prime ` has a trailing space | Strips all headers |
| Different portals, different layouts | **Auto-detects** the portal from the header row |

Output: an **Excel file** (sheet `Orders` as Excel Table `tblOrders`, plus a `Summary` sheet) and a **CSV** for Google Sheets or Power Query.

---

## 📊 Before → After

**Before** (raw Amazon flat file, 36 columns, tab-separated):

```
amazon-order-id  merchant-order-id  order-item-id  purchase-date              last-updated-date  order-status  ...  is-iba  is-prime
409-5180853-...                     28766672604863 2026-11-01T06:03:00+00:00  ...                Shipped       ...  false  true
```

**After** (21 fixed columns):

| Portal | Order_Date | Order_Time | Order_ID | SKU | Qty | Item_Amount | Discount | Net_Amount | Status | Fulfillment | Channel | Ship_State |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Amazon | 2026-11-01 | 11:33:00 | 409-5180853-3036059 | DW-WTOP-PNK-S | 1 | 349.00 | 60.00 | 289.00 | Shipped | FBA | Amazon.in | PUNJAB |
| Amazon | 2026-11-01 | 15:40:00 | 406-2154126-5098412 | DW-TSH-BLK-L | 1 | 399.00 | 60.00 | 339.00 | Shipped | FBA | Amazon.in | MAHARASHTRA |

**Summary printed after each run** (sample data):

```
PORTAL=amazon  raw_rows=77  clean_rows=77  raw_cols=36 -> 21
DATES 2026-11-01 .. 2026-11-29  (Asia/Kolkata)
         Channel    Status  Lines  Orders  Qty  Net_Amount
       Amazon.in Cancelled      2       2    0         0.0
       Amazon.in   Pending     11      11   13      7487.0
       Amazon.in   Shipped     61      61   77     38853.0
Non-Amazon (MCF)   Shipped      3       3  104         0.0
           TOTAL               77      73  194     46340.0
```

The row check (`raw_rows = clean_rows`) confirms nothing was dropped.

---

## 🚀 Quick start

```bash
git clone https://github.com/ashishkumar-analytics/ecommerce-order-report-cleaner.git
cd ecommerce-order-report-cleaner
pip install -r requirements.txt

# clean the sample report
python src/clean_report.py sample_data/amazon_all_orders_sample.txt --out output
```

Use your own report the same way. It accepts `.txt` (tab-separated), `.csv` and `.xlsx`:

```bash
python src/clean_report.py "path/to/your_report.txt" --out output
```

Options: `--portal amazon` to skip auto-detection, `--tz Asia/Kolkata` to change the time zone.

---

## 🧱 Output schema (same for every portal)

| # | Column | Meaning |
|---|---|---|
| 1 | Portal | Amazon / Flipkart / Myntra … |
| 2 | Order_Date | Order date in local time (IST by default) |
| 3 | Order_Time | HH:MM:SS local time |
| 4 | Order_Month | YYYY-MM, for monthly pivots |
| 5 | Order_ID | Portal order ID |
| 6 | Order_Item_ID | Line ID, joins to settlement and returns reports |
| 7 | SKU | Seller SKU |
| 8 | Product_ID | ASIN / FSN / Style ID |
| 9 | Product_Name | Listing title |
| 10 | Qty | Units on the line |
| 11 | Item_Amount | Gross line value (all units, incl. GST) |
| 12 | Shipping_Amount | Shipping + gift wrap charged to the buyer |
| 13 | Discount | Item + shipping promotions (positive) |
| 14 | Net_Amount | Item_Amount + Shipping_Amount − Discount |
| 15 | Status | Shipped / Pending / Cancelled / Delivered / Returned |
| 16 | Portal_Status | Raw status text, for checking |
| 17 | Fulfillment | FBA / Seller |
| 18 | Channel | Amazon.in, Non-Amazon (MCF) … |
| 19 | Ship_State | Upper case |
| 20 | Ship_City | Upper case |
| 21 | Pincode | Delivery pincode |

### Amazon status rule (line level, item status wins)

1. Order status **or** item status is `Cancelled` → **Cancelled**
2. Item status is `Shipped` → **Shipped**
3. Item status `Unshipped` / `Shipping`, or order `Pending` → **Pending**

So a split order with one line shipped and one waiting counts the waiting line as **Pending**, not Shipped.

---

## 📈 Using the output

- **Excel:** Insert → PivotTable → `tblOrders`. Append next month's data to the same table and click Refresh.
- **Power BI / Power Query:** point the query at the CSV folder; the columns never change.
- **Useful pivots:** SKU × Status (Qty) · Order_Date × Status (Net_Amount) · Ship_State × Qty · Order_Month × Portal.
- Count orders with **Distinct Count of Order_ID** (tick *Add this data to the Data Model*).
- Filter out `Channel = Non-Amazon (MCF)` when reporting Amazon's own sales.

---

## 🗂️ Project structure

```
ecommerce-order-report-cleaner/
├── src/
│   └── clean_report.py          # detection, mapping, status rules, Excel/CSV output
├── sample_data/
│   ├── make_sample.py           # generates the fake sample report
│   └── amazon_all_orders_sample.txt
├── output/                      # cleaned sample output (xlsx + csv)
├── tests/
│   └── test_clean_report.py     # 13 tests: status rules, UTC→IST, no lost rows, MCF tagging
├── requirements.txt
└── README.md
```

Run the tests with `pytest -q`.

---

## 🧩 Adding a new portal

Each portal is one `detect_<portal>()` function (recognises the header row) and one `map_<portal>()` function (returns the 21 fixed columns), registered in `PORTALS`:

```python
PORTALS = {
    "amazon": (detect_amazon, map_amazon),
    # "flipkart": (detect_flipkart, map_flipkart),
}
```

When mapping a new portal, check whether its amount column is **per unit or per line** (compare a row with qty > 1) and whether discounts are signed.

## 🛣️ Roadmap

- [x] Amazon All Orders report
- [ ] Flipkart orders report
- [ ] Myntra orders report
- [ ] Meesho, Ajio, Blinkit
- [ ] Returns report matched to the original order date
- [ ] Load cleaned data into a SQL database for multi-portal analysis

---

## 🔒 Data note

All sample data is **synthetic**. The brand "DemoWear", order IDs, SKUs and prices are generated by `sample_data/make_sample.py`. No real company or customer data is included.

## 👤 Author

**Ashish Kumar**, Senior Data Analyst (e-commerce analytics)
[GitHub](https://github.com/ashishkumar-analytics) · [Email](mailto:ak8538376@gmail.com)
