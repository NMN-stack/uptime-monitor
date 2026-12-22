#!/usr/bin/env python3
"""A small, dependency-free website uptime monitor."""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class Site:
    name: str
    url: str


@dataclass(frozen=True)
class CheckResult:
    name: str
    url: str
    checked_at: str
    status: str
    status_code: int | None
    response_time_ms: int
    error: str | None = None


def load_sites(config_path: Path) -> list[Site]:
    """Load and validate sites from a JSON config file."""
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Config file not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {config_path}: {exc.msg}") from exc

    entries = data.get("sites") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError('Config must contain a non-empty "sites" list.')

    sites: list[Site] = []
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"Site #{index} must be an object.")
        name, url = entry.get("name"), entry.get("url")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Site #{index} needs a non-empty name.")
        if not isinstance(url, str) or urlparse(url).scheme not in {"http", "https"}:
            raise ValueError(f"Site #{index} needs a valid http(s) URL.")
        sites.append(Site(name=name.strip(), url=url.strip()))
    return sites


def check_site(site: Site, timeout: float) -> CheckResult:
    """Request one site and return a record whether it is up or down."""
    started = time.perf_counter()
    checked_at = datetime.now(timezone.utc).isoformat()
    request = Request(site.url, headers={"User-Agent": "uptime-monitor/1.0"})

    try:
        with urlopen(request, timeout=timeout) as response:  # nosec B310 - URLs are user configuration
            status_code = response.status
        elapsed = int((time.perf_counter() - started) * 1000)
        status = "up" if 200 <= status_code < 400 else "down"
        return CheckResult(
            name=site.name,
            url=site.url,
            checked_at=checked_at,
            status=status,
            status_code=status_code,
            response_time_ms=elapsed,
            error=None if status == "up" else f"HTTP {status_code}",
        )
    except HTTPError as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        return CheckResult(site.name, site.url, checked_at, "down", exc.code, elapsed, f"HTTP {exc.code}")
    except (URLError, TimeoutError, OSError) as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        return CheckResult(site.name, site.url, checked_at, "down", None, elapsed, str(exc.reason if isinstance(exc, URLError) else exc))


def run_checks(sites: list[Site], timeout: float) -> list[CheckResult]:
    """Check sites concurrently while preserving the config-file order."""
    results: list[CheckResult | None] = [None] * len(sites)
    with ThreadPoolExecutor(max_workers=min(10, len(sites))) as executor:
        pending = {executor.submit(check_site, site, timeout): index for index, site in enumerate(sites)}
        for future in as_completed(pending):
            results[pending[future]] = future.result()
    return [result for result in results if result is not None]


def read_history(history_path: Path) -> list[dict[str, Any]]:
    if not history_path.exists():
        return []
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid history file {history_path}: {exc.msg}") from exc
    if not isinstance(data, list):
        raise ValueError("History must be a JSON list.")
    return data


def append_history(history_path: Path, results: list[CheckResult], limit: int = 1_000) -> None:
    """Append checks using a replace operation so a partial write is avoided."""
    history = read_history(history_path)
    history.extend(asdict(result) for result in results)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = history_path.with_suffix(history_path.suffix + ".tmp")
    temporary_path.write_text(json.dumps(history[-limit:], indent=2) + "\n", encoding="utf-8")
    temporary_path.replace(history_path)


def render_results(results: list[CheckResult]) -> str:
    rows = ["NAME                 STATUS  CODE  TIME", "-" * 48]
    for result in results:
        code = str(result.status_code) if result.status_code is not None else "-"
        rows.append(f"{result.name[:20]:20} {result.status.upper():6}  {code:4}  {result.response_time_ms} ms")
        if result.error and result.status == "down":
            rows.append(f"  {result.error}")
    return "\n".join(rows)


def render_report(history: list[dict[str, Any]]) -> str:
    if not history:
        return "No checks recorded yet. Run the check command first."

    by_url: dict[str, list[dict[str, Any]]] = {}
    for result in history:
        if isinstance(result, dict) and isinstance(result.get("url"), str):
            by_url.setdefault(result["url"], []).append(result)

    rows = ["NAME                 UPTIME     AVG TIME  LAST STATUS", "-" * 59]
    for records in by_url.values():
        latest = records[-1]
        up_count = sum(record.get("status") == "up" for record in records)
        timings = [record.get("response_time_ms") for record in records if isinstance(record.get("response_time_ms"), int)]
        average = round(sum(timings) / len(timings)) if timings else 0
        uptime = 100 * up_count / len(records)
        name = str(latest.get("name", latest["url"]))
        rows.append(f"{name[:20]:20} {uptime:6.1f}%   {average:5} ms  {str(latest.get('status', '?')).upper()}")
    return "\n".join(rows)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check websites and keep a local uptime history.")
    subcommands = parser.add_subparsers(dest="command", required=True)

    check = subcommands.add_parser("check", help="check every site in a config file")
    check.add_argument("--config", type=Path, default=Path("sites.json"), help="JSON file containing sites")
    check.add_argument("--history", type=Path, default=Path("data/history.json"), help="where results are stored")
    check.add_argument("--timeout", type=float, default=10.0, help="request timeout in seconds")

    report = subcommands.add_parser("report", help="summarize stored results")
    report.add_argument("--history", type=Path, default=Path("data/history.json"), help="history file to read")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    try:
        if arguments.command == "check":
            if arguments.timeout <= 0:
                raise ValueError("Timeout must be greater than zero.")
            results = run_checks(load_sites(arguments.config), arguments.timeout)
            append_history(arguments.history, results)
            print(render_results(results))
            return 0 if all(result.status == "up" for result in results) else 1
        print(render_report(read_history(arguments.history)))
        return 0
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
