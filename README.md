# Home Network Monitor

Check the status of your home devices and print a table of IP addresses,
reachability, response times, and totals.

## Run

Use Python 3.14 or newer with the system `ping` command on your PATH.
No third-party Python packages are required.

Before the first run, set up your device list in the project directory.

1. Rename `sample_devices.json` to `devices.json` beside `main.py`. If you
   already have a personal `devices.json`, keep it and skip this step.
2. Edit `devices.json` to replace the sample names and IPv4 addresses with
   those of your own devices. Add or remove entries as needed.

Run the monitor from the project directory.

```bash
python main.py
```

To save a report, run `python main.py > report.txt`.

## Configure devices

Edit `devices.json` beside `main.py`. For example,

```json
{
  "poll_interval_seconds": 60,
  "timeout_seconds": 2,
  "devices": {
    "Router": "192.168.0.1",
    "Printer": {"address": "192.168.0.25", "enabled": false, "timeout_seconds": 5}
  }
}
```

The first check runs immediately. Set `poll_interval_seconds` to the number of whole
seconds to wait after each report. Zero or omission runs once. Press Ctrl+C to
stop repeated polling. Restart the monitor to apply configuration changes.

Devices default to enabled. Set `enabled` to false to skip a device and exclude
it from totals. If all devices are disabled, the monitor prints one empty report
and exits. A device can override the global `timeout_seconds` as shown above.

Use a unique, nonblank name and an IPv4 address for each device. Include at
least one device. The optional reply timeout defaults to 1 second and accepts
whole seconds from 1 to 3600. The monitor sends one ping per device in order.
It allows four extra seconds for the ping process to start and finish.

## Interpret the report

An online device replied successfully. Offline means the check failed or
timed out. Sleeping devices and firewalls can block replies. If the system
cannot launch ping, the monitor prints a warning and marks the check offline.
`N/A` means no response time was available. Missing or invalid configuration
stops the run with an error and exit code 1.

## Status history

Each completed report is saved to `status_history.sqlite3` beside `main.py`
before it is printed. The database, history tables, and device-history index
are created automatically when missing. The database stores a UTC completion
timestamp for each report, including empty reports, and one status row per
device with its name, address, online status, and response time. Recreating a
missing database or table cannot recover records that were deleted; surviving
status rows are not attached to newly created reports. If the history cannot
be saved, the monitor reports the database error to stderr, exits with code 1,
and does not print the unsaved report.

## Development

`main.py` coordinates the run. `devices.py` loads and validates the configuration,
`monitor.py` runs ping, and `report.py` formats the results.

Run `python -m unittest` to test without contacting network devices.
