#!/usr/bin/env python3
"""Bandymas: kokių tipų elektrinių neprieinamumai Baltijos šalyse skelbiami Nord Pool UMM (tik suvestiniai skaičiai, be pavadinimų)."""
import collections, json, sys, time
import requests
A = {"LT": "10YLT-1001A0008Q", "LV": "10YLV-1001A00074", "EE": "10Y1001A1001A39I"}
U = "https://ummapi.nordpoolgroup.com/messages"
S = requests.Session()
def get(**p):
    r = S.get(U, params=p, timeout=60); print("HTTP", r.status_code, len(r.content), "B", r.headers.get("content-type"), file=sys.stderr); r.raise_for_status(); return r.json()
items = []
for z, eic in A.items():
    for y in (2025, 2026):
        skip = 0
        while True:
            j = get(limit=500, skip=skip, messageTypes="ProductionUnavailability", areas=eic, eventStartDate=f"{y}-01-01T00:00:00.000Z", eventStopDate=f"{y}-12-31T23:00:00.000Z")
            items += [(z, y, m) for m in j["items"]]; skip += len(j["items"])
            if skip >= j.get("total", 0) or not j["items"]: break
            time.sleep(1)
        print(z, y, "iš viso", j.get("total"), "gauta", skip)
cnt, mw, act = collections.Counter(), collections.defaultdict(list), collections.Counter()
for z, y, m in items:
    act[(z, y, "eventStatus", m.get("eventStatus"))] += 1; act[(z, y, "unavailabilityType", m.get("unavailabilityType"))] += 1; act[(z, y, "isOutdated", m.get("isOutdated"))] += 1
    for k in ("productionUnits", "generationUnits"):
        for u in m.get(k) or []:
            if u.get("areaEic") not in A.values(): continue
            cnt[(z, y, k, u.get("fuelType"))] += 1
            mw[(z, y, u.get("fuelType"))] += [t.get("unavailableCapacity") or 0 for t in u.get("timePeriods") or []]
for k, v in sorted(cnt.items(), key=str): print(k, "vienetų", v, "| didžiausia MW", max(mw[(k[0], k[1], k[3])] or [0]))
for k, v in sorted(act.items(), key=str): print(k, v)
