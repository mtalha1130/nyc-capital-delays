"""Connect to this project's MySQL database (Docker container on port 3307).

The user name and password come from the git-ignored .env file, so they never
appear in the code or on GitHub.
"""
import os
import re

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

import config as cfg

SQL_DIR = cfg.PROJECT_ROOT / "code" / "sql"


def get_engine():
    load_dotenv(cfg.PROJECT_ROOT / ".env")
    url = URL.create("mysql+pymysql",
                     username=os.environ["MYSQL_USER"], password=os.environ["MYSQL_PASSWORD"],
                     host="127.0.0.1", port=3307, database=os.environ["MYSQL_DATABASE"],
                     query={"charset": "utf8mb4"})
    return create_engine(url)


def run_sql_file(engine, filename):
    """Run every statement in code/sql/<filename>, in order, and say what each one did.

    Rules for our .sql files: comment lines start with "--", and every statement
    ends with a semicolon at the end of a line.
    """
    lines = (SQL_DIR / filename).read_text(encoding="utf-8").splitlines()
    sql = "\n".join(line for line in lines if not line.strip().startswith("--"))
    statements = [s.strip() for s in re.split(r";\s*\n", sql + "\n") if s.strip()]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
            first_line = statement.splitlines()[0]
            if first_line.upper().startswith("CREATE TABLE"):
                print(f"  {first_line.rstrip(' (')}")
