"""Generate the IBL ZIP expected by Galaxy XR home environments.

The ZIP is for image-based lighting only. The visible panorama/geometry lives
in the GLB. The stock format uses six cubemap faces, four mip levels, and a
small spherical-harmonics text file.
"""

from __future__ import annotations

import io
import zipfile

from .png import solid_rgba_png

_FACES = ("px", "nx", "py", "ny", "pz", "nz")
_MIP_SIZES = (128, 64, 32, 16)
_SH_ZERO = "\n".join(
    [
        "( 0.000000, 0.000000, 0.000000); // L00, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L1-1, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L10, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L11, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L2-2, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L2-1, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L20, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L21, irradiance, pre-scaled base",
        "( 0.000000, 0.000000, 0.000000); // L22, irradiance, pre-scaled base",
    ]
)


def build_black_ibl_zip() -> bytes:
    """Return a self-contained black IBL ZIP for the Black Void sample."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        # The base level is the visible/reflection fallback; mip levels are the
        # lighting cubemaps. Both are black for this sample.
        for face in _FACES:
            archive.writestr(f"black_skybox/{face}.rgb32f", solid_rgba_png(128, 128, (0, 0, 0, 255)))
        for level, size in enumerate(_MIP_SIZES):
            for face in _FACES:
                archive.writestr(
                    f"black_skybox/m{level}_{face}.rgb32f",
                    solid_rgba_png(size, size, (0, 0, 0, 255)),
                )
        archive.writestr("black_skybox/sh.txt", _SH_ZERO)
    return output.getvalue()
