"""Phase 1, step 1: download the full (filtered) permit tables.

Phase 0 only took 50,000-row samples. Here we fetch every row that matches the
filters in config.py, keeping only the columns we need:
  - DOT street-opening permits with a work start from 2022-01-01 and a location
    point (about 780,000 rows; DOT stopped adding points after July 2025)
  - DOB NOW initial permits for heavy work types issued from 2022-01-01
    (about 200,000 rows)

Safe to re-run: finished files are skipped and interrupted downloads resume.

Run:  python code/03_download_permits.py
"""
import config as cfg
import helpers as h


def main():
    print(f"[DOT] street-opening permits ({cfg.DOT_PERMITS_ID})")
    h.download_socrata_csv(cfg.SOCRATA_BASE, cfg.DOT_PERMITS_ID, cfg.RAW_DIR / "dot_permits.csv",
                           select=cfg.DOT_COLUMNS, where=cfg.DOT_FILTER)
    print(f"[DOB] DOB NOW: Build approved permits ({cfg.DOB_PERMITS_ID})")
    h.download_socrata_csv(cfg.SOCRATA_BASE, cfg.DOB_PERMITS_ID, cfg.RAW_DIR / "dob_permits.csv",
                           select=cfg.DOB_COLUMNS, where=cfg.DOB_FILTER)
    print("\nDone. Next step: python code/04_load_mysql.py")


if __name__ == "__main__":
    main()
