"""Valandiniai neprieinamumų požymiai modelio patikrai."""
import numpy as np, pandas as pd
import rodiklis as R

CET = "Europe/Berlin"
THERM = {"dujos", "akmens anglis", "rusvoji anglis", "skalūnai", "mazutas", "biomasė", "durpės", "atliekos", "kita", "hidro"}


def zone_series(T: pd.DataFrame, P: pd.DataFrame) -> pd.DataFrame:
    """Elektrinių lentelė → stulpeliai pagal zoną: šiluminės ir kitos (be vėjo, saulės, FI branduolinių, HAE atskirai)."""
    out = pd.DataFrame(index=T.index)
    def pick(df, zone, fuels=None, not_fuels=()):
        cols = [c for c in df.columns if c[0] == zone and (fuels is None or c[3] in fuels) and c[3] not in not_fuels]
        return df[cols].sum(axis=1) if cols else pd.Series(0.0, index=df.index)
    for z in ("LT", "LV", "EE", "FI", "SE4", "PL"):
        out[f"u_{z.lower()}"] = pick(T, z, THERM)
        out[f"u_{z.lower()}_plan"] = pick(P, z, THERM)
        out[f"hae_{z.lower()}"] = pick(T, z, {"HAE"})
    out["u_fi_brand"] = pick(T, "FI", {"branduolinė"})
    out["u_balt"] = out[["u_lt", "u_lv", "u_ee"]].sum(axis=1)
    out["u_balt_plan"] = out[["u_lt_plan", "u_lv_plan", "u_ee_plan"]].sum(axis=1)
    out["u_balt_avar"] = out["u_balt"] - out["u_balt_plan"]
    return out


def expost(d: pd.DataFrame, t0, t1):
    """Galutinės žinios: paskutinė kiekvieno pranešimo versija."""
    x = R.pick_versions(d)
    return R.hourly(x, t0, t1)


def approx_known(d: pd.DataFrame, t0, t1):
    """Apytikslis „žinoma iki D-1 12:00 CET“ be versijų istorijos: imama paskutinė versija, bet tik tie pranešimai,
    kurie tikėtinai buvo paskelbti iki ribos: neprieinamumas prasidėjo iki ribos arba pranešimas (bet kuri jo versija –
    paskutinė arba ankstesnė, jei versija > 1 ir tipas planinis) sukurtas iki ribos. Riba skaičiuojama pagal intervalo pradžios dieną."""
    x = R.pick_versions(d).copy()
    T_parts, P_parts = [], []
    days = pd.date_range(pd.Timestamp(t0, tz=CET).normalize(), pd.Timestamp(t1, tz=CET), freq="D", inclusive="left")
    # efektyviai: kiekvienai eilutei – anksčiausia diena, nuo kurios ji laikoma žinoma
    start_known = x["pradžia"]                                     # prasidėjo – vadinasi, paskelbta (per valandą)
    created = x["sukurta"]
    planned_multi = (x["verslo_tipas"] == "A53") & (x["versija"] > 1)
    known_from = np.where(planned_multi, x[["pradžia", "sukurta"]].min(axis=1) - pd.Timedelta(days=3), np.minimum(start_known, created))
    x["žinoma_nuo"] = pd.to_datetime(known_from, utc=True)
    for D in days:
        cutoff = ((D - pd.DateOffset(days=1)).normalize() + pd.DateOffset(hours=12)).tz_convert("UTC")
        a, b = D.tz_convert("UTC"), (D + pd.DateOffset(days=1)).tz_convert("UTC")
        xx = x[(x["žinoma_nuo"] <= cutoff) & (x["pabaiga"] > a) & (x["pradžia"] < b)]
        T, P, _ = R.hourly(xx, a, b)
        T_parts.append(T); P_parts.append(P)
    return pd.concat(T_parts).fillna(0.0), pd.concat(P_parts).fillna(0.0)


def vintage(d: pd.DataFrame, t0, t1):
    """Tikslus „žinoma iki D-1 12:00 CET“: kiekvienai parai imamos tik iki ribos paskelbtos versijos (reikia versijų istorijos)."""
    T_parts, P_parts = [], []
    days = pd.date_range(pd.Timestamp(t0, tz=CET).normalize(), pd.Timestamp(t1, tz=CET), freq="D", inclusive="left")
    for D in days:
        cutoff = ((D - pd.DateOffset(days=1)).normalize() + pd.DateOffset(hours=12)).tz_convert("UTC")
        a, b = D.tz_convert("UTC"), (D + pd.DateOffset(days=1)).tz_convert("UTC")
        dd = d[(d["pabaiga"] > a) & (d["pradžia"] < b) | d["pradžia"].isna()]
        x = R.pick_versions(d[d["mrid"].isin(dd["mrid"].unique())], cutoff)
        T, P, _ = R.hourly(x, a, b)
        T_parts.append(T); P_parts.append(P)
    return pd.concat(T_parts).fillna(0.0), pd.concat(P_parts).fillna(0.0)
