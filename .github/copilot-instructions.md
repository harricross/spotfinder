# Copilot Instructions

- This is a Python CLI project named `skufinder`.
- Keep implementation focused on finding cost-effective Azure Spot VM sizes across regions.
- Prefer fresh Azure data over cache. Cache should be short-lived and disclosed in output metadata when used.
- Use authenticated Azure Compute SKU metadata and Azure Resource Graph eviction data when available.
- Use the public Azure Retail Prices API for current Spot pricing.
- Run `python -m pytest` before considering changes complete.
