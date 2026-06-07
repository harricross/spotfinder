from skufinder.matcher import find_matches, heuristic_eviction_risk, region_group
from skufinder.models import Architecture, EvictionRate, OsType, SpotPrice, SpotQuery, VmSku


def test_find_matches_defaults_to_linux_and_picks_cheapest():
    query = SpotQuery(min_vcpus=1, min_memory_gib=1, max_price_usd_hour=10)
    skus = [VmSku("standard_d4s_v5", "eastus", 4, 16, 75, "x64")]
    prices = [
        SpotPrice("standard_d4s_v5", "eastus", 0.40, os_type="windows"),
        SpotPrice("standard_d4s_v5", "eastus", 0.20, os_type="linux"),
        SpotPrice("standard_d4s_v5", "eastus", 0.10, os_type="linux"),
    ]

    results = find_matches(query, skus, prices, [])

    assert len(results) == 1
    assert results[0].os_type == "linux"
    assert results[0].current_price_usd_hour == 0.10


def test_find_matches_windows_uses_windows_price():
    query = SpotQuery(min_vcpus=1, min_memory_gib=1, max_price_usd_hour=10, os_type=OsType.WINDOWS)
    skus = [VmSku("standard_d4s_v5", "eastus", 4, 16, 75, "x64")]
    prices = [
        SpotPrice("standard_d4s_v5", "eastus", 0.40, os_type="windows"),
        SpotPrice("standard_d4s_v5", "eastus", 0.10, os_type="linux"),
    ]

    results = find_matches(query, skus, prices, [])

    assert results[0].os_type == "windows"
    assert results[0].current_price_usd_hour == 0.40


def test_find_matches_carries_eviction_label():
    query = SpotQuery(min_vcpus=1, min_memory_gib=1, max_price_usd_hour=10)
    skus = [VmSku("standard_d4s_v5", "eastus", 4, 16, 75, "x64")]
    prices = [SpotPrice("standard_d4s_v5", "eastus", 0.10)]
    eviction = [EvictionRate("standard_d4s_v5", "eastus", 20.0, "high", eviction_rate_label="20%+")]

    results = find_matches(query, skus, prices, eviction)

    assert results[0].eviction_rate_label == "20%+"


def test_find_matches_filters_sorts_and_adds_headroom():
    query = SpotQuery(min_vcpus=4, min_memory_gib=16, max_price_usd_hour=0.20, architecture=Architecture.X64)
    skus = [
        VmSku("standard_d4s_v5", "eastus", 4, 16, 75, "x64"),
        VmSku("standard_d8s_v5", "westus", 8, 32, 150, "x64"),
        VmSku("standard_d2s_v5", "eastus", 2, 8, 75, "x64"),
    ]
    prices = [
        SpotPrice("standard_d4s_v5", "eastus", 0.10),
        SpotPrice("standard_d8s_v5", "westus", 0.09),
    ]
    eviction = [
        EvictionRate("standard_d4s_v5", "eastus", 3.0, "low"),
        EvictionRate("standard_d8s_v5", "westus", 25.0, "high"),
    ]

    results = find_matches(query, skus, prices, eviction)

    assert [result.sku_name for result in results] == ["standard_d8s_v5", "standard_d4s_v5"]
    assert results[0].headroom_usd_hour == 0.11
    assert results[1].eviction_risk_band == "low"
    assert results[1].eviction_risk_source == "azure_resource_graph"


def test_missing_eviction_data_uses_heuristic():
    query = SpotQuery(min_vcpus=1, min_memory_gib=1, max_price_usd_hour=1)
    results = find_matches(
        query,
        [VmSku("standard_b1s", "eastus", 1, 1, 4, "x64")],
        [SpotPrice("standard_b1s", "eastus", 0.01)],
        [],
    )

    assert results[0].eviction_rate_percent is None
    assert results[0].eviction_risk_band == "low"
    assert results[0].eviction_risk_source == "heuristic"


def test_find_matches_returns_top_per_region_group_in_preferred_order():
    query = SpotQuery(min_vcpus=4, min_memory_gib=16, max_price_usd_hour=1, top=2)
    skus = [
        VmSku("standard_d4s_v5", "eastus", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "westus", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "canadacentral", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "westeurope", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "uksouth", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "francecentral", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "australiaeast", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "japaneast", 4, 16, 75, "x64"),
        VmSku("standard_d4s_v5", "brazilsouth", 4, 16, 75, "x64"),
    ]
    prices = [SpotPrice(sku.name, sku.region, index / 100) for index, sku in enumerate(skus, start=1)]

    results = find_matches(query, skus, prices, [])

    assert [(result.region_group, result.region) for result in results] == [
        ("EMEA", "westeurope"),
        ("EMEA", "uksouth"),
        ("North America", "eastus"),
        ("North America", "westus"),
        ("Rest of World", "australiaeast"),
        ("Rest of World", "japaneast"),
    ]


def test_region_group_classification():
    assert region_group("uksouth") == "EMEA"
    assert region_group("eastus2") == "North America"
    assert region_group("australiaeast") == "Rest of World"


def test_heuristic_eviction_risk_scores_large_specialized_skus_higher():
    assert heuristic_eviction_risk(VmSku("Standard_M64ms", "eastus", 64, 1750, 0, "x64")) == "high"
    assert heuristic_eviction_risk(VmSku("Standard_D4s_v5", "polandcentral", 4, 16, 75, "x64")) == "low"
    assert heuristic_eviction_risk(VmSku("Standard_D32s_v5", "australiaeast", 32, 128, 300, "x64")) == "medium"
