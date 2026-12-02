"""Persistent invoice identities for one client; same-month reruns are idempotent."""
import sqlite3


class Registry:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS invoices (
            nip TEXT NOT NULL, number TEXT NOT NULL, month TEXT NOT NULL,
            file TEXT NOT NULL, PRIMARY KEY (nip, number, month))""")
        self.db.commit()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def previous(self, key, month):
        return self.db.execute(
            "SELECT month, file FROM invoices WHERE nip=? AND number=? AND month<? ORDER BY month LIMIT 1",
            (*key, month)).fetchone()

    def save(self, month, seen):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO invoices VALUES (?, ?, ?, ?)",
                                [(*key, month, file) for key, file in seen.items()])
