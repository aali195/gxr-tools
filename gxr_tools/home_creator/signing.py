"""Signing and certificate helpers for data-only home APKs."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from .vendor.sign_apk import verify as _verify
from .vendor.sign_apk import zipdata as _zipdata
from .vendor.sign_apk.keys import KeyMaterial, generate_debug_key, load_pem, save_pem
from .vendor.sign_apk.signer import sign_apk as _sign_apk
from .vendor.sign_apk.v2sign import APK_SIGNATURE_SCHEME_V2_BLOCK_ID
from .vendor.sign_apk.v3sign import APK_SIGNATURE_SCHEME_V3_BLOCK_ID


def generate_key_material(common_name: str = "GXR Home Creator") -> KeyMaterial:
    return generate_debug_key(common_name=common_name, key_size=2048, valid_days=10000)


def save_key_material(key: KeyMaterial, key_path: str | Path, cert_path: str | Path) -> None:
    Path(key_path).parent.mkdir(parents=True, exist_ok=True)
    save_pem(key, str(key_path), str(cert_path))
    if os.name != "nt":
        # The private key must not be world-readable when the creator is used
        # on Linux or macOS.
        try:
            Path(key_path).chmod(0o600)
        except OSError:
            pass


def load_key_material(key_path: str | Path, cert_path: str | Path, password: bytes | None = None) -> KeyMaterial:
    return load_pem(str(key_path), str(cert_path), password)


def load_or_generate_key(key_path: str | Path, cert_path: str | Path) -> KeyMaterial:
    """Reuse the local signing key, creating one on first use."""
    if Path(key_path).exists() and Path(cert_path).exists():
        return load_key_material(key_path, cert_path)
    key = generate_key_material()
    save_key_material(key, key_path, cert_path)
    return key


def sign_home_apk(input_path: str | Path, output_path: str | Path, key: KeyMaterial) -> dict:
    return _sign_apk(
        str(input_path),
        str(output_path),
        key,
        v2=True,
        v3=True,
        v4=False,
        min_sdk_version=26,
    )


def certificate_signature_decimal(certificate: x509.Certificate) -> str:
    """Match Java's X509Certificate.getSignature() rendered with append(byte).

    Home stores this exact signed-decimal form in ``download_apk_signature``;
    it is not a hex fingerprint.
    """
    return "".join(str(byte if byte < 128 else byte - 256) for byte in certificate.signature)


def certificate_sha256(certificate: x509.Certificate) -> str:
    return hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).hexdigest()


def read_apk_certificate(path: str | Path) -> x509.Certificate:
    """Extract the first v2/v3 signing certificate from an APK."""
    data = Path(path).read_bytes()
    sections = _zipdata.find_eocd(data)
    block = _zipdata.find_existing_signing_block(data, sections)
    if block is None:
        raise ValueError("APK has no signing block")
    for pair_id, value in block.id_value_pairs:
        if pair_id == APK_SIGNATURE_SCHEME_V2_BLOCK_ID:
            scheme = "v2"
        elif pair_id == APK_SIGNATURE_SCHEME_V3_BLOCK_ID:
            scheme = "v3"
        else:
            continue
        signers = _verify._read_u32_prefixed_list(_verify._read_u32_prefixed_list(value)[0])
        if not signers:
            continue
        parts = _verify._parse_signer(signers[0], scheme)
        cert_ders = _verify._read_u32_prefixed_list(parts["certificates"])
        if not cert_ders:
            continue
        return x509.load_der_x509_certificate(cert_ders[0])
    raise ValueError("APK has no v2/v3 signing certificate")


def apk_signature_metadata(path: str | Path) -> dict:
    certificate = read_apk_certificate(path)
    return {
        "signature": certificate_signature_decimal(certificate),
        "certificate_sha256": certificate_sha256(certificate),
        "subject": certificate.subject.rfc4514_string(),
    }
