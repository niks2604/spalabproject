import numpy as np, pandas as pd


def window_error(truth, test, eps=1.0):
    """truth, test: DataFrames indexed by window end time, one column per key.
    Returns the volume-weighted relative error per window:
    sum_k |test - truth| / sum_k truth  (keys with tiny truth are floored at eps)."""
    t = truth.clip(lower=eps)
    return (test - truth).abs().sum(axis=1) / t.sum(axis=1)


def t_acc(err, burst_end, tau=0.05, m=3):
    """Seconds from burst_end until error is <= tau for m consecutive windows
    (measured to the first window of that run). NaN if it never happens."""
    e = err[err.index >= burst_end]
    ok = (e <= tau).astype(int)
    run = ok.rolling(m).sum() == m
    if not run.any():
        return np.nan
    last = e.index.get_loc(run.idxmax())
    first = e.index[last - (m - 1)]
    return (first - burst_end).total_seconds()


def t_perf(lat, burst_end, sla=2.0, hold_s=30):
    """Seconds from burst_end until p95 latency stays <= sla for hold_s seconds.
    lat: Series of p95 latency (seconds) indexed by time. NaN if never."""
    e = lat[lat.index >= burst_end]
    ok = e <= sla
    hold = pd.Timedelta(seconds=hold_s)
    for t in e.index:
        if t + hold > e.index[-1]:
            break
        if ok[(ok.index >= t) & (ok.index < t + hold)].all():
            return (t - burst_end).total_seconds()
    return np.nan


def error_area(err):
    """Accumulated error over time (error x seconds)."""
    x = err.index.astype("int64") / 1e9
    return float(np.trapz(err.values, x=x))


if __name__ == "__main__":
    # the Flipkart sale example: hole stays for 10 windows, speed recovers after 30 s
    idx = pd.date_range("2024-01-01 00:00", periods=40, freq="1min")
    burst_end = idx[5]
    err = pd.Series(0.0, index=idx)
    err.iloc[5:15] = 0.28
    lat = pd.Series(5.0, index=pd.date_range(burst_end, periods=120, freq="1s"))
    lat.iloc[30:] = 1.0

    a, p = t_acc(err, burst_end), t_perf(lat, burst_end)
    print("T_acc  (s):", a, "(expect 600)")
    print("T_perf (s):", p, "(expect 30)")
    print("Ratio     :", a / p, "(expect 20)")
    print("Error area:", error_area(err))
    