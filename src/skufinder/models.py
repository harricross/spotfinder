from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class Architecture(str, Enum):
    X64 = "x64"
    ARM64 = "Arm64"


class OutputFormat(str, Enum):
    TABLE = "table"
    JSON = "json"


class OsType(str, Enum):
    LINUX = "linux"
    WINDOWS = "windows"


@dataclass(frozen=True)
class SpotQuery:
    min_vcpus: int
    min_memory_gib: float
    max_price_usd_hour: float
    min_temp_disk_gib: float | None = None
    architecture: Architecture | None = None
    include_unavailable: bool = False
    top: int = 5
    os_type: OsType = OsType.LINUX


@dataclass(frozen=True)
class VmSku:
    name: str
    region: str
    vcpus: int
    memory_gib: float
    temp_disk_gib: float
    architecture: str | None
    available: bool = True


@dataclass(frozen=True)
class SpotPrice:
    sku_name: str
    region: str
    usd_per_hour: float
    currency: str = "USD"
    meter_name: str | None = None
    product_name: str | None = None
    os_type: str = "linux"


@dataclass(frozen=True)
class EvictionRate:
    sku_name: str
    region: str
    eviction_rate_percent: float | None
    risk_band: str
    eviction_rate_label: str | None = None


@dataclass(frozen=True)
class SpotResult:
    region_group: str
    region: str
    sku_name: str
    vcpus: int
    memory_gib: float
    temp_disk_gib: float
    architecture: str | None
    os_type: str
    current_price_usd_hour: float
    max_price_usd_hour: float
    headroom_usd_hour: float
    headroom_percent: float
    eviction_rate_percent: float | None
    eviction_rate_label: str | None
    eviction_risk_band: str
    eviction_risk_source: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProviderMetadata:
    source: str
    live: bool
    cache_age_seconds: float | None = None
    item_count: int | None = None
    warning: str | None = None


@dataclass(frozen=True)
class SpotResponse:
    query: SpotQuery
    results: list[SpotResult]
    warnings: list[str]
    metadata: list[ProviderMetadata]

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": asdict(self.query),
            "results": [result.to_dict() for result in self.results],
            "warnings": self.warnings,
            "metadata": [asdict(item) for item in self.metadata],
        }
