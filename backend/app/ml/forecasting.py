"""Time-series forecasting: chronological backtest of Naive / Seasonal-Naive / Holt-Winters / SARIMA / lag-GBM."""
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

SEASON = {"D": 7, "W": 52, "MS": 12}


def infer_freq(idx: pd.DatetimeIndex) -> str:
    if len(idx) < 3:
        return "D"
    med = pd.Series(idx.sort_values()).diff().dt.days.median()
    return "D" if med <= 1.5 else ("W" if med <= 8 else "MS")


def prepare_series(df: pd.DataFrame, date_col: str, target: str, freq: str | None = None, agg: str = "sum"):
    s = df[[date_col, target]].dropna()
    if s.empty:
        raise ValueError("No valid (date, value) pairs found")
    freq = freq or ("D" if s[date_col].dt.normalize().nunique() > 0 and (s[date_col].max() - s[date_col].min()).days < 60
                    else ("W" if (s[date_col].max() - s[date_col].min()).days < 365 * 1.5 and s[date_col].dt.normalize().nunique() > 120 else "MS"))
    grp = s.set_index(date_col)[target].resample(freq)
    ser = grp.sum() if agg == "sum" else grp.mean()
    counts = grp.count()
    notes = []
    if freq != "D" and len(ser) > 3 and counts.iloc[-1] < 0.5 * counts.iloc[:-1].median():
        ser, counts = ser.iloc[:-1], counts.iloc[:-1]
        notes.append("The last period was incomplete and was excluded to avoid a false downward trend.")
    if len(ser) > 3 and counts.iloc[0] < 0.5 * counts.iloc[1:].median():
        ser = ser.iloc[1:]
        notes.append("The first period was incomplete and was excluded.")
    if agg == "sum":
        ser = ser.fillna(0.0)
    else:
        ser = ser.interpolate().bfill()
    ser.index.freq = pd.tseries.frequencies.to_offset(freq)
    return ser.astype(float), freq, notes


class LagGBM:
    """Recursive gradient-boosting forecaster on lag + calendar features."""

    def __init__(self, freq, m):
        self.freq, self.m = freq, m
        self.lags = [1, 2, 3] + ([m] if m else [])

    def _frame(self, s: pd.Series):
        f = pd.DataFrame({f"lag_{l}": s.shift(l) for l in self.lags})
        f["roll3"] = s.shift(1).rolling(3).mean()
        f["month"] = s.index.month
        f["dow"] = s.index.dayofweek
        return f

    def fit(self, s: pd.Series):
        if len(s) - max(self.lags) < 10:  # not enough rows for the seasonal lag -> short lags only
            self.lags = [1, 2, 3]
        self.max_lag = max(self.lags)
        f = self._frame(s).assign(y=s).dropna()
        if len(f) < 8:
            raise ValueError("series too short for lag model")
        self.s = s
        self.model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.08, max_iter=150, random_state=0)
        self.model.fit(f.drop(columns="y"), f["y"])
        return self

    def forecast(self, h):
        hist = self.s.copy()
        out = []
        for _ in range(h):
            nxt = hist.index[-1] + hist.index.freq
            tmp = pd.concat([hist, pd.Series([np.nan], index=[nxt])])
            tmp.index.freq = hist.index.freq
            row = self._frame(tmp).iloc[[-1]]
            val = float(self.model.predict(row)[0])
            hist = pd.concat([hist, pd.Series([val], index=[nxt])])
            hist.index.freq = self.s.index.freq
            out.append(val)
        return np.array(out)


def _fit_forecast(name: str, train: pd.Series, h: int, m: int | None):
    """Returns (point forecast array, lower, upper or None)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if name == "Naive":
            return np.repeat(train.iloc[-1], h), None, None
        if name == "Seasonal Naive":
            reps = int(np.ceil(h / m))
            return np.tile(train.iloc[-m:].values, reps)[:h], None, None
        if name == "Exponential Smoothing":
            seasonal = "add" if m and len(train) >= 2 * m else None
            fit = ExponentialSmoothing(train, trend="add", damped_trend=True, seasonal=seasonal,
                                       seasonal_periods=m if seasonal else None, initialization_method="estimated").fit()
            return np.asarray(fit.forecast(h)), None, None
        if name == "SARIMA":
            seas = (0, 1, 1, m) if m and len(train) >= 2 * m + 4 and m <= 12 else (0, 0, 0, 0)
            fit = SARIMAX(train, order=(1, 1, 1), seasonal_order=seas, enforce_stationarity=False,
                          enforce_invertibility=False).fit(disp=False, maxiter=100)
            fc = fit.get_forecast(h)
            ci = fc.conf_int()
            return np.asarray(fc.predicted_mean), ci.iloc[:, 0].values, ci.iloc[:, 1].values
        if name == "GBM with lag features":
            return LagGBM(train.index.freq, m).fit(train).forecast(h), None, None
    raise ValueError(name)


def _metrics(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    out = {"mae": float(np.mean(np.abs(y - p))), "rmse": float(np.sqrt(np.mean((y - p) ** 2)))}
    out["mape"] = float(np.mean(np.abs((y - p) / y)) * 100) if np.all(np.abs(y) > 1e-9) else None
    return out


def train_forecasting(df: pd.DataFrame, date_col: str, target: str, horizon: int = 6, freq: str | None = None, agg="sum") -> dict:
    t0 = time.time()
    series, freq, notes = prepare_series(df, date_col, target, freq, agg)
    n = len(series)
    if n < 12:
        raise ValueError(f"Only {n} time periods available; at least 12 are needed to backtest a forecast")
    m = SEASON[freq] if n >= 2 * SEASON[freq] and SEASON[freq] <= 52 else None
    test_h = int(min(max(3, round(0.2 * n)), max(3, n // 2)))
    if m and test_h > m:
        test_h = m
    train, test = series.iloc[:-test_h], series.iloc[-test_h:]  # chronological split - never shuffled
    names = ["Naive"] + (["Seasonal Naive"] if m and len(train) > m else []) + ["Exponential Smoothing", "SARIMA", "GBM with lag features"]
    board, fcs = [], {}
    for name in names:
        t1 = time.time()
        try:
            pred, _, _ = _fit_forecast(name, train, test_h, m if (m and len(train) > m) else None)
            mt = _metrics(test.values, pred)
            board.append({"model": name, "baseline": name == "Naive", "status": "ok", **mt, "fit_seconds": round(time.time() - t1, 2)})
            fcs[name] = pred
        except Exception as exc:
            board.append({"model": name, "baseline": name == "Naive", "status": "failed", "error": str(exc)[:150]})
    ok = [r for r in board if r["status"] == "ok"]
    best = min(ok, key=lambda r: r["rmse"])
    for i, r in enumerate(sorted(ok, key=lambda r: r["rmse"]), 1):
        r["rank"] = i
    board.sort(key=lambda r: (r["status"] != "ok", r.get("rmse", 1e18)))
    naive = next((r for r in ok if r["model"] == "Naive"), None)
    if best["model"] == "Naive":
        notes.append("No model beat the naive baseline; forecasts should be treated with caution.")
    elif naive:
        notes.append(f"Best model improves RMSE by {100 * (1 - best['rmse'] / naive['rmse']):.1f}% over the naive baseline.")
    bundle = {"task": "forecasting", "series": series, "freq": freq, "season": m, "model_name": best["model"],
              "target": target, "date_column": date_col, "features": [date_col], "agg": agg, "backtest_rmse": best["rmse"],
              "metrics": best, "defaults": {}, "reference": None, "tree_based": False}
    fc = forecast_from_bundle(bundle, horizon)
    metrics = {**best, "test_periods": test_h, "freq": freq, "season_length": m, "n_periods": n,
               "backtest": [{"date": str(d.date()), "actual": float(a), "predicted": float(p)}
                            for d, a, p in zip(test.index, test.values, fcs[best["model"]])],
               "history": [{"date": str(d.date()), "value": float(v)} for d, v in series.items()],
               "forecast": fc}
    return {"bundle": bundle, "model_name": best["model"], "metrics": metrics, "leaderboard": board, "importance": None,
            "parameters": {"freq": freq, "season_length": m, "horizon": horizon, "aggregation": agg}, "notes": notes,
            "duration": time.time() - t0}


def forecast_from_bundle(bundle: dict, horizon: int) -> list[dict]:
    """Refits the chosen model on the full series and projects `horizon` periods ahead with ~95% intervals."""
    s, m = bundle["series"], bundle["season"]
    pred, lo, hi = _fit_forecast(bundle["model_name"], s, horizon, m if (m and len(s) > m) else None)
    if lo is None:  # approximate interval from backtest RMSE, widening with horizon
        w = 1.96 * bundle["backtest_rmse"] * np.sqrt(np.arange(1, horizon + 1))
        lo, hi = pred - w, pred + w
    idx = pd.date_range(s.index[-1] + s.index.freq, periods=horizon, freq=s.index.freq)
    return [{"date": str(d.date()), "forecast": float(p), "lower": float(l), "upper": float(u)}
            for d, p, l, u in zip(idx, pred, lo, hi)]
