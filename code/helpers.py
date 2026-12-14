"""Small download helpers shared by the pipeline scripts.

Why these exist:
- Campus wifi drops connections, so every request retries with a growing wait,
  and big tables are fetched in pages that are saved one by one. Re-running a
  script skips pages already on disk instead of starting over.
- We use `requests` instead of pandas.read_csv(url) or urllib: Python's built-in
  SSL check fails on this laptop for data.cityofnewyork.us, while requests ships
  its own up-to-date certificate bundle (certifi).
"""
import io
import json
import time
from pathlib import Path

import pandas as pd
import requests

USER_AGENT = "nyc-capital-delays student project (IE 310)"


def request_with_retries(method, url, tries=5, timeout=300, **kwargs):
    """Send a GET/POST and retry on network errors or server (5xx) errors.

    4xx errors (for example a typo in a query) are raised right away,
    because retrying a wrong request would never help.
    """
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    for attempt in range(1, tries + 1):
        try:
            resp = requests.request(method, url, timeout=timeout, headers=headers, **kwargs)
            if resp.status_code < 500:
                resp.raise_for_status()
                return resp
            problem = f"server error {resp.status_code}"
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as err:
            # ChunkedEncodingError = the connection dropped in the middle of a response
            problem = str(err)[:90]
        if attempt == tries:
            raise requests.ConnectionError(f"gave up on {url} after {tries} tries: {problem}")
        wait = 10 * attempt
        print(f"    attempt {attempt} failed ({problem}); retrying in {wait}s")
        time.sleep(wait)


# ----------------------------------------------------------- NYC Open Data
def socrata_json(base, dataset_id, **soql):
    """Run a SoQL query and return rows as a list of dicts.

    Example: socrata_json(BASE, "fb86-vt7u", select="count(*) AS n")
    Keyword names become SoQL parameters ($select, $where, $group, ...).
    """
    params = {f"${key}": val for key, val in soql.items()}
    return request_with_retries("GET", f"{base}/resource/{dataset_id}.json", params=params).json()


def download_socrata_csv(base, dataset_id, out_path, page_size=50_000, max_rows=None, **soql):
    """Download a dataset (optionally filtered with SoQL) into one CSV file.

    Pages go to <name>_parts/ first, so an interrupted download resumes where it
    stopped. Rows are ordered by Socrata's internal row id (:id) so pages never
    overlap or skip rows. Every value is kept as text; cleaning happens later.
    """
    out_path = Path(out_path)
    if out_path.exists():
        print(f"    already have {out_path.name}, skipping")
        return
    parts_dir = out_path.with_name(out_path.stem + "_parts")
    parts_dir.mkdir(parents=True, exist_ok=True)

    page = 0
    while True:
        part = parts_dir / f"part_{page:04d}.csv"
        limit = page_size if max_rows is None else min(page_size, max_rows - page * page_size)
        if not part.exists():
            params = {f"${key}": val for key, val in soql.items()}
            params.update({"$limit": limit, "$offset": page * page_size, "$order": ":id"})
            text = request_with_retries("GET", f"{base}/resource/{dataset_id}.csv", params=params).text
            tmp = part.with_suffix(".tmp")       # write then rename, so a crash never leaves half a page
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(part)
        rows_in_page = len(pd.read_csv(part, dtype=str))
        print(f"    page {page}: {rows_in_page:,} rows")
        page += 1
        if rows_in_page < limit or (max_rows is not None and page * page_size >= max_rows):
            break

    pages = [pd.read_csv(p, dtype=str) for p in sorted(parts_dir.glob("part_*.csv"))]
    combined = pd.concat(pages, ignore_index=True)
    combined.to_csv(out_path, index=False)
    for p in parts_dir.glob("part_*.csv"):     # parts are no longer needed once combined
        p.unlink()
    parts_dir.rmdir()
    print(f"    saved {out_path.name}: {len(combined):,} rows, {combined.shape[1]} columns")


# ------------------------------------------------------------- other files
def download_file(url, out_path, params=None, timeout=300):
    """Download any single file (PDF, GeoJSON, Excel, CSV). Skips files we already have."""
    out_path = Path(out_path)
    if out_path.exists():
        print(f"    already have {out_path.name}, skipping")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    resp = request_with_retries("GET", url, params=params, timeout=timeout)
    out_path.write_bytes(resp.content)
    print(f"    saved {out_path.name}: {len(resp.content):,} bytes")


def fetch_fred_csv(series_id):
    """Try FRED's keyless CSV download; return a DataFrame, or None if FRED can't be reached.

    On 2026-11-17 FRED timed out from this laptop every time, so callers fall back to BLS.
    """
    try:
        resp = request_with_retries("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv",
                                    params={"id": series_id}, tries=1, timeout=45)
    except requests.RequestException as err:
        print(f"    FRED unavailable for {series_id} ({str(err)[:70]})")
        return None
    df = pd.read_csv(io.StringIO(resp.text))
    df.columns = ["date", "value"]              # FRED names them observation_date, <series id>
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df.insert(0, "series_id", series_id)
    df["preliminary"] = False                   # FRED's CSV doesn't flag preliminary months
    return df


def fetch_bls_monthly(series_ids, start_year, end_year):
    """Monthly values from the BLS public API (v2, no key needed) as a tidy DataFrame.

    BLS is the original publisher of both FRED series we use. Without a key the API
    returns at most 10 years per request, so we ask in 10-year chunks.
    """
    rows = []
    for first in range(start_year, end_year + 1, 10):
        last = min(first + 9, end_year)
        payload = {"seriesid": series_ids, "startyear": str(first), "endyear": str(last)}
        resp = request_with_retries("POST", "https://api.bls.gov/publicAPI/v2/timeseries/data/",
                                    data=json.dumps(payload),
                                    headers={"Content-type": "application/json"})
        result = resp.json()
        if result.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS refused the request: {result.get('message')}")
        for series in result["Results"]["series"]:
            for obs in series["data"]:
                if not obs["period"].startswith("M") or obs["period"] == "M13":
                    continue                    # M13 is an annual average, not a month
                notes = [f.get("code") for f in obs.get("footnotes", []) if f]
                rows.append({"series_id": series["seriesID"],
                             "date": f"{obs['year']}-{obs['period'][1:]}-01",
                             "value": pd.to_numeric(obs["value"], errors="coerce"),
                             "preliminary": "P" in notes})
    return pd.DataFrame(rows).sort_values(["series_id", "date"]).reset_index(drop=True)
