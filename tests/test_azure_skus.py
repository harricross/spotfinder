from types import SimpleNamespace

from skufinder.azure_skus import _normalize_resource_skus, _restricted_locations, get_vm_skus
from skufinder.cache import write_cache
from skufinder.models import VmSku


def test_normalize_resource_skus():
    resource_sku = SimpleNamespace(
        resource_type="virtualMachines",
        name="Standard_D4s_v5",
        locations=["eastus"],
        restrictions=[],
        capabilities=[
            SimpleNamespace(name="vCPUs", value="4"),
            SimpleNamespace(name="MemoryGB", value="16"),
            SimpleNamespace(name="MaxResourceVolumeMB", value="76800"),
            SimpleNamespace(name="CpuArchitectureType", value="x64"),
        ],
    )

    sku = list(_normalize_resource_skus([resource_sku]))[0]

    assert sku.name == "Standard_D4s_v5"
    assert sku.vcpus == 4
    assert sku.memory_gib == 16
    assert sku.temp_disk_gib == 75
    assert sku.architecture == "x64"


def test_get_vm_skus_uses_cache_without_subscription(tmp_path):
    cache_path = tmp_path / "cache.json"
    write_cache(cache_path, "vm_skus", [VmSku("standard_d4s_v5", "eastus", 4, 16, 75, "x64")])

    skus, metadata = get_vm_skus(None, cache_path, ttl_seconds=300, refresh_cache=False)

    assert skus[0].name == "standard_d4s_v5"
    assert not metadata.live
    assert metadata.cache_age_seconds is not None


def test_restricted_locations_handles_sdk_values_method():
    restriction = SimpleNamespace(type="Location", as_dict=lambda: {"values": ["eastus"]})

    assert _restricted_locations([restriction]) == {"eastus"}
