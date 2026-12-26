"""Generates three synthetic demo datasets (deterministic). Replace with the real UCI / Kaggle files for the final demo.

  python generate_samples.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent
rng = np.random.default_rng(42)


def company_sales(n=6000):
    products = {"Laptop": ("Electronics", 55000), "Mobile": ("Electronics", 20000), "Tablet": ("Electronics", 30000),
                "Headphones": ("Accessories", 3500), "Monitor": ("Accessories", 12000), "Keyboard": ("Accessories", 1800),
                "Printer": ("Office", 9000)}
    regions = {"West": 1.35, "North": 1.0, "South": 0.9, "East": 0.75}
    dates = pd.to_datetime("2024-01-01") + pd.to_timedelta(rng.integers(0, 730, n), unit="D")
    prod = rng.choice(list(products), n, p=[.12, .24, .12, .18, .1, .14, .10])
    reg = rng.choice(list(regions), n, p=[.3, .27, .23, .2])
    qty = rng.integers(1, 6, n)
    base = np.array([products[p][1] for p in prod], float)
    price = base * rng.normal(1, 0.06, n)
    disc = np.round(rng.choice([0, 0.05, 0.1, 0.15, 0.2], n, p=[.4, .25, .2, .1, .05]), 2)
    sales = price * qty * (1 - disc) * np.array([regions[r] for r in reg])
    # planted decline: Tablet demand collapses from July 2025 (worst in the West region)
    late = dates >= pd.Timestamp("2025-07-01")
    drop = late & (prod == "Tablet") & (rng.random(n) < np.where(reg == "West", 0.9, 0.7))
    keep = ~drop
    df = pd.DataFrame({
        "order_id": np.arange(1001, 1001 + n), "order_date": dates.strftime("%Y-%m-%d"), "region": reg, "product": prod,
        "category": [products[p][0] for p in prod], "customer_segment": rng.choice(["Consumer", "Corporate", "Small Business"], n, p=[.55, .25, .2]),
        "quantity": qty, "unit_price": price.round(2), "discount": disc, "sales": sales.round(2),
    })
    df["profit"] = (df["sales"] * rng.normal(0.18, 0.05, n)).round(2)
    df = df[keep].reset_index(drop=True)
    # anomalies: a few suspicious very large orders
    idx = rng.choice(len(df), 14, replace=False)
    df.loc[idx, "sales"] = (df.loc[idx, "sales"] * rng.uniform(12, 25, 14)).round(2)
    df.loc[idx, "profit"] = (df.loc[idx, "profit"] * rng.uniform(-6, 12, 14)).round(2)
    # data quality problems
    df.loc[rng.choice(len(df), 90, replace=False), "discount"] = np.nan
    df.loc[rng.choice(len(df), 60, replace=False), "customer_segment"] = np.nan
    df = pd.concat([df, df.sample(25, random_state=1)], ignore_index=True)
    df.to_csv(OUT / "company_sales_sample.csv", index=False)


def online_retail(n=8000):
    items = [(f"{20000 + i}", d, p) for i, (d, p) in enumerate(zip(
        ["WHITE HANGING HEART T-LIGHT HOLDER", "REGENCY CAKESTAND 3 TIER", "JUMBO BAG RED RETROSPOT", "PARTY BUNTING",
         "LUNCH BAG BLACK SKULL", "ASSORTED COLOUR BIRD ORNAMENT", "PACK OF 72 RETROSPOT CAKE CASES", "POPCORN HOLDER",
         "SET OF 3 CAKE TINS PANTRY DESIGN", "NATURAL SLATE HEART CHALKBOARD"],
        [2.55, 12.75, 2.08, 4.95, 1.65, 1.69, 0.55, 0.85, 4.95, 3.75]))]
    inv_dates = pd.to_datetime("2010-12-01") + pd.to_timedelta(rng.integers(0, 365 * 24 * 60, n), unit="m")
    pick = rng.integers(0, len(items), n)
    qty = rng.integers(1, 25, n)
    countries = rng.choice(["United Kingdom", "Germany", "France", "EIRE", "Spain", "Netherlands"], n, p=[.82, .05, .05, .03, .03, .02])
    df = pd.DataFrame({
        "InvoiceNo": [str(536365 + i // 3) for i in range(n)], "StockCode": [items[i][0] for i in pick],
        "Description": [items[i][1] for i in pick], "Quantity": qty, "InvoiceDate": inv_dates.strftime("%m/%d/%Y %H:%M"),
        "UnitPrice": [items[i][2] for i in pick], "CustomerID": rng.integers(12346, 12346 + 600, n).astype(float),
        "Country": countries,
    })
    df.loc[rng.choice(n, int(n * 0.2), replace=False), "CustomerID"] = np.nan
    ret = rng.choice(n, 120, replace=False)
    df.loc[ret, "Quantity"] = -df.loc[ret, "Quantity"]
    big = rng.choice(n, 10, replace=False)
    df.loc[big, "Quantity"] = rng.integers(2000, 9000, 10)
    df.loc[rng.choice(n, 30, replace=False), "UnitPrice"] = rng.uniform(150, 900, 30).round(2)
    df.to_csv(OUT / "online_retail_sample.csv", index=False, encoding="latin-1")


def telco_churn(n=3000):
    contract = rng.choice(["Month-to-month", "One year", "Two year"], n, p=[.55, .22, .23])
    tenure = np.where(contract == "Month-to-month", rng.integers(1, 40, n), rng.integers(10, 72, n))
    internet = rng.choice(["DSL", "Fiber optic", "No"], n, p=[.35, .45, .2])
    tech = np.where(internet == "No", "No internet service", rng.choice(["Yes", "No"], n, p=[.4, .6]))
    monthly = np.where(internet == "Fiber optic", rng.normal(85, 12, n), np.where(internet == "DSL", rng.normal(55, 10, n), rng.normal(22, 4, n))).round(2)
    complaints = rng.poisson(np.where(contract == "Month-to-month", 1.2, 0.4))
    pay = rng.choice(["Electronic check", "Mailed check", "Bank transfer", "Credit card"], n, p=[.34, .22, .22, .22])
    logit = (-1.0 + 1.1 * (contract == "Month-to-month") - 0.03 * tenure + 0.015 * (monthly - 60)
             + 0.35 * complaints + 0.5 * (tech == "No") + 0.3 * (pay == "Electronic check"))
    churn = rng.random(n) < 1 / (1 + np.exp(-logit))
    total = (tenure * monthly).round(2).astype(object)
    df = pd.DataFrame({
        "customerID": [f"{i:04d}-{''.join(rng.choice(list('ABCDEFGHJK'), 5))}" for i in range(n)],
        "gender": rng.choice(["Male", "Female"], n), "SeniorCitizen": rng.choice([0, 1], n, p=[.84, .16]),
        "Partner": rng.choice(["Yes", "No"], n), "tenure": tenure, "Contract": contract, "InternetService": internet,
        "TechSupport": tech, "PaymentMethod": pay, "MonthlyCharges": monthly, "TotalCharges": total,
        "SupportComplaints": complaints, "Churn": np.where(churn, "Yes", "No"),
    })
    df.loc[rng.choice(n, 11, replace=False), "TotalCharges"] = " "  # same quirk as the real Kaggle file
    df.to_csv(OUT / "telco_churn_sample.csv", index=False)


if __name__ == "__main__":
    company_sales(); online_retail(); telco_churn()
    print("Sample datasets written to", OUT)
