import json
from ipaddress import IPv4Address
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("devices.json")


def load_config(path: Path = CONFIG_PATH) -> tuple[dict[str, str], int]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Expected a JSON object")
    timeout = config.get("timeout_seconds", 1)
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("timeout_seconds must be an integer from 1 to 3600")

    devices = config.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ValueError("devices must map at least one name to an IPv4 address")
    for name, address in devices.items():
        if not name.strip() or not name.isprintable():
            raise ValueError("Device names must be printable and nonblank")
        try:
            IPv4Address(str(address))
        except ValueError as exc:
            raise ValueError(f"Invalid IPv4 address for {name}: {address!r}") from exc
    return devices, timeout
