def generate_report(results: list[tuple[str, str, bool, str | None]]) -> str:
    width = max([20] + [len(name) for name, *_ in results])
    rule = "-" * (width + 48)
    lines = [
        "Home Network Monitor",
        rule,
        f"{'Device':<{width}} {'IP Address':<18} {'Status':<10} Response Time",
        rule,
    ]
    online = 0
    for name, address, reachable, latency in results:
        status = "online" if reachable else "offline"
        online += reachable
        lines.append(f"{name:<{width}} {address:<18} {status:<10} {latency or 'N/A'}")

    lines.append(rule)
    summary = {
        "Devices checked:": len(results),
        "Online:": online,
        "Offline:": len(results) - online,
    }
    for label, count in summary.items():
        lines.append(f"{label:<18}{count:>3}")
    return "\n".join(lines)
