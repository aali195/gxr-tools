"""Minimal Android binary XML (AXML) writer for data-only home APKs.

The home APK needs a manifest with package/version/label and the
``vst.3d.environment`` metadata flag. No activities, resources, or code are
needed. aapt2 is not available to end users, so this module writes the small
subset of AXML that the Android package parser needs.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

ANDROID_NS = "http://schemas.android.com/apk/res/android"

_ATTR_IDS = {
    "versionCode": 0x0101021B,
    "versionName": 0x0101021C,
    "minSdkVersion": 0x0101020C,
    "targetSdkVersion": 0x01010270,
    "label": 0x01010001,
    "hasCode": 0x0101000C,
    "name": 0x01010003,
    "value": 0x01010024,
}

_TYPE_STRING = 0x03
_TYPE_INT_DEC = 0x10
_TYPE_INT_BOOLEAN = 0x12


@dataclass(frozen=True)
class Attr:
    name: str
    value: str
    namespace: str | None = ANDROID_NS
    value_type: int = _TYPE_STRING


class _StringPool:
    def __init__(self) -> None:
        self._items: list[str] = []
        self._index: dict[str, int] = {}

    def add(self, value: str) -> int:
        if value not in self._index:
            self._index[value] = len(self._items)
            self._items.append(value)
        return self._index[value]

    def __len__(self) -> int:
        return len(self._items)

    @property
    def items(self) -> list[str]:
        return list(self._items)


def _utf16_pool(strings: list[str]) -> bytes:
    data = bytearray()
    offsets: list[int] = []
    for value in strings:
        offsets.append(len(data))
        encoded = value.encode("utf-16-le")
        data += struct.pack("<H", len(encoded) // 2) + encoded + b"\x00\x00"
    while len(data) % 4:
        data += b"\x00"
    count = len(strings)
    header_size = 28
    strings_start = header_size + 4 * count
    size = strings_start + len(data)
    out = bytearray(struct.pack("<HHIIIIII", 0x0001, header_size, size, count, 0, 0, strings_start, 0))
    for offset in offsets:
        out += struct.pack("<I", offset)
    out += data
    return bytes(out)


def _resource_map(strings: list[str]) -> bytes:
    values = [_ATTR_IDS.get(value, 0) for value in strings]
    payload = b"".join(struct.pack("<I", value) for value in values)
    return struct.pack("<HHI", 0x0180, 8, 8 + len(payload)) + payload


def _node_header(chunk_type: int, size: int, line: int = 1) -> bytes:
    return struct.pack("<HHIII", chunk_type, 16, size, line, 0xFFFFFFFF)


def _start_namespace(prefix: int, uri: int) -> bytes:
    return _node_header(0x0100, 24) + struct.pack("<II", prefix, uri)


def _end_namespace(prefix: int, uri: int) -> bytes:
    return _node_header(0x0101, 24) + struct.pack("<II", prefix, uri)


def _attr_bytes(attr: Attr, pool: _StringPool) -> bytes:
    ns = 0xFFFFFFFF if attr.namespace is None else pool.add(attr.namespace)
    name = pool.add(attr.name)
    if attr.value_type == _TYPE_STRING:
        raw = pool.add(attr.value)
        data = pool.add(attr.value)
    elif attr.value_type == _TYPE_INT_BOOLEAN:
        raw = 0xFFFFFFFF
        data = 1 if attr.value.lower() in {"1", "true"} else 0
    else:
        raw = 0xFFFFFFFF
        try:
            data = int(attr.value, 0)
        except ValueError as exc:
            raise ValueError(f"invalid integer manifest value: {attr.name}={attr.value}") from exc
    return struct.pack(
        "<IIIHBBI",
        ns,
        name,
        raw,
        8,
        0,
        attr.value_type,
        data,
    )


def _start_element(name: str, attrs: list[Attr], pool: _StringPool) -> bytes:
    # Attribute bytes must be assembled before the element header because
    # adding attribute strings can extend the pool.
    encoded_attrs = b"".join(_attr_bytes(attr, pool) for attr in attrs)
    attr_size = 20
    ext_size = 20 + len(encoded_attrs)
    size = 16 + ext_size
    header = _node_header(0x0102, size)
    ext = struct.pack(
        "<IIHHHHHH",
        0xFFFFFFFF,
        pool.add(name),
        20,
        attr_size,
        len(attrs),
        0,
        0,
        0,
    )
    return header + ext + encoded_attrs


def _end_element(name: str, pool: _StringPool) -> bytes:
    return _node_header(0x0103, 24) + struct.pack("<II", 0xFFFFFFFF, pool.add(name))


def build_manifest(
    *,
    package: str,
    label: str,
    version_code: int = 1,
    version_name: str = "1.0",
    min_sdk: int = 26,
    target_sdk: int = 34,
    meta_data: list[tuple[str, str]] | None = None,
) -> bytes:
    """Return a binary AndroidManifest.xml for a code-less home package."""
    if not package or "/" in package or "\\" in package:
        raise ValueError("invalid package name")
    if not label:
        raise ValueError("a display label is required")
    if version_code < 1:
        raise ValueError("versionCode must be positive")

    pool = _StringPool()
    # Pre-seed names so the resource map is stable and attribute-name IDs sit
    # at predictable low indices, as aapt2 does.
    for value in (
        "versionCode",
        "versionName",
        "minSdkVersion",
        "targetSdkVersion",
        "label",
        "hasCode",
        "name",
        "value",
        "package",
        "android",
        ANDROID_NS,
        "manifest",
        "uses-sdk",
        "application",
        "meta-data",
    ):
        pool.add(value)

    entries = meta_data if meta_data is not None else [("vst.3d.environment", "true")]
    body = bytearray()
    body += _start_namespace(pool.add("android"), pool.add(ANDROID_NS))
    body += _start_element(
        "manifest",
        [
            Attr("package", package, namespace=None),
            Attr("versionCode", str(version_code), value_type=_TYPE_INT_DEC),
            Attr("versionName", version_name),
        ],
        pool,
    )
    body += _start_element(
        "uses-sdk",
        [
            Attr("minSdkVersion", str(min_sdk), value_type=_TYPE_INT_DEC),
            Attr("targetSdkVersion", str(target_sdk), value_type=_TYPE_INT_DEC),
        ],
        pool,
    )
    body += _end_element("uses-sdk", pool)
    body += _start_element(
        "application",
        [
            Attr("label", label),
            Attr("hasCode", "false", value_type=_TYPE_INT_BOOLEAN),
        ],
        pool,
    )
    for name, value in entries:
        pool.add(name)
        pool.add(value)
        body += _start_element(
            "meta-data",
            [
                Attr("name", name),
                Attr("value", value),
            ],
            pool,
        )
        body += _end_element("meta-data", pool)
    body += _end_element("application", pool)
    body += _end_element("manifest", pool)
    body += _end_namespace(pool.add("android"), pool.add(ANDROID_NS))

    strings = pool.items
    chunks = _utf16_pool(strings) + _resource_map(strings) + bytes(body)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(chunks)) + chunks


def empty_resources_arsc() -> bytes:
    """A valid empty resource table (matches the 40-byte table aapt2 emits)."""
    return (
        struct.pack("<HHI", 0x0002, 12, 40)
        + struct.pack("<I", 0)
        + struct.pack("<HHIIIIII", 0x0001, 28, 28, 0, 0, 0, 28, 0)
    )
