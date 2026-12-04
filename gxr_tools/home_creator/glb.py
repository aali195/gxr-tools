"""Small GLB helpers for generated home environments."""

from __future__ import annotations

import json
import struct


def build_black_cube_glb(size: float = 50.0) -> bytes:
    """Build an unlit, double-sided black cube around the viewer.

    The cube is intentionally simple: it is the visible geometry and thumbnail
    for the bundled Black Void sample. It contains no external assets.
    """
    if size <= 0:
        raise ValueError("cube size must be positive")
    half = float(size)
    vertices = [
        -half,
        -half,
        -half,
        half,
        -half,
        -half,
        half,
        half,
        -half,
        -half,
        half,
        -half,
        -half,
        -half,
        half,
        half,
        -half,
        half,
        half,
        half,
        half,
        -half,
        half,
        half,
    ]
    indices = [
        0,
        1,
        2,
        0,
        2,
        3,
        4,
        6,
        5,
        4,
        7,
        6,
        0,
        4,
        5,
        0,
        5,
        1,
        3,
        2,
        6,
        3,
        6,
        7,
        0,
        3,
        7,
        0,
        7,
        4,
        1,
        5,
        6,
        1,
        6,
        2,
    ]
    vertex_bytes = struct.pack(f"<{len(vertices)}f", *vertices)
    index_bytes = struct.pack(f"<{len(indices)}H", *indices)
    binary = vertex_bytes + index_bytes
    binary += b"\x00" * ((-len(binary)) % 4)

    doc = {
        "asset": {"version": "2.0", "generator": "GXR Tools Black Void sample"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "extensionsRequired": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "BlackVoid", "mesh": 0}],
        "meshes": [
            {
                "name": "BlackVoidCube",
                "primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}],
            }
        ],
        "materials": [
            {
                "name": "BlackVoidMaterial",
                "doubleSided": True,
                "pbrMetallicRoughness": {"baseColorFactor": [0.0, 0.0, 0.0, 1.0]},
                "extensions": {"KHR_materials_unlit": {}},
            }
        ],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(vertex_bytes), "target": 34962},
            {
                "buffer": 0,
                "byteOffset": len(vertex_bytes),
                "byteLength": len(index_bytes),
                "target": 34963,
            },
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(vertices) // 3,
                "type": "VEC3",
                "min": [-half, -half, -half],
                "max": [half, half, half],
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": len(indices),
                "type": "SCALAR",
            },
        ],
    }
    encoded = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((-len(encoded)) % 4)
    json_chunk = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    bin_chunk = struct.pack("<I4s", len(binary), b"BIN\x00") + binary
    total = 12 + len(json_chunk) + len(bin_chunk)
    return struct.pack("<4sII", b"glTF", 2, total) + json_chunk + bin_chunk
