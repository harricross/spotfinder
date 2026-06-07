from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import signal
from typing import Annotated

import typer
from rich.console import Console

from skufinder.azure_skus import get_vm_skus
from skufinder.cache import default_cache_path
from skufinder.eviction_rates import get_eviction_rates
from skufinder.matcher import find_matches
from skufinder.models import Architecture, OsType, OutputFormat, SpotQuery, SpotResponse
from skufinder.output import render_response
from skufinder.prices import get_spot_prices
from skufinder.subscription import resolve_subscription_id


app = typer.Typer(help="Find cost-effective Azure Spot VM sizes across regions.")
console = Console(stderr=True)


@app.callback()
def main() -> None:
    """Find cost-effective Azure Spot VM sizes across regions."""


@app.command()
def spot(
    min_vcpus: Annotated[int, typer.Option(min=1, help="Minimum vCPU count.")],
    min_memory_gib: Annotated[float, typer.Option(min=0.1, help="Minimum memory in GiB.")],
    max_price_usd_hour: Annotated[float, typer.Option(min=0.000001, help="Maximum Spot price in USD/hour.")],
    min_temp_disk_gib: Annotated[float | None, typer.Option(min=0.0, help="Minimum temporary disk in GiB.")] = None,
    architecture: Annotated[Architecture | None, typer.Option(help="CPU architecture filter.")] = None,
    windows: Annotated[bool, typer.Option(help="Price Windows Spot VMs instead of the default Linux.")] = False,
    subscription_id: Annotated[str | None, typer.Option(help="Azure subscription ID. Defaults to Azure CLI account.")] = None,
    output: Annotated[OutputFormat, typer.Option(help="Output format.")] = OutputFormat.TABLE,
    top: Annotated[int, typer.Option(min=1, help="Maximum rows to return per region group.")] = 5,
    include_unavailable: Annotated[bool, typer.Option(help="Include region-restricted SKUs.")] = False,
    refresh_cache: Annotated[bool, typer.Option(help="Bypass cache where possible.")] = False,
    cache_path: Annotated[Path, typer.Option(help="Cache file path.")] = default_cache_path(),
    sku_cache_ttl_seconds: Annotated[int, typer.Option(min=0, help="SKU metadata cache TTL. Use 0 to disable cache reads.")] = 86_400,
    price_cache_ttl_seconds: Annotated[int, typer.Option(min=0, help="Spot pricing cache TTL. Use 0 to disable cache reads.")] = 300,
    eviction_cache_ttl_seconds: Annotated[int, typer.Option(min=0, help="Eviction potential cache TTL. Use 0 to disable cache reads.")] = 300,
    sku_timeout_seconds: Annotated[int, typer.Option(min=1, help="Maximum seconds to wait for live Azure SKU metadata.")] = 120,
) -> None:
    """Find cost-effective Azure Spot VM sizes across regions."""
    query = SpotQuery(
        min_vcpus=min_vcpus,
        min_memory_gib=min_memory_gib,
        max_price_usd_hour=max_price_usd_hour,
        min_temp_disk_gib=min_temp_disk_gib,
        architecture=architecture,
        include_unavailable=include_unavailable,
        top=top,
        os_type=OsType.WINDOWS if windows else OsType.LINUX,
    )
    warnings: list[str] = []
    metadata = []
    with console.status("Resolving Azure subscription...", spinner="dots"):
        resolved_subscription = resolve_subscription_id(subscription_id)

    with console.status("Fetching current Azure Spot prices...", spinner="dots"):
        prices, price_metadata = get_spot_prices(cache_path, price_cache_ttl_seconds, refresh_cache)
    with console.status("Fetching Azure VM SKU metadata...", spinner="dots"):
        try:
            with _time_limit(sku_timeout_seconds):
                skus, sku_metadata = get_vm_skus(resolved_subscription, cache_path, sku_cache_ttl_seconds, refresh_cache)
        except TimeoutError as exc:
            console.print(
                "[red]error:[/red] Azure VM SKU metadata did not return before "
                f"--sku-timeout-seconds={sku_timeout_seconds}. Try again with a higher value, "
                "or rerun after a cache has been created."
            )
            raise typer.Exit(1) from exc
    with console.status("Fetching Azure Spot eviction potential...", spinner="dots"):
        try:
            eviction_rates, eviction_metadata = get_eviction_rates(
                resolved_subscription,
                cache_path,
                eviction_cache_ttl_seconds,
                refresh_cache,
            )
        except Exception as exc:  # noqa: BLE001 - CLI should still return price results if risk data fails.
            eviction_rates = []
            eviction_metadata = None
            warnings.append(f"Eviction potential unavailable: {exc}")
    if not eviction_rates:
        warnings.append(
            "Azure Resource Graph returned no Spot eviction records; using heuristic eviction risk for candidates."
        )

    metadata.extend([sku_metadata, price_metadata])
    if eviction_metadata is not None:
        metadata.append(eviction_metadata)
    if refresh_cache:
        for item in metadata:
            if item.item_count == 0:
                warnings.append(f"Refresh check: {item.source} returned 0 records.")

    results = find_matches(query, skus, prices, eviction_rates)
    if not results:
        warnings.append("No matching Spot VM prices found for the requested constraints.")

    render_response(SpotResponse(query=query, results=results, warnings=warnings, metadata=metadata), output.value)


@contextmanager
def _time_limit(seconds: int):
    def handle_timeout(signum, frame):  # noqa: ARG001
        raise TimeoutError

    previous_handler = signal.signal(signal.SIGALRM, handle_timeout)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)


if __name__ == "__main__":
    app()
