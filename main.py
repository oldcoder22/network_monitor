import sys
import time

import monitor
from devices import CONFIG_PATH, load_config
from report import generate_report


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
            print(generate_report(results), flush=True)
            if not interval or not devices:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
