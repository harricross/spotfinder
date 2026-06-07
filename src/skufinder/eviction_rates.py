from __future__ import annotations

from pathlib import Path
import re
from typing import Any, cast

from azure.core.exceptions import AzureError
from azure.identity import DefaultAzureCredential
from azure.mgmt.resourcegraph import ResourceGraphClient
from azure.mgmt.resourcegraph.models import QueryRequest

from skufinder.cache import STALE_OK_TTL_SECONDS, hydrate, read_cache, write_cache
from skufinder.models import EvictionRate, ProviderMetadata


EVICTION_CACHE_KEY = "eviction_rates"

EVICTION_QUERY = """
SpotResources
| where type =~ 'microsoft.compute/skuspotevictionrate/location'
| project skuName = tolower(tostring(sku.name)), location = tolower(location), evictionRate = tostring(properties.evictionRate)
"""


def get_eviction_rates(
    subscription_id: str | None,
    cache_path: Path,
    ttl_seconds: int,
    refresh_cache: bool,
) -> tuple[list[EvictionRate], ProviderMetadata]:
    if not refresh_cache:
        cached, age = read_cache(cache_path, EVICTION_CACHE_KEY, ttl_seconds)
        if cached is not None:
            rates = hydrate(cached, EvictionRate)
            return rates, ProviderMetadata(
                "azure_resource_graph_eviction",
                live=False,
                cache_age_seconds=age,
                item_count=len(rates),
            )

    if subscription_id is None:
        cached, age = read_cache(cache_path, EVICTION_CACHE_KEY, STALE_OK_TTL_SECONDS)
        if cached is not None:
            rates = hydrate(cached, EvictionRate)
            return rates, ProviderMetadata(
                "azure_resource_graph_eviction",
                live=False,
                cache_age_seconds=age,
                item_count=len(rates),
                warning="Using cached eviction rates because no Azure subscription could be inferred.",
            )
        raise RuntimeError("Provide --subscription-id or sign in with Azure CLI so eviction potential can be fetched.")

    try:
        credential = DefaultAzureCredential(exclude_interactive_browser_credential=True, process_timeout=10)
        client = ResourceGraphClient(credential)
        request = QueryRequest(subscriptions=[subscription_id], query=EVICTION_QUERY)
        response = client.resources(request, connection_timeout=10, read_timeout=45)
        rows = cast(list[dict[str, Any]], list(response.data or []))
        rates = [_normalize_eviction_row(row) for row in rows]
        write_cache(cache_path, EVICTION_CACHE_KEY, rates)
        return rates, ProviderMetadata("azure_resource_graph_eviction", live=True, item_count=len(rates))
    except AzureError as exc:
        cached, age = read_cache(cache_path, EVICTION_CACHE_KEY, max(ttl_seconds, STALE_OK_TTL_SECONDS))
        if cached is not None:
            rates = hydrate(cached, EvictionRate)
            return rates, ProviderMetadata(
                "azure_resource_graph_eviction",
                live=False,
                cache_age_seconds=age,
                item_count=len(rates),
                warning=f"Using cached eviction rates after Azure error: {exc}",
            )
        raise


def _normalize_eviction_row(row: dict[str, Any]) -> EvictionRate:
    raw_rate = str(row.get("evictionRate", "")).strip()
    percent = _parse_percent(raw_rate)
    return EvictionRate(
        sku_name=str(row.get("skuName", "")).lower(),
        region=str(row.get("location", "")).lower(),
        eviction_rate_percent=percent,
        risk_band=_risk_band(raw_rate, percent),
        eviction_rate_label=_rate_label(raw_rate),
    )


def _rate_label(raw_rate: str) -> str | None:
    """Return a display label that preserves the full Azure band.

    ``eviction_rate_percent`` only carries the band's upper bound, so ``15-20`` and
    ``20+`` would both render as ``20``. Keeping the original band text lets callers
    tell "up to 20%" apart from "20%+".
    """
    cleaned = raw_rate.strip()
    if not cleaned:
        return None
    numbers = re.findall(r"\d+(?:\.\d+)?", cleaned)
    if not numbers:
        return cleaned
    if "+" in cleaned or ">" in cleaned:
        return f"{numbers[0]}%+"
    if len(numbers) >= 2:
        return f"{numbers[0]}-{numbers[1]}%"
    return f"{numbers[0]}%"


def _parse_percent(raw_rate: str) -> float | None:
    numbers = re.findall(r"\d+(?:\.\d+)?", raw_rate)
    if not numbers:
        return None
    return max(float(number) for number in numbers)


def _risk_band(raw_rate: str, percent: float | None) -> str:
    lowered = raw_rate.lower()
    if "low" in lowered:
        return "low"
    if "medium" in lowered:
        return "medium"
    if "high" in lowered:
        return "high"
    if percent is None:
        return "unknown"
    # ``percent`` is the upper bound of the Azure eviction band (see ``_parse_percent``),
    # so the safest band ``0-5%`` reports 5. Use ``<=`` here so that band maps to ``low``;
    # otherwise real Azure numeric data can never produce a ``low`` risk band.
    if percent <= 5:
        return "low"
    if percent <= 15:
        return "medium"
    return "high"
