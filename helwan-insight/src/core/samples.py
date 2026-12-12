"""Built-in sample datasets so students can try every feature immediately."""
import numpy as np
import pandas as pd


def sample_dataset(name="students"):
    rng = np.random.default_rng(42)
    if name == "sales":
        n = 365
        dates = pd.date_range("2025-01-01", periods=n, freq="D")
        region = rng.choice(["North", "South", "East", "West"], n, p=[.3, .25, .25, .2])
        product = rng.choice(["Laptop", "Phone", "Tablet", "Watch"], n)
        units = rng.poisson(20, n) + (np.sin(np.arange(n) / 58) * 6).round().astype(int) + 5
        price = pd.Series(product).map({"Laptop": 900, "Phone": 600, "Tablet": 350, "Watch": 200}).values * rng.normal(1, .05, n)
        df = pd.DataFrame({"date": dates, "region": region, "product": product, "units": units,
                           "price": price.round(2)})
        df["revenue"] = (df["units"] * df["price"]).round(2)
        df.loc[rng.choice(n, 12, replace=False), "units"] = np.nan
        return df
    n = 240
    study = np.clip(rng.normal(5, 2, n), 0, 12).round(1)
    sleep = np.clip(rng.normal(7, 1.2, n), 3, 10).round(1)
    gender = rng.choice(["Male", "Female"], n)
    major = rng.choice(["Math", "Physics", "Biology", "Computer Science", "Chemistry"], n)
    score = np.clip(22 + 6 * study + 1.8 * sleep + rng.normal(0, 6, n), 0, 100).round(1)
    df = pd.DataFrame({
        "student_id": np.arange(1001, 1001 + n), "age": rng.integers(18, 26, n), "gender": gender, "major": major,
        "study_hours": study, "sleep_hours": sleep, "attendance_pct": np.clip(rng.normal(85, 10, n), 40, 100).round(0),
        "score": score})
    df["passed"] = np.where(df["score"] >= 60, "Yes", "No")
    df.loc[rng.choice(n, 14, replace=False), "score"] = np.nan
    df.loc[rng.choice(n, 10, replace=False), "sleep_hours"] = np.nan
    df.loc[rng.choice(n, 8, replace=False), "major"] = None
    df.loc[[5, 77, 140], "study_hours"] = [19.5, 21.0, 18.0]  # outliers
    df.loc[[10, 33], "major"] = [" Math ", "Physics  "]  # stray spaces
    df = pd.concat([df, df.iloc[[3, 9, 21, 60]]], ignore_index=True)  # duplicates
    return df
