from skufinder.cache import write_cache
from skufinder.eviction_rates import _normalize_eviction_row, get_eviction_rates
from skufinder.models import EvictionRate


def test_normalize_eviction_row_parses_percent():
    rate = _normalize_eviction_row({"skuName": "Standard_D4s_v5", "location": "EastUS", "evictionRate": "5-10%"})

    assert rate.sku_name == "standard_d4s_v5"
    assert rate.region == "eastus"
    assert rate.eviction_rate_percent == 10.0
    assert rate.risk_band == "medium"


def test_normalize_eviction_row_bands_cover_full_azure_range():
    expected = {
        "0-5": "low",
        "5-10": "medium",
        "10-15": "medium",
        "15-20": "high",
        "20+": "high",
    }
    for band, risk in expected.items():
        rate = _normalize_eviction_row({"skuName": "x", "location": "eastus", "evictionRate": band})
        assert rate.risk_band == risk, band


def test_normalize_eviction_row_preserves_band_label():
    upper = _normalize_eviction_row({"skuName": "x", "location": "eastus", "evictionRate": "15-20"})
    plus = _normalize_eviction_row({"skuName": "x", "location": "eastus", "evictionRate": "20+"})

    assert upper.eviction_rate_label == "15-20%"
    assert plus.eviction_rate_label == "20%+"
    # Both share the same numeric upper bound, so only the label distinguishes them.
    assert upper.eviction_rate_percent == plus.eviction_rate_percent == 20.0


def test_normalize_eviction_row_handles_low_label():
    rate = _normalize_eviction_row({"skuName": "Standard_D4s_v5", "location": "EastUS", "evictionRate": "Low"})

    assert rate.eviction_rate_percent is None
    assert rate.risk_band == "low"


def test_get_eviction_rates_uses_cache_without_subscription(tmp_path):
    cache_path = tmp_path / "cache.json"
    write_cache(cache_path, "eviction_rates", [EvictionRate("standard_d4s_v5", "eastus", 10.0, "medium")])

    rates, metadata = get_eviction_rates(None, cache_path, ttl_seconds=300, refresh_cache=False)

    assert rates[0].sku_name == "standard_d4s_v5"
    assert not metadata.live
    assert metadata.cache_age_seconds is not None
