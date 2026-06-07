from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from skufinder.cache import STALE_OK_TTL_SECONDS, hydrate, read_cache, write_cache
from skufinder.models import ProviderMetadata, SpotPrice


PRICES_URL = "https://prices.azure.com/api/retail/prices"
PRICE_CACHE_KEY = "spot_prices"


def get_spot_prices(
    cache_path: Path,
    ttl_seconds: int,
    refresh_cache: bool,
    timeout: float = 60.0,
) -> tuple[list[SpotPrice], ProviderMetadata]:
    if not refresh_cache:
        cached, age = read_cache(cache_path, PRICE_CACHE_KEY, ttl_seconds)
        if cached is not None:
            prices = _positive_prices(hydrate(cached, SpotPrice))
            return prices, ProviderMetadata(
                "azure_retail_prices",
                live=False,
                cache_age_seconds=age,
                item_count=len(prices),
            )

    filter_query = (
        "serviceName eq 'Virtual Machines' and priceType eq 'Consumption' "
        "and currencyCode eq 'USD' and contains(skuName, 'Spot')"
    )
    url = f"{PRICES_URL}?$filter={quote(filter_query)}"
    prices: list[SpotPrice] = []
    try:
        with httpx.Client(timeout=timeout) as client:
            while url:
                response = client.get(url)
                response.raise_for_status()
                payload = response.json()
                prices.extend(_normalize_price(item) for item in payload.get("Items", []) if _is_spot_price(item))
                url = payload.get("NextPageLink")
    except httpx.HTTPError as exc:
        cached, age = read_cache(cache_path, PRICE_CACHE_KEY, STALE_OK_TTL_SECONDS)
        if cached is not None:
            prices = _positive_prices(hydrate(cached, SpotPrice))
            return prices, ProviderMetadata(
                "azure_retail_prices",
                live=False,
                cache_age_seconds=age,
                item_count=len(prices),
                warning=f"Using cached Spot prices after Retail Prices API error: {exc}",
            )
        raise
    prices = _positive_prices(prices)
    write_cache(cache_path, PRICE_CACHE_KEY, prices)
    return prices, ProviderMetadata("azure_retail_prices", live=True, item_count=len(prices))


def _is_spot_price(item: dict[str, Any]) -> bool:
    text = " ".join(str(item.get(field, "")) for field in ("skuName", "meterName", "productName"))
    return "spot" in text.lower() and item.get("unitOfMeasure", "").lower() in {"1 hour", "1/hour"}


def _normalize_price(item: dict[str, Any]) -> SpotPrice:
    sku_name = str(item.get("armSkuName") or item.get("skuName") or "").lower()
    return SpotPrice(
        sku_name=sku_name,
        region=str(item.get("armRegionName") or item.get("location") or "").lower(),
        usd_per_hour=float(item.get("unitPrice") or item.get("retailPrice") or 0.0),
        currency=str(item.get("currencyCode") or "USD"),
        meter_name=item.get("meterName"),
        product_name=item.get("productName"),
        os_type=_os_type(item),
    )


def _os_type(item: dict[str, Any]) -> str:
    text = " ".join(str(item.get(field, "")) for field in ("productName", "meterName", "skuName")).lower()
    return "windows" if "windows" in text else "linux"


def _positive_prices(prices: list[SpotPrice]) -> list[SpotPrice]:
    return [price for price in prices if price.usd_per_hour > 0]
