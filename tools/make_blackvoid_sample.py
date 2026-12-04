"""Build the bundled Black Void sample APK and metadata.

This is a maintainer tool, not part of the manager runtime. It uses an
ephemeral signing key unless --key-dir/--cert is supplied; the signed APK and
its public metadata are committed, while the private key is not.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from gxr_tools.home_creator.png import black_void_thumbnail_png
from gxr_tools.home_creator.sample import build_black_void
from gxr_tools.home_creator.signing import load_key_material

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "gxr_tools" / "manager" / "samples" / "blackvoid"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", help="existing PEM private key")
    parser.add_argument("--cert", help="existing PEM certificate")
    parser.add_argument("--key-dir", help="directory for a generated sample key (kept out of the repo)")
    parser.add_argument("--out-dir", default=str(SAMPLE_DIR))
    args = parser.parse_args()

    if bool(args.key) != bool(args.cert):
        parser.error("--key and --cert must be supplied together")
    if args.key and args.cert:
        key = load_key_material(args.key, args.cert)
    else:
        key_dir = Path(args.key_dir) if args.key_dir else Path(tempfile.mkdtemp(prefix="gxr-sample-key-"))
        key_dir.mkdir(parents=True, exist_ok=True)
        from gxr_tools.home_creator.signing import load_or_generate_key

        key = load_or_generate_key(key_dir / "sample.pem", key_dir / "sample.crt")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    apk_path = out_dir / "blackvoid.apk"
    result = build_black_void(apk_path, key)
    metadata = dict(result.metadata)
    metadata["compatibility"] = {
        "home_package": "com.samsung.android.app.xr.home",
        "tested_home_version": "1.0.02.4",
        "android_release": "14",
    }
    (out_dir / "blackvoid.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    (out_dir / "thumbnail.png").write_bytes(black_void_thumbnail_png(512))
    print(f"wrote {apk_path} ({result.size} bytes)")
    print(f"signature: {result.signature}")
    print(f"sha256: {result.sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
