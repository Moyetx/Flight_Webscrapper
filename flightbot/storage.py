"""SQLite-backed persistence for saved searches / recurring watches."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import List, Optional

from .models import SearchParams


@dataclass
class Watch:
    id: int
    chat_id: int
    params: SearchParams
    email: Optional[str]
    last_best_price: Optional[float]


class Storage:
    """Thin wrapper around a SQLite database storing flight watches."""

    def __init__(self, path: str):
        self.path = path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS watches (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id         INTEGER NOT NULL,
                    params_json     TEXT    NOT NULL,
                    email           TEXT,
                    last_best_price REAL,
                    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def add_watch(
        self, chat_id: int, params: SearchParams, email: Optional[str]
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO watches (chat_id, params_json, email) VALUES (?, ?, ?)",
                (chat_id, params.to_json(), email),
            )
            return int(cur.lastrowid)

    def list_watches(self, chat_id: Optional[int] = None) -> List[Watch]:
        query = "SELECT * FROM watches"
        args: tuple = ()
        if chat_id is not None:
            query += " WHERE chat_id = ?"
            args = (chat_id,)
        query += " ORDER BY id"
        with self._connect() as conn:
            rows = conn.execute(query, args).fetchall()
        return [self._row_to_watch(r) for r in rows]

    def get_watch(self, watch_id: int) -> Optional[Watch]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM watches WHERE id = ?", (watch_id,)
            ).fetchone()
        return self._row_to_watch(row) if row else None

    def delete_watch(self, watch_id: int, chat_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM watches WHERE id = ? AND chat_id = ?",
                (watch_id, chat_id),
            )
            return cur.rowcount > 0

    def update_best_price(self, watch_id: int, price: float) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE watches SET last_best_price = ? WHERE id = ?",
                (price, watch_id),
            )

    @staticmethod
    def _row_to_watch(row: sqlite3.Row) -> Watch:
        return Watch(
            id=row["id"],
            chat_id=row["chat_id"],
            params=SearchParams.from_json(row["params_json"]),
            email=row["email"],
            last_best_price=row["last_best_price"],
        )
