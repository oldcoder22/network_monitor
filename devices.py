import json
from dataclasses import dataclass
from ipaddress import IPv4Address
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("devices.json")


@dataclass(frozen=True)
class Device:
    address: str
    timeout_seconds: int


def validate_timeout(value: int) -> int:
    if type(value) is not int or not 1 <= value <= 3600:
        raise ValueError("timeout_seconds must be an integer from 1 to 3600")
    return value


def load_config(path: Path = CONFIG_PATH) -> tuple[dict[str, Device], int]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Expected a JSON object")
    timeout = validate_timeout(config.get("timeout_seconds", 1))
    interval = config.get("poll_interval_seconds", 0)
    if type(interval) is not int or not 0 <= interval <= 2147483647:
        raise ValueError("poll_interval_seconds must be an integer from 0 to 2147483647")

    devices = config.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ValueError("devices must map at least one name to an IPv4 address")
    active = {}
    for name, entry in devices.items():
        if not name.strip() or not name.isprintable():
            raise ValueError("Device names must be printable and nonblank")
        if isinstance(entry, str):
            entry = {"address": entry}
        if not isinstance(entry, dict):
            raise ValueError(f"Expected an address or device object for {name}")
        enabled = entry.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"enabled must be true or false for {name}")
        address = entry.get("address")
        try:
            IPv4Address(str(address))
            device_timeout = validate_timeout(entry.get("timeout_seconds", timeout))
        except ValueError as exc:
            raise ValueError(f"Invalid settings for {name}: {exc}") from exc
        if enabled:
            active[name] = Device(address, device_timeout)
    return active, interval
