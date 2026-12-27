"""Run python -m tests.measure_db from root. Only SELECT queries."""
from time import perf_counter
from statistics import median
from dotenv import load_dotenv
load_dotenv(".env", override=True)
from backend import db

def measure():
    start = perf_counter()
    with db.transaction() as c:
        acquired = perf_counter()
        assert db.one(c, "SELECT 1 AS n")["n"] == 1
    return (acquired-start)*1000, (perf_counter()-start)*1000

if __name__ == "__main__":
    if not db.PG:
        raise SystemExit("PostgreSQL DATABASE_URL required")
    try:
        for mode in ("fresh", "pooled"):
            if mode == "pooled":
                db.start_pool()
                if db._pool is None:
                    raise SystemExit("Pool disabled")
            measure()
            acquire, total = zip(*(measure() for _ in range(4)))
            print(mode, "median acquire ms", round(median(acquire)), "median transaction ms", round(median(total)))
    finally:
        db.stop_pool()
