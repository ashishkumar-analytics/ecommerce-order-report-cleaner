"""Tests for the Amazon order-report cleaner. Run with:  pytest -q"""
import os
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from clean_report import FIXED_COLUMNS, amazon_status, detect_amazon, map_amazon, read_any  # noqa: E402

SAMPLE = os.path.join(ROOT, "sample_data", "amazon_all_orders_sample.txt")


@pytest.fixture(scope="module")
def raw():
    return read_any(SAMPLE)


@pytest.fixture(scope="module")
def clean(raw):
    return map_amazon(raw, "Asia/Kolkata")[FIXED_COLUMNS]


def test_detects_amazon(raw):
    assert detect_amazon(raw.columns)


def test_trailing_space_header_is_stripped(raw):
    assert "is-prime" in raw.columns


def test_no_rows_lost(raw, clean):
    assert len(raw) == len(clean)


def test_fixed_columns_in_order(clean):
    assert list(clean.columns) == FIXED_COLUMNS


@pytest.mark.parametrize("order_status,item_status,expected", [
    ("Shipped", "Shipped", "Shipped"),
    ("Shipped", "Unshipped", "Pending"),    # split order, this line still waiting
    ("Shipped", "Cancelled", "Cancelled"),  # one line of a shipped order cancelled
    ("Pending", "Unshipped", "Pending"),
    ("Cancelled", "Cancelled", "Cancelled"),
])
def test_status_rules(order_status, item_status, expected):
    assert amazon_status(order_status, item_status) == expected


def test_utc_converted_to_ist():
    df = pd.DataFrame([{
        "amazon-order-id": "401-0000000-0000000", "order-item-id": "1", "purchase-date": "2026-11-30T20:00:00+00:00",
        "order-status": "Shipped", "item-status": "Shipped", "fulfillment-channel": "Amazon",
        "sales-channel": "Amazon.in", "product-name": "Test", "sku": "T-1", "asin": "B0TEST",
        "quantity": "1", "item-price": "100", "shipping-price": "", "item-promotion-discount": "",
        "ship-promotion-discount": "", "ship-state": "Punjab", "ship-city": "Ludhiana", "ship-postal-code": "141001",
    }])
    out = map_amazon(df, "Asia/Kolkata")
    # 20:00 UTC on 30 Nov is 01:30 IST on 1 Dec - the order belongs to December
    assert str(out.loc[0, "Order_Date"]) == "2026-12-01"
    assert out.loc[0, "Order_Month"] == "2026-12"


def test_net_amount(clean):
    expected = (clean["Item_Amount"] + clean["Shipping_Amount"] - clean["Discount"]).round(2)
    assert (clean["Net_Amount"] == expected).all()


def test_discount_is_positive(clean):
    assert (clean["Discount"] >= 0).all()


def test_mcf_rows_are_labelled(clean):
    mcf = clean[clean["Order_ID"].str.startswith("S02")]
    assert len(mcf) > 0
    assert (mcf["Channel"] == "Non-Amazon (MCF)").all()
    assert (mcf["Order_Item_ID"] == "").all()
