import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class NotificationStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sent_notifications (
                    notification_key TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    PRIMARY KEY (notification_key, destination)
                )
                """
            )

    def was_sent(self, notification_key: str, destination: str) -> bool:
        with sqlite3.connect(self.path) as connection:
            result = connection.execute(
                "SELECT 1 FROM sent_notifications WHERE notification_key = ? AND destination = ?",
                (notification_key, destination),
            ).fetchone()
        return result is not None

    def mark_sent(self, notification_key: str, destination: str) -> None:
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO sent_notifications
                    (notification_key, destination, sent_at)
                VALUES (?, ?, ?)
                """,
                (notification_key, destination, datetime.now(timezone.utc).isoformat()),
            )
