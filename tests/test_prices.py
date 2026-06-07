from skufinder.cache import write_cache
from skufinder.models import SpotPrice
from skufinder.prices import _is_spot_price, _normalize_price, _os_type, _positive_prices, get_spot_prices


def test_normalize_spot_price():
    item = {
        "armSkuName": "Standard_D4s_v5",
        "armRegionName": "EastUS",
        "unitPrice": 0.123,
        "currencyCode": "USD",
        "unitOfMeasure": "1 Hour",
        "skuName": "D4s v5 Spot",
    }

    price = _normalize_price(item)

    assert _is_spot_price(item)
    assert price.sku_name == "standard_d4s_v5"
    assert price.region == "eastus"
    assert price.usd_per_hour == 0.123
    assert price.os_type == "linux"


def test_normalize_price_detects_windows():
    item = {
        "armSkuName": "Standard_D4s_v5",
        "armRegionName": "EastUS",
        "unitPrice": 0.45,
        "productName": "Virtual Machines DSv5 Series Windows",
        "skuName": "D4s v5 Spot",
    }

    assert _normalize_price(item).os_type == "windows"


def test_os_type_defaults_to_linux():
    assert _os_type({"productName": "Virtual Machines DSv5 Series", "meterName": "D4s v5 Spot"}) == "linux"


def test_get_spot_prices_uses_cache(tmp_path):
    cache_path = tmp_path / "cache.json"
    write_cache(cache_path, "spot_prices", [SpotPrice("standard_d4s_v5", "eastus", 0.123)])

    prices, metadata = get_spot_prices(cache_path, ttl_seconds=300, refresh_cache=False)

    assert prices[0].sku_name == "standard_d4s_v5"
    assert prices[0].usd_per_hour == 0.123
    assert not metadata.live
    assert metadata.cache_age_seconds is not None


def test_positive_prices_filters_zero_values():
    prices = _positive_prices(
        [
            SpotPrice("standard_d4s_v5", "eastus", 0.123),
            SpotPrice("standard_m64bs_v4", "eastus", 0.0),
        ]
    )

    assert [price.sku_name for price in prices] == ["standard_d4s_v5"]
