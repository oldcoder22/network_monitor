import sys

import monitor
from devices import CONFIG_PATH, load_config
from report import generate_report


def main() -> int:
    try:
        devices, timeout = load_config()
    except (OSError, ValueError) as exc:
        print(f"Cannot load {CONFIG_PATH}: {exc}", file=sys.stderr)
        return 1

    results = []
    for name, address in devices.items():
        reachable, latency = monitor.ping_device_with_response_time(address, timeout)
        results.append((name, address, reachable, latency))
    print(generate_report(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
