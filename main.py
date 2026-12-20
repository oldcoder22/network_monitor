import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import monitor
from devices import CONFIG_PATH, load_config
from report import generate_report

DATABASE_PATH = Path(__file__).with_name("status_history.sqlite3")


def connect_database(database_path: Path = DATABASE_PATH) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
    except Exception:
        connection.close()
        raise
    return connection


def save_report(
    results: list[tuple[str, str, bool, str | None]],
    database_path: Path | None = None,
) -> None:
    completed_at = datetime.now(timezone.utc).isoformat()
    connection = connect_database(database_path or DATABASE_PATH)
    try:
        connection.execute("BEGIN")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS reports ("
            "id INTEGER PRIMARY KEY, "
            "completed_at_utc TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS status_history ("
            "report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE, "
            "device_name TEXT NOT NULL, "
            "address TEXT NOT NULL, "
            "online INTEGER NOT NULL CHECK (online IN (0, 1)), "
            "response_time TEXT, "
            "PRIMARY KEY (report_id, device_name))"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS status_history_device "
            "ON status_history(device_name, report_id)"
        )
        last_report_id = connection.execute(
            "SELECT MAX(id) FROM reports"
        ).fetchone()[0] or 0
        last_status_report_id = connection.execute(
            "SELECT MAX(report_id) FROM status_history"
        ).fetchone()[0] or 0
        report_id = max(last_report_id, last_status_report_id) + 1
        report_id = connection.execute(
            "INSERT INTO reports (id, completed_at_utc) VALUES (?, ?)",
            (report_id, completed_at),
        ).lastrowid
        connection.executemany(
            "INSERT INTO status_history "
            "(report_id, device_name, address, online, response_time) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                (report_id, name, address, int(online), response_time)
                for name, address, online, response_time in results
            ),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def main() -> int:
    try:
        devices, interval = load_config()
    except (OSError, ValueError) as exc:
        print(f"Cannot load {CONFIG_PATH}: {exc}", file=sys.stderr)
        return 1

    try:
        while True:
            results = []
            for name, device in devices.items():
                reachable, latency = monitor.ping_device_with_response_time(
                    device.address, device.timeout_seconds
                )
                results.append((name, device.address, reachable, latency))
            try:
                save_report(results)
            except sqlite3.Error as exc:
                print(f"Cannot save report to {DATABASE_PATH}: {exc}", file=sys.stderr)
                return 1
            print(generate_report(results), flush=True)
            if not interval or not devices:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
