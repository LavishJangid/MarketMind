from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail import prepare_retail_transactions


def _source() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "InvoiceNo": ["536365", "536366"],
            "StockCode": ["85123A", "71053"],
            "Description": ["WHITE HANGING HEART T-LIGHT HOLDER", "WHITE METAL LANTERN"],
            "Quantity": [6, 6],
            "InvoiceDate": ["01/12/2010 08:26", "01/12/2010 08:28"],
            "UnitPrice": [2.55, 3.39],
            "CustomerID": [17850.0, None],
            "Country": ["United Kingdom", "France"],
        }
    )


def test_prepare_retail_transactions_normalizes_and_orders_output() -> None:
    result = prepare_retail_transactions(_source())

    assert list(result.columns) == [
        "invoice_no",
        "stock_code",
        "description",
        "quantity",
        "invoice_date",
        "unit_price",
        "customer_id",
        "country",
    ]
    assert result["invoice_no"].tolist() == ["536365", "536366"]
    assert result["quantity"].tolist() == [6, 6]
    assert result["unit_price"].tolist() == [2.55, 3.39]
    assert result["invoice_date"].iloc[0] == pd.Timestamp("2010-12-01 08:26")
    assert pd.isna(result["customer_id"].iloc[1])


def test_prepare_retail_transactions_accepts_normalized_headers() -> None:
    dataframe = pd.DataFrame(
        {
            " invoice no ": ["100"],
            "stock-code": ["ABC"],
            "quantity": [1],
            "invoice date": ["01/12/2010"],
            "unit price": [2.0],
        }
    )

    result = prepare_retail_transactions(dataframe)

    assert result.loc[0, "invoice_no"] == "100"
    assert pd.isna(result.loc[0, "customer_id"])
    assert pd.isna(result.loc[0, "description"])
    assert pd.isna(result.loc[0, "country"])


@pytest.mark.parametrize(
    "dataframe",
    [
        {"InvoiceNo": ["1"]},
        pd.DataFrame(
            [[1, 2, 3, 4, 5]],
            columns=["InvoiceNo", "invoice-no", "Quantity", "InvoiceDate", "UnitPrice"],
        ),
        pd.DataFrame(
            [[1, 2, 3, 4, 5]],
            columns=["InvoiceNo", "StockCode", "Quantity", "InvoiceDate", ""],
        ),
    ],
    ids=["missing-required-fields", "duplicate-normalized-fields", "blank-header"],
)
def test_prepare_retail_transactions_rejects_invalid_schema(
    dataframe: object,
) -> None:
    with pytest.raises(DataContractError):
        prepare_retail_transactions(dataframe)  # type: ignore[arg-type]


def test_prepare_retail_transactions_drops_invalid_and_cancelled_rows() -> None:
    dataframe = pd.DataFrame(
        {
            "InvoiceNo": ["C1", "C2", "3", "4", "5", "6", "7", None],
            "StockCode": ["A"] * 8,
            "Quantity": [1, -1, 0, 1, 1, "bad", 1, 1],
            "InvoiceDate": [
                "01/12/2010",
                "01/12/2010",
                "01/12/2010",
                "not-a-date",
                "01/12/2010",
                "01/12/2010",
                "01/12/2010",
                "01/12/2010",
            ],
            "UnitPrice": [1, 1, 1, 1, 0, 1, "bad", 1],
        }
    )

    result = prepare_retail_transactions(dataframe)

    assert result.empty
    assert list(result.columns) == [
        "invoice_no",
        "stock_code",
        "description",
        "quantity",
        "invoice_date",
        "unit_price",
        "customer_id",
        "country",
    ]


def test_prepare_retail_transactions_keeps_valid_rows_and_missing_customer_ids() -> None:
    dataframe = _source()
    dataframe["CustomerID"] = dataframe["CustomerID"].astype("object")
    dataframe.loc[1, "CustomerID"] = "not-an-id"

    result = prepare_retail_transactions(dataframe)

    assert len(result) == 2
    assert pd.isna(result.loc[1, "customer_id"])


def test_prepare_retail_transactions_preserves_input_and_row_order() -> None:
    dataframe = _source()
    dataframe.index = [10, 20]
    original = dataframe.copy(deep=True)

    first = prepare_retail_transactions(dataframe)
    second = prepare_retail_transactions(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
    assert first["invoice_no"].tolist() == ["536365", "536366"]
    assert first.index.tolist() == [0, 1]


def test_prepare_retail_transactions_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        prepare_retail_transactions([{"InvoiceNo": "1"}])  # type: ignore[arg-type]


def test_prepare_retail_transactions_keeps_integral_customer_ids_only() -> None:
    dataframe = _source()
    dataframe.loc[0, "CustomerID"] = 17850.5

    result = prepare_retail_transactions(dataframe)

    assert pd.isna(result.loc[0, "customer_id"])
