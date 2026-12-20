import contextlib
from datetime import datetime, timezone
import io
import ipaddress
import json
import sqlite3
import tempfile
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import devices
import main
import monitor
import report


class PingDeviceTests(unittest.TestCase):
    @patch("monitor.subprocess.run")
    @patch("monitor.platform.system", return_value="Linux")
    def test_returns_true_when_ping_succeeds(self, _system, run):
        run.return_value.returncode = 0

        self.assertTrue(monitor.ping_device("192.0.2.1"))
        run.assert_called_once_with(
            ["ping", "-c", "1", "-W", "1", "192.0.2.1"],
            capture_output=True,
            check=False,
            timeout=5,
            text=True,
        )

    @patch("monitor.subprocess.run")
    @patch("monitor.platform.system", return_value="Linux")
    def test_extracts_linux_response_time(self, _system, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "64 bytes from 192.0.2.1: time=0.123 ms"
        run.return_value.stderr = ""

        self.assertEqual(
            monitor.ping_device_with_response_time("192.0.2.1"),
            (True, "0.123 ms"),
        )

    @patch("monitor.subprocess.run")
    def test_extracts_windows_submillisecond_response_time(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "Reply from 192.0.2.1: time<1ms TTL=128"
        run.return_value.stderr = ""
        with patch("monitor.platform.system", return_value="Windows"):
            result = monitor.ping_device_with_response_time("192.0.2.1")

        self.assertEqual(result, (True, "<1 ms"))
        run.assert_called_once_with(
            ["ping", "-n", "1", "-w", "1000", "192.0.2.1"],
            capture_output=True,
            check=False,
            timeout=5,
            text=True,
        )

    @patch("monitor.subprocess.run")
    @patch("monitor.platform.system", return_value="Linux")
    def test_keeps_successful_ping_online_when_response_time_is_missing_or_malformed(
        self, _system, run
    ):
        run.return_value.returncode = 0
        for output in ("64 bytes from 192.0.2.1", "time=unknown ms"):
            with self.subTest(output=output):
                run.return_value.stdout = output
                run.return_value.stderr = ""
                self.assertEqual(
                    monitor.ping_device_with_response_time("192.0.2.1"),
                    (True, None),
                )

    @patch("monitor.subprocess.run")
    @patch("monitor.platform.system", return_value="Linux")
    def test_preserves_zero_response_time(self, _system, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "64 bytes from 192.0.2.1: time=0 ms"
        run.return_value.stderr = ""

        self.assertEqual(
            monitor.ping_device_with_response_time("192.0.2.1"),
            (True, "0 ms"),
        )

    @patch("monitor.subprocess.run")
    @patch("monitor.platform.system", return_value="Linux")
    def test_returns_false_when_ping_fails(self, _system, run):
        run.return_value.returncode = 1

        self.assertFalse(monitor.ping_device("192.0.2.1"))

    @patch("monitor.subprocess.run", side_effect=FileNotFoundError)
    @patch("monitor.platform.system", return_value="Linux")
    def test_returns_false_when_ping_is_unavailable(self, _system, _run):
        self.assertFalse(monitor.ping_device("192.0.2.1"))

    @patch("monitor.subprocess.run", side_effect=FileNotFoundError)
    @patch("monitor.platform.system", return_value="Linux")
    def test_reports_no_response_time_when_ping_is_unavailable(self, _system, _run):
        self.assertEqual(
            monitor.ping_device_with_response_time("192.0.2.1"),
            (False, None),
        )

    @patch("monitor.subprocess.run", side_effect=subprocess.TimeoutExpired("ping", 5))
    @patch("monitor.platform.system", return_value="Linux")
    def test_returns_false_when_ping_times_out(self, _system, _run):
        self.assertFalse(monitor.ping_device("192.0.2.1"))

    @patch("monitor.subprocess.run", side_effect=subprocess.TimeoutExpired("ping", 5))
    @patch("monitor.platform.system", return_value="Linux")
    def test_reports_no_response_time_when_ping_times_out(self, _system, _run):
        self.assertEqual(
            monitor.ping_device_with_response_time("192.0.2.1"),
            (False, None),
        )

    @patch("monitor.subprocess.run")
    def test_uses_windows_ping_options(self, run):
        run.return_value.returncode = 0
        with patch("monitor.platform.system", return_value="Windows"):
            self.assertTrue(monitor.ping_device("192.0.2.1"))

        run.assert_called_once_with(
            ["ping", "-n", "1", "-w", "1000", "192.0.2.1"],
            capture_output=True,
            check=False,
            timeout=5,
            text=True,
        )

    @patch("monitor.subprocess.run")
    def test_rejects_empty_or_option_like_addresses(self, run):
        self.assertFalse(monitor.ping_device(""))
        self.assertFalse(monitor.ping_device("-c"))
        run.assert_not_called()


class DeviceInventoryTests(unittest.TestCase):
    @patch("main.time.sleep", side_effect=[None, KeyboardInterrupt])
    @patch("monitor.ping_device_with_response_time", return_value=(True, None))
    def test_polling(self, ping, sleep):
        config = {
            "poll_interval_seconds": 10,
            "devices": {
                "Router": {"address": "192.0.2.1", "timeout_seconds": 4},
                "NAS": {"address": "192.0.2.2", "enabled": False},
            },
        }
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(main, "DATABASE_PATH", Path(folder) / "history.sqlite3"):
                with patch.object(Path, "read_text", return_value=json.dumps(config)):
                    with contextlib.redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(main.main(), 0)
        self.assertNotIn("NAS", output.getvalue())
        self.assertEqual(ping.call_count, 2)
        ping.assert_called_with("192.0.2.1", 4)
        sleep.assert_called_with(10)

    def test_invalid_settings(self):
        for interval, enabled, timeout in [
            (-1, True, 1), (True, True, 1), (1.5, True, 1),
            (0, "false", 1), (0, True, 0),
        ]:
            entry = {"address": "192.0.2.1", "enabled": enabled, "timeout_seconds": timeout}
            config = {"poll_interval_seconds": interval, "devices": {"NAS": entry}}
            with patch.object(Path, "read_text", return_value=json.dumps(config)):
                with self.assertRaises(ValueError):
                    devices.load_config()

    def test_config_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "devices.json"
            inventory = {"Router": "192.0.2.1"}
            path.write_text(json.dumps({"devices": inventory}))
            self.assertEqual(devices.load_config(path), ({"Router": devices.Device("192.0.2.1", 1)}, 0))
            for timeout in [3, 0, -1, True, 1.5, "5", 3601]:
                path.write_text(json.dumps({"devices": inventory, "timeout_seconds": timeout}))
                if timeout == 3:
                    self.assertEqual(devices.load_config(path), ({"Router": devices.Device("192.0.2.1", 3)}, 0))
                else:
                    with self.assertRaises(ValueError):
                        devices.load_config(path)
            for invalid in ["{", "[]", "{}", '{"devices":{"Router":"-c"}}']:
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    devices.load_config(path)

    @patch("monitor.subprocess.run")
    def test_custom_ping_timeout(self, run):
        for system, expected in [("Linux", "3"), ("Windows", "3000"), ("Darwin", "3000")]:
            with patch("monitor.platform.system", return_value=system):
                monitor.ping_device("192.0.2.1", 3)
            self.assertEqual(run.call_args.args[0][-2], expected)
            self.assertEqual(run.call_args.kwargs["timeout"], 7)

    @patch("main.load_config", side_effect=FileNotFoundError("missing file"))
    def test_missing_config(self, _load):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main.main(), 1)
        self.assertIn("missing file", errors.getvalue())

    def test_inventory_has_valid_ips(self):
        inventory, _ = devices.load_config()
        for device in inventory.values():
            ipaddress.ip_address(device.address)

    @patch("main.load_config", return_value=(
        {"Router": devices.Device("192.0.2.1", 3),
         "NAS": devices.Device("192.0.2.2", 3),
         "Printer": devices.Device("192.0.2.3", 3)}, 0
    ))
    @patch(
        "monitor.ping_device_with_response_time",
        side_effect=[(True, "0.12 ms"), (False, None), (True, "<1 ms")],
    )
    def test_main_reports_each_device_status_and_response_time(self, ping_device, _load):
        with tempfile.TemporaryDirectory() as folder:
            database_path = Path(folder) / "history.sqlite3"
            output = io.StringIO()
            with patch.object(main, "DATABASE_PATH", database_path):
                with contextlib.redirect_stdout(output):
                    main.main()

            with contextlib.closing(sqlite3.connect(database_path)) as connection:
                saved_results = connection.execute(
                    "SELECT device_name, address, online, response_time "
                    "FROM status_history ORDER BY device_name"
                ).fetchall()

        lines = [line.rstrip() for line in output.getvalue().splitlines()]
        self.assertIn("Router               192.0.2.1          online     0.12 ms", lines)
        self.assertIn("NAS                  192.0.2.2          offline    N/A", lines)
        self.assertIn("Printer              192.0.2.3          online     <1 ms", lines)
        self.assertEqual(
            lines[-3:],
            [
                f"{'Devices checked:':<18}{3:>3}",
                f"{'Online:':<18}{2:>3}",
                f"{'Offline:':<18}{1:>3}",
            ],
        )
        self.assertEqual(ping_device.call_count, 3)
        ping_device.assert_called_with("192.0.2.3", 3)
        self.assertEqual(
            saved_results,
            [
                ("NAS", "192.0.2.2", 0, None),
                ("Printer", "192.0.2.3", 1, "<1 ms"),
                ("Router", "192.0.2.1", 1, "0.12 ms"),
            ],
        )


class ReportPersistenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database_path = Path(folder.name) / "history.sqlite3"

    def test_saves_each_poll_with_utc_timestamp_and_status_history(self):
        config = {"Router": devices.Device("192.0.2.1", 3)}
        with patch("main.load_config", return_value=(config, 10)), patch(
            "monitor.ping_device_with_response_time",
            side_effect=[(True, "0.12 ms"), (False, None)],
        ), patch("main.time.sleep", side_effect=[None, KeyboardInterrupt]), patch.object(
            main, "DATABASE_PATH", self.database_path
        ), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main.main(), 0)

        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            reports = connection.execute(
                "SELECT id, completed_at_utc FROM reports ORDER BY id"
            ).fetchall()
            statuses = connection.execute(
                "SELECT report_id, device_name, address, online, response_time "
                "FROM status_history ORDER BY report_id"
            ).fetchall()

        self.assertEqual(len(reports), 2)
        for _report_id, completed_at in reports:
            timestamp = datetime.fromisoformat(completed_at)
            self.assertEqual(timestamp.tzinfo, timezone.utc)
        self.assertEqual(
            statuses,
            [
                (1, "Router", "192.0.2.1", 1, "0.12 ms"),
                (2, "Router", "192.0.2.1", 0, None),
            ],
        )

    def test_saves_empty_report_without_status_rows(self):
        with patch("main.load_config", return_value=({}, 0)), patch.object(
            main, "DATABASE_PATH", self.database_path
        ), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main.main(), 0)

        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 1)
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM status_history").fetchone()[0], 0
            )

    def test_creates_missing_database_and_tables_before_printing_report(self):
        config = {"Router": devices.Device("192.0.2.1", 3)}
        output = io.StringIO()
        with patch("main.load_config", return_value=(config, 0)), patch(
            "monitor.ping_device_with_response_time", return_value=(True, "0.12 ms")
        ), patch.object(main, "DATABASE_PATH", self.database_path), contextlib.redirect_stdout(
            output
        ):
            self.assertEqual(main.main(), 0)

        self.assertTrue(self.database_path.is_file())
        self.assertIn("Router", output.getvalue())
        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 1)
            self.assertEqual(
                connection.execute(
                    "SELECT device_name, address, online, response_time FROM status_history"
                ).fetchone(),
                ("Router", "192.0.2.1", 1, "0.12 ms"),
            )

    def test_creates_missing_tables_in_an_existing_empty_database(self):
        with contextlib.closing(sqlite3.connect(self.database_path)):
            pass

        main.save_report([], self.database_path)

        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            self.assertTrue({"reports", "status_history"}.issubset(tables))
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 1)

    def test_recreates_missing_reports_table_without_reusing_orphaned_status_ids(self):
        main.save_report([("Router", "192.0.2.1", True, "1 ms")], self.database_path)
        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("DROP TABLE reports")
            connection.commit()

        main.save_report([("Router", "192.0.2.1", False, None)], self.database_path)
        main.save_report([("Router", "192.0.2.1", True, "2 ms")], self.database_path)

        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            reports = connection.execute("SELECT id FROM reports ORDER BY id").fetchall()
            statuses = connection.execute(
                "SELECT report_id, online, response_time FROM status_history "
                "ORDER BY report_id"
            ).fetchall()
        self.assertEqual(reports, [(2,), (3,)])
        self.assertEqual(statuses, [(1, 1, "1 ms"), (2, 0, None), (3, 1, "2 ms")])

    def test_recreates_missing_status_table_and_index(self):
        main.save_report([("Router", "192.0.2.1", True, "1 ms")], self.database_path)
        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("DROP TABLE status_history")
            connection.commit()

        main.save_report([("Router", "192.0.2.1", False, None)], self.database_path)
        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT report_id, device_name, online FROM status_history"
                ).fetchall(),
                [(2, "Router", 0)],
            )
            connection.execute("DROP INDEX status_history_device")
            connection.commit()

        main.save_report([], self.database_path)
        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            self.assertIn(
                ("status_history_device",),
                connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                ).fetchall(),
            )

    def test_database_enables_foreign_keys(self):
        main.save_report([], self.database_path)

        connection = main.connect_database(self.database_path)
        try:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO status_history "
                    "(report_id, device_name, address, online) "
                    "VALUES (999, 'Orphan', '192.0.2.9', 1)"
                )
        finally:
            connection.close()

    def test_failed_status_insert_rolls_back_the_report_and_prior_statuses(self):
        main.save_report([], self.database_path)
        results = [
            ("Router", "192.0.2.1", True, "1 ms"),
            ("Router", "192.0.2.2", False, None),
        ]

        with self.assertRaises(sqlite3.IntegrityError):
            main.save_report(results, self.database_path)

        with contextlib.closing(sqlite3.connect(self.database_path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 1)
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM status_history").fetchone()[0], 0
            )

    def test_database_failure_returns_error_without_printing_unsaved_report(self):
        config = {"Router": devices.Device("192.0.2.1", 3)}
        output = io.StringIO()
        errors = io.StringIO()
        with patch("main.load_config", return_value=(config, 0)), patch.object(
            main, "DATABASE_PATH", self.database_path
        ), patch("main.save_report", side_effect=sqlite3.OperationalError("write failed")), (
            contextlib.redirect_stdout(output)
        ), contextlib.redirect_stderr(errors):
            self.assertEqual(main.main(), 1)

        self.assertEqual(output.getvalue(), "")
        self.assertIn("write failed", errors.getvalue())


class ReportSummaryTests(unittest.TestCase):
    def test_summary_for_no_devices(self):
        lines = report.generate_report([]).splitlines()

        self.assertEqual(
            lines[-3:],
            [
                f"{'Devices checked:':<18}{0:>3}",
                f"{'Online:':<18}{0:>3}",
                f"{'Offline:':<18}{0:>3}",
            ],
        )

    def test_summary_counts_larger_than_three_digits_are_not_truncated(self):
        results = [(f"Device {index}", "192.0.2.1", True, None) for index in range(1001)]
        lines = report.generate_report(results).splitlines()

        self.assertEqual(
            lines[-3:],
            [
                f"{'Devices checked:':<18}{1001:>3}",
                f"{'Online:':<18}{1001:>3}",
                f"{'Offline:':<18}{0:>3}",
            ],
        )


if __name__ == "__main__":
    unittest.main()