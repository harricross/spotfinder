# skufinder

`skufinder` is a Python CLI for finding cost-effective Azure Spot VM sizes across regions. It filters VM sizes by minimum resources, maximum hourly price, architecture, and temporary disk size, then ranks matches by current price, eviction potential, and price headroom. Results are grouped in preferred order: EMEA, North America, then rest of world.

## Install

```bash
python -m pip install -e '.[dev]'
```

## Azure access

Pricing comes from the public Azure Retail Prices API. Accurate VM capabilities and eviction potential require Azure authentication because they use Azure Compute Resource SKUs and Azure Resource Graph.

Authenticate with any credential supported by `DefaultAzureCredential`, for example:

```bash
az login
```

If you do not provide `--subscription-id`, the tool tries to infer one from Azure CLI account data. If no subscription can be inferred, previously cached SKU or eviction data can still be used as a fallback, and the output reports the cache age.

## Examples

```bash
skufinder spot --min-vcpus 4 --min-memory-gib 16 --max-price-usd-hour 0.20
```

```bash
skufinder spot \
  --min-vcpus 8 \
  --min-memory-gib 32 \
  --min-temp-disk-gib 64 \
  --architecture x64 \
  --max-price-usd-hour 0.35 \
  --top 5
```

`--top` returns that many rows per region group. The default is top 5 in EMEA, top 5 in North America, and top 5 in the rest of world.

## Operating system pricing

Spot prices are reported for **Linux by default**. Azure publishes separate Linux and Windows Spot meters for the same VM size, so the tool selects the cheapest meter that matches the requested OS, making the chosen price both OS-correct and independent of API page order.

Use `--windows` to price Windows Spot VMs instead:

```bash
skufinder spot --min-vcpus 4 --min-memory-gib 16 --max-price-usd-hour 0.40 --windows
```

The selected OS is shown in the `OS` column (table output) and the `os_type` field (JSON output).

```bash
skufinder spot --min-vcpus 4 --min-memory-gib 16 --max-price-usd-hour 0.20 --output json
```

## Freshness and cache

The CLI separates cache lifetimes by data type:

- SKU metadata: cached for 86400 seconds by default because it contains VM size/resource/region metadata, not prices.
- Spot pricing: cached for 300 seconds by default and refreshed with `--refresh-cache`.
- Eviction potential: cached for 300 seconds by default and refreshed with `--refresh-cache`.

Any cached provider data is disclosed in table warnings or JSON metadata with cache age.

Use these flags to tune freshness:

```bash
skufinder spot \
  --min-vcpus 4 \
  --min-memory-gib 16 \
  --max-price-usd-hour 0.20 \
  --sku-cache-ttl-seconds 86400 \
  --price-cache-ttl-seconds 300 \
  --eviction-cache-ttl-seconds 300
```

Use `--refresh-cache` for a full live refresh that rewrites all provider caches, including Spot prices:

```bash
skufinder spot --min-vcpus 4 --min-memory-gib 16 --max-price-usd-hour 0.20 --refresh-cache
```

The first authenticated all-region SKU metadata call can be slow because Azure returns a large catalog. The CLI shows progress while this is happening and stops after `--sku-timeout-seconds`, which defaults to 120 seconds. If your subscription needs more time for the first cache warm-up, raise it:

```bash
skufinder spot --min-vcpus 4 --min-memory-gib 16 --max-price-usd-hour 0.20 --refresh-cache --sku-timeout-seconds 600
```

## Eviction potential

Eviction potential comes from Azure Resource Graph `SpotResources` records for `microsoft.compute/skuspotevictionrate/location`. Treat it as historical trailing risk, not a guarantee of future interruption behavior.

If Azure Resource Graph returns no `SpotResources` rows for your subscription, the CLI falls back to a deterministic heuristic and emits a warning. The output includes `Risk Source` so automation can distinguish real Azure data from an estimate:

- `azure_resource_graph`: historical eviction signal from Azure Resource Graph.
- `heuristic`: estimated risk from VM family, VM size, and regional demand.

The heuristic is intentionally conservative: specialized families such as H, L, M, and N series, large vCPU/memory sizes, and high-demand regions receive higher risk. Smaller general-purpose SKUs in less constrained regions receive lower risk. It is useful for ranking when Azure provides no eviction data, but it is not a guarantee of future interruption behavior.

## Development

```bash
python -m pytest
```
