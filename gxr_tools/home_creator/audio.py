"""OGG Vorbis/Opus inspection and ambisonic normalization for home sounds.

Home plays ambient audio as first-order ambisonics and expects four channels.
The creator keeps mono/stereo source files for preview but converts them to a
four-channel Ogg Vorbis ambisonic file when building the APK.
"""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

MAX_AUDIO_BYTES = 25 * 1024 * 1024
MIN_SAMPLE_RATE = 8_000
MAX_SAMPLE_RATE = 192_000
AMBIENT_CHANNELS = 4
_INV_SQRT_2 = 0.7071067811865476


class AudioError(ValueError):
    """Raised when an ambient sound is not a supported OGG file."""


@dataclass
class AudioInfo:
    path: Path
    codec: str
    sample_rate: int
    channels: int
    duration: float
    size: int


def _iter_pages(data: bytes):
    """Yield ``(granule, payload)`` for each structurally valid OGG page."""
    pos = 0
    total = len(data)
    while pos + 27 <= total:
        if data[pos : pos + 4] != b"OggS":
            raise AudioError("the file is not an OGG stream")
        segment_count = data[pos + 26]
        table_end = pos + 27 + segment_count
        if table_end > total:
            raise AudioError("truncated OGG segment table")
        segments = data[pos + 27 : table_end]
        payload_end = table_end + sum(segments)
        if payload_end > total:
            raise AudioError("truncated OGG page")
        granule = struct.unpack_from("<q", data, pos + 6)[0]
        yield granule, data[table_end:payload_end]
        pos = payload_end


def _first_packet(data: bytes) -> bytes:
    """Return the first page payload, which contains the identification header."""
    for _granule, payload in _iter_pages(data):
        return payload
    return b""


def inspect_ogg(path: str | Path, *, max_bytes: int = MAX_AUDIO_BYTES) -> AudioInfo:
    source = Path(path)
    try:
        size = source.stat().st_size
        data = source.read_bytes()
    except OSError as exc:
        raise AudioError(f"could not read audio: {exc}") from exc
    if size == 0:
        raise AudioError("the audio file is empty")
    if size > max_bytes:
        raise AudioError(f"audio is larger than {max_bytes // (1024 * 1024)} MB")

    first = _first_packet(data)
    last_granule = -1
    for granule, _payload in _iter_pages(data):
        if granule >= 0:
            last_granule = granule

    if first[:7] == b"\x01vorbis":
        if len(first) < 30:
            raise AudioError("truncated Vorbis identification header")
        channels = first[11]
        sample_rate = struct.unpack_from("<I", first, 12)[0]
        codec = "vorbis"
        duration = (last_granule / sample_rate) if last_granule > 0 and sample_rate else 0.0
    elif first[:8] == b"OpusHead":
        if len(first) < 19:
            raise AudioError("truncated Opus identification header")
        channels = first[9]
        pre_skip = struct.unpack_from("<H", first, 10)[0]
        sample_rate = struct.unpack_from("<I", first, 12)[0] or 48_000
        codec = "opus"
        duration = ((last_granule - pre_skip) / 48_000) if last_granule > pre_skip else 0.0
    else:
        raise AudioError("only OGG Vorbis and OGG Opus audio are supported")

    if not 1 <= channels <= 8:
        raise AudioError("unsupported channel count")
    if not MIN_SAMPLE_RATE <= sample_rate <= MAX_SAMPLE_RATE:
        raise AudioError("unsupported sample rate")
    if duration <= 0:
        raise AudioError("could not determine audio duration")

    return AudioInfo(
        path=source,
        codec=codec,
        sample_rate=sample_rate,
        channels=channels,
        duration=round(duration, 2),
        size=size,
    )


def to_first_order_ambisonic(data: bytes, info: AudioInfo) -> tuple[bytes, AudioInfo]:
    """Convert mono/stereo OGG audio to four-channel first-order ambisonics.

    Home always attaches ``SoundFieldAttributes(FIRST_ORDER)`` to the ambient
    player. Stereo input is rejected by the headset's spatial mixer, so encode
    left/right into the horizontal AmbiX W/Y channels. Four-channel input is
    already treated as a soundfield and is passed through unchanged.
    """
    if info.channels == AMBIENT_CHANNELS:
        return data, info
    if info.channels not in (1, 2):
        raise AudioError(
            f"Home ambient audio must be mono, stereo or 4-channel; {info.channels} channels are not supported"
        )

    try:
        import soundfile as sf
    except ImportError as exc:  # pragma: no cover - packaging always includes it
        raise AudioError("soundfile is required to convert ambient audio for Home") from exc

    output = io.BytesIO()
    try:
        with sf.SoundFile(io.BytesIO(data)) as source:
            with sf.SoundFile(
                output,
                mode="w",
                samplerate=source.samplerate,
                channels=AMBIENT_CHANNELS,
                format="OGG",
                subtype="VORBIS",
            ) as target:
                while True:
                    block = source.read(48_000, dtype="float32", always_2d=True)
                    if not len(block):
                        break
                    left = block[:, 0]
                    right = block[:, 1] if block.shape[1] > 1 else left
                    w = (left + right) * _INV_SQRT_2
                    y = (left - right) * _INV_SQRT_2
                    silence = np.zeros_like(w)
                    target.write(np.stack([w, y, silence, silence], axis=1))
    except Exception as exc:
        raise AudioError(f"could not convert ambient audio to 4-channel ambisonics: {exc}") from exc

    converted = output.getvalue()
    return converted, replace(info, codec="vorbis", channels=AMBIENT_CHANNELS, size=len(converted))


def waveform_peaks(path: str | Path, buckets: int = 240) -> list[float]:
    """Return normalized absolute peaks for a compact UI waveform."""
    buckets = max(32, min(int(buckets), 1024))
    try:
        import soundfile as sf
    except ImportError as exc:  # pragma: no cover - packaging always includes it
        raise AudioError("soundfile is required to read ambient audio") from exc

    try:
        with sf.SoundFile(Path(path)) as source:
            total = len(source)
            if total <= 0:
                return []
            width = max(1, (total + buckets - 1) // buckets)
            peaks = np.zeros(buckets, dtype=np.float32)
            position = 0
            while True:
                block = source.read(48_000, dtype="float32", always_2d=True)
                if not len(block):
                    break
                values = np.max(np.abs(block), axis=1)
                indexes = np.minimum((position + np.arange(len(values))) // width, buckets - 1)
                np.maximum.at(peaks, indexes, values)
                position += len(values)
    except AudioError:
        raise
    except Exception as exc:
        raise AudioError(f"could not read audio waveform: {exc}") from exc

    maximum = float(peaks.max())
    if maximum > 0:
        peaks = peaks / maximum
    return [round(float(value), 4) for value in peaks]


def audio_summary(info: AudioInfo) -> str:
    minutes, seconds = divmod(int(round(info.duration)), 60)
    duration = f"{minutes}:{seconds:02d}"
    return f"{info.codec} - {info.sample_rate} Hz - {info.channels} ch - {duration} - {info.size / 1024 / 1024:.2f} MB"
