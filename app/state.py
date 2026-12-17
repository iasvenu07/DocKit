import os
import shutil
import time
from uuid import UUID
from sqlalchemy import create_engine, text
from redis import Redis
from app.config import ROOT, BASE, limits

db = create_engine(os.getenv("DATABASE_URL", "sqlite:///jobs.db"), pool_pre_ping=True)
cache = Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"), socket_connect_timeout=3
)


def migrate():
    with db.begin() as c:
        for file in sorted((BASE / "migrations").glob("*.sql")):
            for sql in file.read_text().split(";"):
                if sql.strip():
                    c.execute(text(sql))


def execute(sql, **params):
    with db.begin() as c:
        result = c.execute(text(sql), params)
        return result.mappings().all() if result.returns_rows else result.rowcount


def create(key, tool):
    execute(
        "INSERT INTO jobs VALUES (:id,:tool,'uploading',:now,:now)",
        id=key,
        tool=tool,
        now=int(time.time()),
    )


def change(key, old, new):
    return execute(
        "UPDATE jobs SET status=:new,updated=:now WHERE id=:id AND status=:old",
        id=key,
        new=new,
        old=old,
        now=int(time.time()),
    )


def get(key):
    rows = execute("SELECT * FROM jobs WHERE id=:id", id=key)
    return rows[0] if rows else None


def folder(key):
    return ROOT / UUID(hex=key).hex


def delete(key):
    execute("UPDATE jobs SET status='deleting' WHERE id=:id", id=key)
    try:
        shutil.rmtree(folder(key))
    except FileNotFoundError:
        pass
    execute("DELETE FROM jobs WHERE id=:id", id=key)


def cleanup():
    for row in execute(
        "SELECT id FROM jobs WHERE created<=:cut OR status='deleting'",
        cut=int(time.time()) - limits["ttl"],
    ):
        try:
            delete(row["id"])
        except OSError:
            continue


if __name__ == "__main__":
    migrate()
