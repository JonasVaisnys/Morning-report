"""Skandinavijos duomenų įkėlimas (šaka kainos-saknys) ir bendros funkcijos."""
import sys
import numpy as np
import pandas as pd

ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5", "SE1", "SE2", "SE3", "SE4", "FI", "DK1", "DK2", "DE", "NL", "PL", "EE", "LV", "LT"]


def near(a, b, tol=0.02, floor=0.5):
    return (a - b).abs() <= np.maximum(floor, tol * np.maximum(a.abs(), b.abs()))


def prices(root):
    p = pd.read_csv(f"{root}/data/istorija/šiaurė/kainos.csv.gz", parse_dates=["utc"]).set_index("utc")
    p.columns = [c.replace("kaina_", "") for c in p.columns]
    return p


def daily(root):
    d = pd.read_csv(f"{root}/data/istorija/šiaurė/paros.csv.gz", parse_dates=["data"]).set_index("data")
    return d


def flows(root):
    return pd.read_csv(f"{root}/data/istorija/šiaurė/srautai.csv.gz", parse_dates=["data"]).set_index("data")


def reservoirs(root):
    r = pd.read_csv(f"{root}/data/istorija/šiaurė/rezervuarai.csv", parse_dates=["data"]).set_index("data")
    return r


def cet_daily(p):
    """Valandinių kainų paros vidurkiai pagal CET parą."""
    q = p.copy()
    q.index = q.index.tz_localize("UTC").tz_convert("Europe/Berlin").tz_localize(None)
    return q.resample("1D").mean()
