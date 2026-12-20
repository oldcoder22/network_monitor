import platform
import re
import subprocess
import sys


def ping_device_with_response_time(address: str, timeout_seconds: int = 1) -> tuple[bool, str | None]:
    if not address or address.startswith("-"):
        return False, None

    system = platform.system()
    if system == "Windows":
        command = ["ping", "-n", "1", "-w", str(timeout_seconds * 1000), address]
    elif system == "Darwin":
        command = ["ping", "-c", "1", "-W", str(timeout_seconds * 1000), address]
    else:
        command = ["ping", "-c", "1", "-W", str(timeout_seconds), address]

    try:
        # Allow for process startup and cleanup beyond the reply deadline.
        result = subprocess.run(
            command, capture_output=True, check=False,
            timeout=timeout_seconds + 4, text=True,
        )
    except OSError as exc:
        print(f"Cannot run ping for {address}: {exc}", file=sys.stderr)
        return False, None
    except subprocess.TimeoutExpired:
        return False, None

    if result.returncode != 0:
        return False, None

    output = "\n".join(
        part for part in (result.stdout, result.stderr) if isinstance(part, str)
    )
    match = re.search(r"\btime\s*(<|=)\s*(\d+(?:\.\d+)?)\s*ms\b", output, re.IGNORECASE)
    if match is None:
        return True, None

    operator, value = match.groups()
    response_time = f"<{value} ms" if operator == "<" else f"{value} ms"
    return True, response_time


def ping_device(address: str, timeout_seconds: int = 1) -> bool:
    online, _response_time = ping_device_with_response_time(address, timeout_seconds)
    return online
