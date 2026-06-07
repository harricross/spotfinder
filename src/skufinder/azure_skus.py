from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from azure.core.exceptions import AzureError
from azure.identity import DefaultAzureCredential
from azure.mgmt.compute import ComputeManagementClient

from skufinder.cache import STALE_OK_TTL_SECONDS, hydrate, read_cache, write_cache
from skufinder.models import ProviderMetadata, VmSku


SKU_CACHE_KEY = "vm_skus"


def get_vm_skus(
    subscription_id: str | None,
    cache_path: Path,
    ttl_seconds: int,
    refresh_cache: bool,
) -> tuple[list[VmSku], ProviderMetadata]:
    if not refresh_cache:
        cached, age = read_cache(cache_path, SKU_CACHE_KEY, ttl_seconds)
        if cached is not None:
            skus = hydrate(cached, VmSku)
            return skus, ProviderMetadata("azure_compute_skus", live=False, cache_age_seconds=age, item_count=len(skus))

    if subscription_id is None:
        cached, age = read_cache(cache_path, SKU_CACHE_KEY, STALE_OK_TTL_SECONDS)
        if cached is not None:
            skus = hydrate(cached, VmSku)
            return skus, ProviderMetadata(
                "azure_compute_skus",
                live=False,
                cache_age_seconds=age,
                item_count=len(skus),
                warning="Using cached SKU metadata because no Azure subscription could be inferred.",
            )
        raise RuntimeError("Provide --subscription-id or sign in with Azure CLI so VM SKU metadata can be fetched.")

    try:
        credential = DefaultAzureCredential(exclude_interactive_browser_credential=True, process_timeout=10)
        client = ComputeManagementClient(credential, subscription_id)
        skus = list(_normalize_resource_skus(client.resource_skus.list(connection_timeout=10, read_timeout=90)))
        write_cache(cache_path, SKU_CACHE_KEY, skus)
        return skus, ProviderMetadata("azure_compute_skus", live=True, item_count=len(skus))
    except AzureError as exc:
        cached, age = read_cache(cache_path, SKU_CACHE_KEY, max(ttl_seconds, STALE_OK_TTL_SECONDS))
        if cached is not None:
            skus = hydrate(cached, VmSku)
            return skus, ProviderMetadata(
                "azure_compute_skus",
                live=False,
                cache_age_seconds=age,
                item_count=len(skus),
                warning=f"Using cached SKU metadata after Azure error: {exc}",
            )
        raise


def _normalize_resource_skus(resource_skus: Iterable[Any]) -> Iterable[VmSku]:
    for sku in resource_skus:
        if getattr(sku, "resource_type", None) != "virtualMachines":
            continue
        capabilities = _capability_map(getattr(sku, "capabilities", []) or [])
        vcpus = _int_capability(capabilities, "vCPUs")
        memory = _float_capability(capabilities, "MemoryGB")
        temp_disk = _float_capability(capabilities, "MaxResourceVolumeMB") / 1024
        architecture = capabilities.get("CpuArchitectureType")
        if vcpus is None or memory is None:
            continue
        restricted_locations = _restricted_locations(getattr(sku, "restrictions", []) or [])
        for region in getattr(sku, "locations", []) or []:
            yield VmSku(
                name=getattr(sku, "name"),
                region=str(region).lower(),
                vcpus=vcpus,
                memory_gib=memory,
                temp_disk_gib=temp_disk,
                architecture=architecture,
                available=str(region).lower() not in restricted_locations,
            )


def _capability_map(capabilities: Iterable[Any]) -> dict[str, str]:
    return {str(item.name): str(item.value) for item in capabilities if getattr(item, "name", None)}


def _int_capability(capabilities: dict[str, str], name: str) -> int | None:
    value = capabilities.get(name)
    if value is None:
        return None
    return int(float(value))


def _float_capability(capabilities: dict[str, str], name: str) -> float:
    value = capabilities.get(name)
    if value is None:
        return 0.0
    return float(value)


def _restricted_locations(restrictions: Iterable[Any]) -> set[str]:
    regions: set[str] = set()
    for restriction in restrictions:
        if getattr(restriction, "type", None) != "Location":
            continue
        values = _restriction_values(restriction)
        for region in values:
            regions.add(str(region).lower())
    return regions


def _restriction_values(restriction: Any) -> list[str]:
    values = getattr(restriction, "values", None)
    if values is not None and not callable(values):
        return list(values or [])
    as_dict = getattr(restriction, "as_dict", None)
    if callable(as_dict):
        return list(as_dict().get("values") or [])
    return []
