# Home Network Monitor

Run a single check of your home devices and print a table of IP addresses,
reachability, response times, and totals.

## Run

Use Python 3.14 or newer with the system `ping` command on your PATH.
No third-party Python packages are required. Review the addresses in
`devices.json`, then run this command from the project directory.

```bash
python main.py
```

To save a report, run `python main.py > report.txt`.

## Configure devices

Edit `devices.json` beside `main.py`. For example,

```json
{
  "timeout_seconds": 2,
  "devices": {
    "Router": "192.168.0.1",
    "Printer": "192.168.0.25"
  }
}
```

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

## Development

`main.py` coordinates the run. `devices.py` loads and validates the configuration,
`monitor.py` runs ping, and `report.py` formats the results.

Run `python -m unittest` to test without contacting network devices.
