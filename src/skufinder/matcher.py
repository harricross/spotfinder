from __future__ import annotations

from skufinder.models import EvictionRate, SpotPrice, SpotQuery, SpotResult, VmSku


RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "unknown": 3}
REGION_GROUP_ORDER = {"EMEA": 0, "North America": 1, "Rest of World": 2}
HIGH_DEMAND_REGIONS = {
    "centralus",
    "eastus",
    "eastus2",
    "northeurope",
    "southcentralus",
    "uksouth",
    "westeurope",
    "westus2",
    "westus3",
}
LOW_DEMAND_REGION_PREFIXES = (
    "austria",
    "brazil",
    "centralindia",
    "italy",
    "norway",
    "poland",
    "southafrica",
    "sweden",
)
SPECIALIZED_SKU_PREFIXES = ("standard_h", "standard_l", "standard_m", "standard_n")

EMEA_PREFIXES = (
    "austria",
    "belgium",
    "denmark",
    "europe",
    "france",
    "germany",
    "israel",
    "italy",
    "norway",
    "poland",
    "qatar",
    "southafrica",
    "spain",
    "sweden",
    "switzerland",
    "uae",
    "uk",
)
NORTH_AMERICA_PREFIXES = (
    "canada",
    "centralus",
    "eastus",
    "northcentralus",
    "southcentralus",
    "westcentralus",
    "westus",
)


def find_matches(
    query: SpotQuery,
    skus: list[VmSku],
    prices: list[SpotPrice],
    eviction_rates: list[EvictionRate],
) -> list[SpotResult]:
    prices_by_key = _cheapest_prices_by_key(query, prices)
    eviction_by_key = {(rate.sku_name.lower(), rate.region.lower()): rate for rate in eviction_rates}
    results: list[SpotResult] = []

    for sku in skus:
        if not _sku_matches(query, sku):
            continue
        key = (sku.name.lower(), sku.region.lower())
        price = prices_by_key.get(key)
        if price is None or price.usd_per_hour <= 0 or price.usd_per_hour > query.max_price_usd_hour:
            continue
        eviction = eviction_by_key.get(key)
        risk_band = eviction.risk_band if eviction else heuristic_eviction_risk(sku)
        risk_source = "azure_resource_graph" if eviction else "heuristic"
        headroom = round(query.max_price_usd_hour - price.usd_per_hour, 6)
        headroom_percent = round((headroom / query.max_price_usd_hour) * 100, 4)
        results.append(
            SpotResult(
                region_group=region_group(sku.region),
                region=sku.region,
                sku_name=sku.name,
                vcpus=sku.vcpus,
                memory_gib=sku.memory_gib,
                temp_disk_gib=sku.temp_disk_gib,
                architecture=sku.architecture,
                os_type=price.os_type,
                current_price_usd_hour=price.usd_per_hour,
                max_price_usd_hour=query.max_price_usd_hour,
                headroom_usd_hour=headroom,
                headroom_percent=headroom_percent,
                eviction_rate_percent=eviction.eviction_rate_percent if eviction else None,
                eviction_rate_label=eviction.eviction_rate_label if eviction else None,
                eviction_risk_band=risk_band,
                eviction_risk_source=risk_source,
            )
        )

    return _top_by_region_group(results, query.top)


def _cheapest_prices_by_key(query: SpotQuery, prices: list[SpotPrice]) -> dict[tuple[str, str], SpotPrice]:
    """Index prices by (sku, region), keeping the cheapest entry for the requested OS.

    Azure Retail Prices returns separate Linux and Windows Spot meters for the same
    ARM SKU and region. Filtering by OS first, then keeping the minimum price, makes
    the selected price both OS-correct and deterministic regardless of API page order.
    """
    wanted_os = query.os_type.value
    cheapest: dict[tuple[str, str], SpotPrice] = {}
    for price in prices:
        if price.currency.upper() != "USD":
            continue
        if price.os_type != wanted_os:
            continue
        key = (price.sku_name.lower(), price.region.lower())
        current = cheapest.get(key)
        if current is None or price.usd_per_hour < current.usd_per_hour:
            cheapest[key] = price
    return cheapest


def _sku_matches(query: SpotQuery, sku: VmSku) -> bool:
    if not query.include_unavailable and not sku.available:
        return False
    if sku.vcpus < query.min_vcpus:
        return False
    if sku.memory_gib < query.min_memory_gib:
        return False
    if query.min_temp_disk_gib is not None and sku.temp_disk_gib < query.min_temp_disk_gib:
        return False
    if query.architecture is not None and (sku.architecture or "").lower() != query.architecture.value.lower():
        return False
    return True


def _top_by_region_group(results: list[SpotResult], top: int) -> list[SpotResult]:
    selected: list[SpotResult] = []
    sorted_results = sorted(results, key=_sort_key)
    for group in REGION_GROUP_ORDER:
        selected.extend([result for result in sorted_results if result.region_group == group][:top])
    return selected


def _sort_key(item: SpotResult) -> tuple[float, int, float, str, str]:
    return (
        item.current_price_usd_hour,
        RISK_ORDER.get(item.eviction_risk_band, RISK_ORDER["unknown"]),
        -item.headroom_percent,
        item.region,
        item.sku_name,
    )


def region_group(region: str) -> str:
    normalized = region.lower().replace(" ", "")
    if normalized.startswith(EMEA_PREFIXES) or "europe" in normalized:
        return "EMEA"
    if normalized.startswith(NORTH_AMERICA_PREFIXES):
        return "North America"
    return "Rest of World"


def heuristic_eviction_risk(sku: VmSku) -> str:
    normalized_region = sku.region.lower().replace(" ", "")
    normalized_name = sku.name.lower()
    score = 1

    if normalized_region in HIGH_DEMAND_REGIONS:
        score += 1
    if normalized_region.startswith(LOW_DEMAND_REGION_PREFIXES):
        score -= 1

    if normalized_name.startswith(SPECIALIZED_SKU_PREFIXES):
        score += 1
    if normalized_name.startswith("standard_b"):
        score -= 1

    if sku.vcpus >= 64 or sku.memory_gib >= 256:
        score += 1
    elif sku.vcpus <= 8 and sku.memory_gib <= 32:
        score -= 1

    if score <= 0:
        return "low"
    if score == 1:
        return "medium"
    return "high"
