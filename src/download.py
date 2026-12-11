"""Download EIA-930 BALANCE six-month CSVs into data/raw.

Files already in data/raw (for example downloaded by hand in a browser) are skipped.
Usage: python src/download.py
"""
import sys

import requests
from tqdm import tqdm

from config import HALVES, RAW_DIR, URL, YEARS


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    for year in YEARS:
        for half in HALVES:
            name = f"EIA930_BALANCE_{year}_{half}.csv"
            dest = RAW_DIR / name
            if dest.exists() and dest.stat().st_size > 0:
                print(f"skip {name} (already present)")
                continue
            url = URL.format(year=year, half=half)
            try:
                with requests.get(url, stream=True, timeout=60) as r:
                    r.raise_for_status()
                    total = int(r.headers.get("content-length", 0))
                    tmp = dest.with_suffix(".part")
                    with open(tmp, "wb") as f, tqdm(total=total, unit="B", unit_scale=True, desc=name) as bar:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                            bar.update(len(chunk))
                    tmp.rename(dest)
            except requests.RequestException as e:
                print(f"FAILED {name}: {e}")
                failed.append(name)
    if failed:
        print(f"\n{len(failed)} file(s) failed. Download them by hand from {URL} into {RAW_DIR}.")
        return 1
    print("all files present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
