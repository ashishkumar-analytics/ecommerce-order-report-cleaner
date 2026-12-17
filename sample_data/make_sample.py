"""
Generate a fake Amazon "All Orders" flat file for testing the cleaner.

Every value here is made up: order IDs, SKUs, the brand "DemoWear", prices and
addresses. The column layout and the quirks (UTC timestamps, cancelled lines
with blank price, multi-channel fulfilment rows, a trailing space in the last
header) copy what real Amazon reports look like.

Run:  python sample_data/make_sample.py
"""
import csv
import os
import random
from datetime import datetime, timedelta, timezone

random.seed(42)

COLUMNS = [
    "amazon-order-id", "merchant-order-id", "order-item-id", "purchase-date", "last-updated-date",
    "order-status", "fulfillment-channel", "sales-channel", "order-channel", "url",
    "ship-service-level", "product-name", "sku", "asin", "item-status", "quantity",
    "currency", "item-price", "item-tax", "shipping-price", "shipping-tax",
    "gift-wrap-price", "gift-wrap-tax", "item-promotion-discount",
    "ship-promotion-discount", "ship-city", "ship-state", "ship-postal-code",
    "ship-country", "promotion-ids", "is-business-order", "purchase-order-number",
    "price-designation", "fulfilled-by", "is-iba", "is-prime ",  # trailing space, as in real files
]

PRODUCTS = [
    ("DW-TSH-BLK-M", "B0DEMO0001", "DemoWear Men's Cotton T-Shirt Black", 399),
    ("DW-TSH-BLK-L", "B0DEMO0002", "DemoWear Men's Cotton T-Shirt Black", 399),
    ("DW-TSH-WHT-M", "B0DEMO0003", "DemoWear Men's Cotton T-Shirt White", 399),
    ("DW-TRK-NVY-L", "B0DEMO0004", "DemoWear Men's Track Pants Navy", 699),
    ("DW-TRK-GRY-XL", "B0DEMO0005", "DemoWear Men's Track Pants Grey", 699),
    ("DW-SHT-BLK-M", "B0DEMO0006", "DemoWear Men's Running Shorts Black", 449),
    ("DW-WTOP-PNK-S", "B0DEMO0007", "DemoWear Women's Tank Top Pink", 349),
    ("DW-CMB2-TSH-M", "B0DEMO0008", "DemoWear Men's T-Shirt Pack of 2", 749),
]
PLACES = [
    ("BENGALURU", "KARNATAKA", "560001"), ("MUMBAI", "MAHARASHTRA", "400001"),
    ("NEW DELHI", "DELHI", "110001"), ("LUDHIANA", "PUNJAB", "141001"),
    ("PUNE", "MAHARASHTRA", "411001"), ("JAIPUR", "RAJASTHAN", "302001"),
    ("HYDERABAD", "TELANGANA", "500001"), ("KOLKATA", "WEST BENGAL", "700001"),
]


def order_id(prefix="40"):
    return f"{prefix}{random.randint(1, 9)}-{random.randint(1000000, 9999999)}-{random.randint(1000000, 9999999)}"


def row(oid, when, order_status, item_status, fulfil, channel, product, qty, place, promo=0, ship=0):
    sku, asin, name, price = product
    cancelled = item_status == "Cancelled"
    mcf = channel == "Non-Amazon"
    line_price = "" if (cancelled or mcf) else f"{price * qty:.2f}"
    return {
        "amazon-order-id": oid, "merchant-order-id": "",
        "order-item-id": "0" if mcf else str(random.randint(10**13, 10**14 - 1)),
        "purchase-date": when.strftime("%Y-%m-%dT%H:%M:%S+00:00"),
        "last-updated-date": (when + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S+00:00"),
        "order-status": order_status, "fulfillment-channel": fulfil, "sales-channel": channel,
        "order-channel": "", "url": "", "ship-service-level": "Expedited",
        "product-name": name, "sku": sku, "asin": asin, "item-status": item_status,
        "quantity": "0" if cancelled else str(qty), "currency": "" if (cancelled or mcf) else "INR",
        "item-price": line_price, "item-tax": "", "shipping-price": f"{ship:.2f}" if ship else "",
        "shipping-tax": "", "gift-wrap-price": "", "gift-wrap-tax": "",
        "item-promotion-discount": f"-{promo:.2f}" if promo else "", "ship-promotion-discount": "",
        "ship-city": place[0].title(), "ship-state": place[1].title(), "ship-postal-code": place[2],
        "ship-country": "IN", "promotion-ids": "", "is-business-order": "false",
        "purchase-order-number": "", "price-designation": "", "fulfilled-by": "",
        "is-iba": "false", "is-prime ": "true" if fulfil == "Amazon" else "false",
    }


def main():
    rows = []
    start = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
    for _ in range(70):
        when = start + timedelta(minutes=random.randint(0, 29 * 24 * 60))
        fulfil = random.choice(["Amazon", "Amazon", "Merchant"])
        product = random.choice(PRODUCTS)
        place = random.choice(PLACES)
        qty = random.choice([1, 1, 1, 2])
        promo = random.choice([0, 0, 0, 40, 60])
        r = random.random()
        if r < 0.70:
            rows.append(row(order_id(), when, "Shipped", "Shipped", fulfil, "Amazon.in", product, qty, place, promo))
        elif r < 0.82:
            rows.append(row(order_id(), when, "Pending", "Unshipped", fulfil, "Amazon.in", product, qty, place))
        elif r < 0.92:
            rows.append(row(order_id(), when, "Cancelled", "Cancelled", fulfil, "Amazon.in", product, qty, place))
        else:  # split order: one line shipped, one line still waiting
            oid = order_id()
            rows.append(row(oid, when, "Shipped", "Shipped", fulfil, "Amazon.in", product, 1, place))
            rows.append(row(oid, when, "Shipped", "Unshipped", fulfil, "Amazon.in", random.choice(PRODUCTS), 1, place))

    # Multi-channel fulfilment: another channel's orders shipped from FBA stock (no price)
    for _ in range(3):
        when = start + timedelta(minutes=random.randint(0, 29 * 24 * 60))
        r = row(order_id("S02"), when, "Shipped", "Shipped", "Amazon", "Non-Amazon",
                random.choice(PRODUCTS), random.choice([12, 24, 40]), random.choice(PLACES))
        r["purchase-date"] = when.strftime("%Y-%m-%dT%H:%M:%S+00:00")
        rows.append(r)

    random.shuffle(rows)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "amazon_all_orders_sample.txt")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {path}")


if __name__ == "__main__":
    main()
