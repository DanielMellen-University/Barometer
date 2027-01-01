"""A durable temporary queue used only by synthetic reporter fixtures."""

import sqlite3

from contract import InvalidReport, machine_id


class Outbox:
    def __init__(self, path, machine):
        self.machine = machine_id(machine)
        self._db = sqlite3.connect(path)
        try:
            self._db.execute("PRAGMA synchronous = FULL")
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS state (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    machine TEXT NOT NULL,
                    tail INTEGER NOT NULL,
                    last_tick INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pending (
                    seq INTEGER PRIMARY KEY,
                    tick_ms INTEGER NOT NULL,
                    rtt_us INTEGER NOT NULL
                );
            """)
            with self._db:
                self._db.execute(
                    "INSERT OR IGNORE INTO state VALUES (1, ?, 0, 0)", (self.machine,)
                )
                (stored,) = self._db.execute("SELECT machine FROM state").fetchone()
                if stored != self.machine:
                    raise InvalidReport("synthetic outbox machine does not match")
        except BaseException:
            self._db.close()
            raise

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
