"""A durable temporary queue used only by synthetic reporter fixtures."""

import sqlite3

from contract import MAX_BATCH, InvalidReport, Report, Sample, machine_id


MAX_PENDING = 256


class QueueFull(RuntimeError):
    """The fixture retains all pending samples and refuses additional input."""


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

    def record(self, tick_ms, rtt_us):
        """Commit the sample and sequence advance in one transaction."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            (size,) = self._db.execute("SELECT COUNT(*) FROM pending").fetchone()
            if size >= MAX_PENDING:
                raise QueueFull("synthetic outbox is full")
            tail, last_tick = self._db.execute(
                "SELECT tail, last_tick FROM state"
            ).fetchone()
            sample = Sample(tail + 1, tick_ms, rtt_us)
            if sample.tick_ms < last_tick:
                raise InvalidReport("synthetic sample tick moved backwards")
            self._db.execute(
                "INSERT INTO pending VALUES (?, ?, ?)",
                (sample.seq, sample.tick_ms, sample.rtt_us),
            )
            self._db.execute(
                "UPDATE state SET tail = ?, last_tick = ?", (sample.seq, sample.tick_ms)
            )
        return sample

    def snapshot(self):
        return tuple(
            Sample(*row)
            for row in self._db.execute("SELECT seq, tick_ms, rtt_us FROM pending ORDER BY seq")
        )

    def next_report(self):
        rows = self._db.execute(
            "SELECT seq, tick_ms, rtt_us FROM pending ORDER BY seq LIMIT ?", (MAX_BATCH,)
        )
        samples = tuple(Sample(*row) for row in rows)
        return Report(self.machine, samples) if samples else None

    def acknowledge(self, report, through):
        if (
            type(report) is not Report or report.machine != self.machine
            or type(through) is not int or through != report.through
        ):
            raise InvalidReport("acknowledgment does not match the synthetic report")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            rows = self._db.execute(
                "SELECT seq, tick_ms, rtt_us FROM pending ORDER BY seq LIMIT ?",
                (len(report.samples),),
            )
            if tuple(Sample(*row) for row in rows) != report.samples:
                raise InvalidReport("acknowledgment does not match the pending prefix")
            self._db.execute("DELETE FROM pending WHERE seq <= ?", (through,))
