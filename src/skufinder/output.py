from __future__ import annotations

import json

from rich.console import Console
from rich.table import Table

from skufinder.models import SpotResponse, SpotResult


def render_response(response: SpotResponse, output_format: str) -> None:
    if output_format == "json":
        Console().print_json(json.dumps(response.to_dict(), default=str))
        return
    _render_table(response)


def _render_table(response: SpotResponse) -> None:
    console = Console()
    for warning in response.warnings:
        console.print(f"[yellow]warning:[/yellow] {warning}")
    for item in response.metadata:
        count = f" items={item.item_count}" if item.item_count is not None else ""
        if not item.live:
            age = f" age={item.cache_age_seconds:.0f}s" if item.cache_age_seconds is not None else ""
            console.print(f"[yellow]warning:[/yellow] using cached {item.source}{age}{count}")
        elif count:
            console.print(f"[dim]refreshed {item.source}{count}[/dim]")
        if item.warning:
            console.print(f"[yellow]warning:[/yellow] {item.warning}")

    table = Table(title="Azure Spot VM candidates")
    table.add_column("Group")
    table.add_column("Region")
    table.add_column("Size")
    table.add_column("vCPU", justify="right")
    table.add_column("Mem GiB", justify="right")
    table.add_column("Temp GiB", justify="right")
    table.add_column("Arch")
    table.add_column("OS")
    table.add_column("$/hr", justify="right")
    table.add_column("Headroom", justify="right")
    table.add_column("Headroom %", justify="right")
    table.add_column("Evict %", justify="right")
    table.add_column("Risk")
    table.add_column("Risk Source")

    for result in response.results:
        table.add_row(
            result.region_group,
            result.region,
            result.sku_name,
            str(result.vcpus),
            f"{result.memory_gib:g}",
            f"{result.temp_disk_gib:g}",
            result.architecture or "unknown",
            result.os_type,
            f"{result.current_price_usd_hour:.5f}",
            f"{result.headroom_usd_hour:.5f}",
            f"{result.headroom_percent:.1f}%",
            _eviction_display(result),
            result.eviction_risk_band,
            result.eviction_risk_source,
        )
    console.print(table)


def _eviction_display(result: SpotResult) -> str:
    if result.eviction_rate_label is not None:
        return result.eviction_rate_label
    if result.eviction_rate_percent is None:
        return "unknown"
    return f"{result.eviction_rate_percent:g}%"
