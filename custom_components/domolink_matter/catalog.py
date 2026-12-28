"""Product catalog, CSA DCL lookup, and custom product image store for DomoLink Matter."""
from __future__ import annotations

import logging
import time
from typing import Any
from urllib.parse import quote

import aiohttp

try:
    from homeassistant.helpers.storage import Store
except ImportError:  # pragma: no cover
    Store = None  # type: ignore[misc,assignment]

_LOGGER = logging.getLogger(__name__)

DCL_MODEL_URL = "https://on.dcl.csa-iot.org/dcl/model/models/{vid}/{pid}"
CATALOG_STORAGE_KEY = "domolink_matter.catalog"
CATALOG_STORAGE_VERSION = 1
DCL_TTL_SECONDS = 7 * 86400  # 7 days

# Built-in crisp SVG silhouettes per Matter device category (100% local, zero external dependency)
_CATEGORY_SVG_SHAPES: dict[str, tuple[str, str, str]] = {
    "contact": (
        "#38bdf8",
        "#0c4a6e",
        '<rect x="14" y="10" width="16" height="44" rx="4" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<rect x="36" y="16" width="12" height="32" rx="3" fill="{fg}" opacity="0.85"/>'
        '<circle cx="22" cy="32" r="2.2" fill="{fg}"/>',
    ),
    "plug": (
        "#34d399",
        "#064e3b",
        '<rect x="14" y="14" width="36" height="36" rx="10" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="25" cy="32" r="3" fill="{fg}"/>'
        '<circle cx="39" cy="32" r="3" fill="{fg}"/>'
        '<circle cx="32" cy="22" r="2" fill="{fg}" opacity="0.8"/>',
    ),
    "switch": (
        "#60a5fa",
        "#1e3a8a",
        '<rect x="14" y="12" width="36" height="40" rx="6" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<rect x="22" y="20" width="20" height="24" rx="3" fill="{fg}" opacity="0.25" stroke="{fg}" stroke-width="2"/>'
        '<line x1="26" y1="32" x2="38" y2="32" stroke="{fg}" stroke-width="2.5"/>',
    ),
    "light": (
        "#fbbf24",
        "#78350f",
        '<path d="M32 10a14 14 0 0 0-8 25.5V40h16v-4.5A14 14 0 0 0 32 10z" fill="{fg}" opacity="0.25" stroke="{fg}" stroke-width="3"/>'
        '<line x1="25" y1="45" x2="39" y2="45" stroke="{fg}" stroke-width="3" stroke-linecap="round"/>'
        '<line x1="27" y1="51" x2="37" y2="51" stroke="{fg}" stroke-width="3" stroke-linecap="round"/>',
    ),
    "motion": (
        "#a78bfa",
        "#4c1d95",
        '<circle cx="32" cy="32" r="10" fill="{fg}" opacity="0.3" stroke="{fg}" stroke-width="3"/>'
        '<path d="M16 22a20 20 0 0 0 0 20M48 22a20 20 0 0 1 0 20" fill="none" stroke="{fg}" stroke-width="2.5" stroke-linecap="round"/>',
    ),
    "temperature": (
        "#fb7185",
        "#881337",
        '<path d="M28 14a4 4 0 0 1 8 0v20.5a9 9 0 1 1-8 0V14z" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="43" r="4.5" fill="{fg}"/>'
        '<line x1="32" y1="24" x2="32" y2="40" stroke="{fg}" stroke-width="3"/>',
    ),
    "humidity": (
        "#38bdf8",
        "#0c4a6e",
        '<path d="M32 12C22 25 18 33 18 40a14 14 0 0 0 28 0c0-7-4-15-14-28z" fill="{fg}" opacity="0.25" stroke="{fg}" stroke-width="3"/>',
    ),
    "climate": (
        "#f97316",
        "#7c2d12",
        '<circle cx="32" cy="32" r="20" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="32" r="12" fill="{fg}" opacity="0.2"/>'
        '<text x="32" y="36" text-anchor="middle" fill="{fg}" font-size="11" font-weight="700" font-family="sans-serif">21°</text>',
    ),
    "cover": (
        "#2dd4bf",
        "#134e4a",
        '<rect x="14" y="12" width="36" height="40" rx="4" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<line x1="16" y1="22" x2="48" y2="22" stroke="{fg}" stroke-width="2.5"/>'
        '<line x1="16" y1="30" x2="48" y2="30" stroke="{fg}" stroke-width="2.5"/>'
        '<line x1="16" y1="38" x2="48" y2="38" stroke="{fg}" stroke-width="2.5"/>',
    ),
    "lock": (
        "#f59e0b",
        "#78350f",
        '<rect x="17" y="28" width="30" height="24" rx="5" fill="{fg}" opacity="0.2" stroke="{fg}" stroke-width="3"/>'
        '<path d="M23 28v-6a9 9 0 0 1 18 0v6" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="40" r="3" fill="{fg}"/>',
    ),
    "vacuum": (
        "#38bdf8",
        "#0f172a",
        '<circle cx="32" cy="32" r="20" fill="{fg}" opacity="0.18" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="32" r="6" fill="none" stroke="{fg}" stroke-width="2.5"/>'
        '<circle cx="32" cy="18" r="2" fill="{fg}"/>',
    ),
    "energy": (
        "#facc15",
        "#713f12",
        '<polygon points="35,10 18,35 31,35 29,54 46,29 33,29" fill="{fg}" opacity="0.85"/>',
    ),
    "evse": (
        "#4ade80",
        "#14532d",
        '<rect x="16" y="12" width="24" height="40" rx="5" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<polygon points="30,22 23,33 28,33 27,42 34,31 29,31" fill="{fg}"/>'
        '<path d="M40 22h6v18a4 4 0 0 0 4 4" fill="none" stroke="{fg}" stroke-width="2.5"/>',
    ),
    "bridge": (
        "#818cf8",
        "#312e81",
        '<rect x="12" y="22" width="40" height="20" rx="6" fill="{fg}" opacity="0.2" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="22" cy="32" r="2.5" fill="{fg}"/><circle cx="32" cy="32" r="2.5" fill="{fg}"/><circle cx="42" cy="32" r="2.5" fill="{fg}"/>',
    ),
    "smoke": (
        "#f87171",
        "#7f1d1d",
        '<circle cx="32" cy="32" r="19" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="32" r="8" fill="{fg}" opacity="0.35"/>',
    ),
    "water_sensor": (
        "#38bdf8",
        "#082f49",
        '<path d="M32 13C24 24 20 31 20 38a12 12 0 0 0 24 0c0-7-4-14-12-25z" fill="{fg}" opacity="0.3" stroke="{fg}" stroke-width="3"/>',
    ),
    "button": (
        "#c084fc",
        "#581c87",
        '<rect x="16" y="16" width="32" height="32" rx="10" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="32" r="7" fill="{fg}" opacity="0.45"/>',
    ),
    "fan": (
        "#22d3ee",
        "#164e63",
        '<circle cx="32" cy="32" r="5" fill="{fg}"/>'
        '<ellipse cx="32" cy="18" rx="5" ry="9" fill="{fg}" opacity="0.35"/>'
        '<ellipse cx="32" cy="46" rx="5" ry="9" fill="{fg}" opacity="0.35"/>'
        '<ellipse cx="18" cy="32" rx="9" ry="5" fill="{fg}" opacity="0.35"/>'
        '<ellipse cx="46" cy="32" rx="9" ry="5" fill="{fg}" opacity="0.35"/>',
    ),
    "air_purifier": (
        "#34d399",
        "#064e3b",
        '<rect x="18" y="12" width="28" height="40" rx="8" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<circle cx="32" cy="28" r="7" fill="{fg}" opacity="0.3"/>'
        '<line x1="24" y1="43" x2="40" y2="43" stroke="{fg}" stroke-width="2.5"/>',
    ),
    "air_quality": (
        "#34d399",
        "#064e3b",
        '<path d="M14 26h26a5 5 0 1 0-5-5M14 35h32a5 5 0 1 1-5 5M14 44h18" fill="none" stroke="{fg}" stroke-width="3" stroke-linecap="round"/>',
    ),
    "appliance": (
        "#94a3b8",
        "#1e293b",
        '<rect x="14" y="10" width="36" height="44" rx="5" fill="none" stroke="{fg}" stroke-width="3"/>'
        '<line x1="14" y1="22" x2="50" y2="22" stroke="{fg}" stroke-width="2.5"/>'
        '<circle cx="32" cy="36" r="8" fill="none" stroke="{fg}" stroke-width="2.5"/>',
    ),
    "media": (
        "#60a5fa",
        "#1e3a8a",
        '<rect x="10" y="14" width="44" height="30" rx="4" fill="{fg}" opacity="0.18" stroke="{fg}" stroke-width="3"/>'
        '<line x1="22" y1="50" x2="42" y2="50" stroke="{fg}" stroke-width="3" stroke-linecap="round"/>',
    ),
    "generic": (
        "#38bdf8",
        "#0f172a",
        '<circle cx="32" cy="32" r="8" fill="{fg}"/>'
        '<circle cx="32" cy="14" r="4" fill="{fg}" opacity="0.7"/>'
        '<circle cx="17" cy="42" r="4" fill="{fg}" opacity="0.7"/>'
        '<circle cx="47" cy="42" r="4" fill="{fg}" opacity="0.7"/>'
        '<line x1="32" y1="24" x2="32" y2="18" stroke="{fg}" stroke-width="2.5"/>'
        '<line x1="25" y1="36" x2="20" y2="40" stroke="{fg}" stroke-width="2.5"/>'
        '<line x1="39" y1="36" x2="44" y2="40" stroke="{fg}" stroke-width="2.5"/>',
    ),
}


def build_category_svg_data_uri(category: str) -> str:
    """Return a crisp, self-contained SVG data URI for any Matter device category."""
    fg, bg, inner = _CATEGORY_SVG_SHAPES.get(category, _CATEGORY_SVG_SHAPES["generic"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        f'<rect width="64" height="64" rx="14" fill="{bg}"/>'
        f'{inner.format(fg=fg)}'
        f'</svg>'
    )
    return "data:image/svg+xml;utf8," + quote(svg)


class MatterProductCatalog:
    """Manages CSA DCL metadata cache + user custom product images stored locally in HA."""

    def __init__(self, hass: Any, session: aiohttp.ClientSession | None) -> None:
        self._hass = hass
        self._session = session
        self._store = (
            Store(hass, CATALOG_STORAGE_VERSION, CATALOG_STORAGE_KEY)
            if (Store is not None and hass is not None)
            else None
        )
        self._loaded = False
        self._dcl_cache: dict[str, dict[str, Any]] = {}
        self._custom_images: dict[str, str] = {}

    async def async_load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if self._store is None:
            return
        try:
            data = await self._store.async_load()
            if isinstance(data, dict):
                self._dcl_cache = dict(data.get("dcl_cache") or {})
                self._custom_images = dict(data.get("custom_images") or {})
        except Exception as err:
            _LOGGER.debug("Failed loading DomoLink Matter catalog store: %s", err)

    async def _async_save(self) -> None:
        if self._store is None:
            return
        try:
            await self._store.async_save(
                {
                    "dcl_cache": self._dcl_cache,
                    "custom_images": self._custom_images,
                }
            )
        except Exception as err:
            _LOGGER.debug("Failed saving DomoLink Matter catalog store: %s", err)

    async def async_set_custom_image(self, key: str, image_url: str | None) -> None:
        """Save or remove a custom image (URL or data URI) for a model key or node key."""
        await self.async_load()
        clean_key = str(key).strip()
        if not clean_key:
            return
        if image_url and image_url.strip():
            self._custom_images[clean_key] = image_url.strip()
        else:
            self._custom_images.pop(clean_key, None)
        await self._async_save()

    def get_custom_image(
        self, node_id: int, vendor_id: int | None, product_id: int | None
    ) -> str | None:
        """Look up custom image by node_id first, then by vendor_id:product_id."""
        node_key = f"node:{node_id}"
        if node_key in self._custom_images:
            return self._custom_images[node_key]
        if vendor_id is not None and product_id is not None:
            model_key = f"{vendor_id}:{product_id}"
            if model_key in self._custom_images:
                return self._custom_images[model_key]
        return None

    async def async_lookup_dcl(
        self, vendor_id: int | None, product_id: int | None
    ) -> dict[str, Any] | None:
        """Non-blocking, cached lookup against the official CSA Matter DCL ledger."""
        if vendor_id is None or product_id is None:
            return None
        await self.async_load()
        key = f"{vendor_id}:{product_id}"
        now = time.time()
        cached = self._dcl_cache.get(key)
        if cached and (now - float(cached.get("_ts", 0))) < DCL_TTL_SECONDS:
            return cached if cached.get("found") else None

        if self._session is None:
            return None

        url = DCL_MODEL_URL.format(vid=int(vendor_id), pid=int(product_id))
        try:
            async with self._session.get(
                url, timeout=aiohttp.ClientTimeout(total=4.0)
            ) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    model = payload.get("model") if isinstance(payload, dict) else None
                    if isinstance(model, dict):
                        entry = {
                            "found": True,
                            "_ts": now,
                            "product_name": model.get("productName"),
                            "product_label": model.get("productLabel"),
                            "part_number": model.get("partNumber"),
                            "product_url": model.get("productUrl") or None,
                            "support_url": model.get("supportUrl") or None,
                            "ota_url": model.get("otaUrl") or None,
                        }
                        self._dcl_cache[key] = entry
                        await self._async_save()
                        return entry
                self._dcl_cache[key] = {"found": False, "_ts": now}
                await self._async_save()
        except Exception as err:
            _LOGGER.debug("CSA DCL lookup skipped for %s: %s", key, err)
        return None

    def resolve_visual(
        self,
        node_id: int,
        vendor_id: int | None,
        product_id: int | None,
        category: str,
    ) -> tuple[str, str]:
        """Return (image_url, image_source) using custom -> SVG category fallback."""
        custom = self.get_custom_image(node_id, vendor_id, product_id)
        if custom:
            return custom, "custom"
        return build_category_svg_data_uri(category), "svg"
