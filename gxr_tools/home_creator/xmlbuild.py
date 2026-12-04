"""Shared XML descriptors for generated home environments."""

from __future__ import annotations

import xml.sax.saxutils as saxutils


def _escape(value: object) -> str:
    return saxutils.escape(str(value))


def environment_list_xml(
    *,
    package: str,
    environment: str,
    display_name: str,
    thumbnail: str,
) -> bytes:
    """Build ``environment_list.xml`` used by Home's picker catalogue."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<information><environment>"
        f"<packageName>{_escape(package)}</packageName>"
        f"<name>{_escape(environment)}</name>"
        f"<displayName>{_escape(display_name)}</displayName>"
        f"<thumbnail>{_escape(thumbnail)}</thumbnail>"
        "<themeSupport>true</themeSupport>"
        "</environment></information>"
    ).encode("utf-8")


def descriptor_xml(
    *,
    environment: str,
    variants: list[dict],
    auto_thumbnail: str = "",
) -> bytes:
    """Build ``environment_information_jxr.xml`` for one or more themes.

    ``variants`` items need ``name``, ``thumbnail`` and ``model``; an optional
    ``ambientSound`` adds the ambient track. The Auto entry is intentionally
    only a thumbnail and path, matching Home's stock format.
    """
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', "<information>", "<themeSupport>true</themeSupport>"]
    if auto_thumbnail:
        parts.extend(
            [
                "<environment>",
                "<name>auto</name>",
                f"<path>resources/{_escape(environment)}/auto</path>",
                f"<thumbnail>{_escape(auto_thumbnail)}</thumbnail>",
                "</environment>",
            ]
        )
    for item in variants:
        name = item["name"]
        parts.extend(
            [
                "<environment>",
                f"<name>{_escape(name)}</name>",
                f"<path>resources/{_escape(environment)}/{_escape(name)}</path>",
                f"<thumbnail>{_escape(item['thumbnail'])}</thumbnail>",
                "<skybox>lighting.zip</skybox>",
                f"<model>{_escape(item['model'])}</model>",
            ]
        )
        if item.get("ambientSound"):
            parts.append(f"<ambientSound>{_escape(item['ambientSound'])}</ambientSound>")
        parts.append("</environment>")
    parts.append("</information>")
    return "".join(parts).encode("utf-8")
