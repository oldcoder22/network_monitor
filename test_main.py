import contextlib
import io
import ipaddress
import json
import tempfile
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import devices
import main
import monitor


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
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.main()

        lines = [line.rstrip() for line in output.getvalue().splitlines()]
        self.assertIn("Router               192.0.2.1          online     0.12 ms", lines)
        self.assertIn("NAS                  192.0.2.2          offline    N/A", lines)
        self.assertIn("Printer              192.0.2.3          online     <1 ms", lines)
        self.assertEqual(lines[-3:], ["Devices checked:      3", "Online:               2", "Offline:              1"])
        self.assertEqual(ping_device.call_count, 3)
        ping_device.assert_called_with("192.0.2.3", 3)


if __name__ == "__main__":
    unittest.main()