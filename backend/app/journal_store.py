"""气象报表与火险复评的独立台账。

与通用模块仓库（store.py 里的 modules 表）分开建表：
- 不改动气象台账原页的数据结构与列表字段；
- 报表、观测、更正、复评各自留痕，原始读数即使被更正也能追溯。
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from pathlib import Path
import json
import os
import sqlite3
from typing import Any, Iterator

from app.seed import JOURNAL_SEED


class JournalStore:
    TABLES = ("report_sessions", "weather_observations",
              "observation_corrections", "fire_risk_reviews")
    KEY_FIELDS = {
        "report_sessions": "report_no",
        "weather_observations": "obs_no",
        "observation_corrections": "id",
        "fire_risk_reviews": "review_no",
    }

    def __init__(self) -> None:
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS report_sessions ("
                "report_no TEXT PRIMARY KEY, record TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS weather_observations ("
                "obs_no TEXT PRIMARY KEY, record TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS observation_corrections ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, record TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS fire_risk_reviews ("
                "review_no TEXT PRIMARY KEY, record TEXT NOT NULL)"
            )
            for table, rows in JOURNAL_SEED.items():
                key_field = self.KEY_FIELDS[table]
                db.executemany(
                    f"INSERT OR IGNORE INTO {table}({key_field}, record) VALUES(?,?)",
                    [(row[key_field], json.dumps(row, ensure_ascii=False)) for row in rows],
                )

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def all_rows(self, table: str) -> list[dict[str, Any]]:
        if table not in self.TABLES:
            raise ValueError(f"未知台账表：{table}")
        with closing(self.connect()) as db:
            encoded = db.execute(f"SELECT record FROM {table}").fetchall()
        return [json.loads(row[0]) for row in encoded]

    def find(self, table: str, key_field: str, key_value: str) -> dict[str, Any] | None:
        return next(
            (row for row in self.all_rows(table) if str(row.get(key_field)) == str(key_value)),
            None,
        )

    @contextmanager
    def edit(self, table: str) -> Iterator[list[dict[str, Any]]]:
        """整表快照事务：与模块仓库的 edit 语义保持一致。"""
        if table not in self.TABLES:
            raise ValueError(f"未知台账表：{table}")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = [
                json.loads(encoded)
                for (encoded,) in db.execute(f"SELECT record FROM {table}").fetchall()
            ]
            yield rows
            db.execute(f"DELETE FROM {table}")
            key_field = self.KEY_FIELDS[table]
            db.executemany(
                f"INSERT INTO {table}({key_field}, record) VALUES(?,?)",
                [(row[key_field], json.dumps(row, ensure_ascii=False)) for row in rows],
            )


journal_store = JournalStore()
