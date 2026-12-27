"""Small DB-API repository. PostgreSQL in production; SQLite for local development."""
import os, json, sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///" + str(ROOT / "twiggy.db"))
PG = DATABASE_URL.startswith(("postgresql://", "postgres://"))

_pool = None

def start_pool():
    global _pool
    if not PG or _pool is not None or os.getenv("DB_POOL", "1") == "0":
        return
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    pool = ConnectionPool(
        DATABASE_URL.replace("postgres://", "postgresql://", 1),
        kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 10},
        min_size=1, max_size=4, timeout=15, open=False,
        check=ConnectionPool.check_connection,
    )
    pool.open()
    _pool = pool

def stop_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None

def connect():
    if PG:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(DATABASE_URL.replace("postgres://", "postgresql://", 1), row_factory=dict_row)
    conn = sqlite3.connect(DATABASE_URL.removeprefix("sqlite:///"), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def sql(c, query, params=()):
    return c.execute(query.replace("?", "%s") if PG else query, params)

@contextmanager
def transaction(user=None, write=False):
    # Pool context commits on success, rolls back on errors and returns the lease.
    if PG and _pool is not None:
        with _pool.connection() as c:
            if user and write:
                sql(c, "SELECT id FROM users WHERE id=? FOR UPDATE", (user,))
            yield c
        return
    c = connect()
    try:
        if not PG and write: c.execute("BEGIN IMMEDIATE")
        if user and PG and write: sql(c, "SELECT id FROM users WHERE id=? FOR UPDATE", (user,))
        yield c
        c.commit()
    except BaseException:
        c.rollback(); raise
    finally: c.close()

def one(c, q, p=()):
    row = sql(c,q,p).fetchone()
    return dict(row) if row else None

def many(c,q,p=()): return [dict(r) for r in sql(c,q,p).fetchall()]
def encode(x): return json.dumps(x, ensure_ascii=False)
def decode(x): return json.loads(x)

def initialize():
    with transaction(write=True) as c:
        for ddl in [
            "CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, profile TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS tokens (digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires BIGINT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS restaurants (id TEXT PRIMARY KEY, data TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS dishes (id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), data TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS carts (user_id TEXT PRIMARY KEY REFERENCES users(id), version INTEGER NOT NULL, data TEXT NOT NULL)",
            "CREATE TABLE IF NOT EXISTS confirmations (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), version INTEGER NOT NULL, fingerprint TEXT NOT NULL, expires BIGINT NOT NULL, used INTEGER NOT NULL, high_ack INTEGER NOT NULL)",
            "CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), created BIGINT NOT NULL, data TEXT NOT NULL, cancelled INTEGER NOT NULL)",
            "CREATE TABLE IF NOT EXISTS conversations (user_id TEXT PRIMARY KEY REFERENCES users(id), data TEXT NOT NULL)",
            "CREATE INDEX IF NOT EXISTS order_user ON orders(user_id,created)",
            "CREATE INDEX IF NOT EXISTS dish_restaurant ON dishes(restaurant_id)",
        ]: sql(c,ddl)
        counts = {}
        for table, columns in (("restaurants", "id,data"), ("dishes", "id,restaurant_id,data")):
            # Both SQL identifiers are fixed above. Bind all data values.
            records = json.loads((ROOT / "dataset" / (table + ".json")).read_text(encoding="utf-8"))
            existing = {row["id"] for row in many(c, f"SELECT id FROM {table}")}
            missing = [row for row in records if row["id"] not in existing]
            counts[table] = len(missing)
            # 250 x 3 parameters fits older SQLite builds as well as PostgreSQL.
            placeholder = "(?,?)" if table == "restaurants" else "(?,?,?)"
            for offset in range(0, len(missing), 250):
                batch = missing[offset:offset + 250]
                values = []
                for row in batch:
                    values.append(row["id"])
                    if table == "dishes":
                        values.append(row["restaurant_id"])
                    values.append(encode(row))
                groups = ",".join([placeholder] * len(batch))
                sql(c, f"INSERT INTO {table} ({columns}) VALUES {groups} ON CONFLICT(id) DO NOTHING", tuple(values))
    print(f"Catalog check complete. Missing IDs at startup: {counts}", flush=True)
    return counts
