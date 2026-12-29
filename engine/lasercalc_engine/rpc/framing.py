"""Length-prefixed UTF-8 JSON framing over anonymous OS pipes.

Format: 4-byte unsigned big-endian integer length header + UTF-8 JSON payload.
Immune to newline corruption and stray text framing ambiguities.
"""
from __future__ import annotations

import json
import struct
import threading
from typing import Any, BinaryIO

HEADER_STRUCT = struct.Struct(">I")
MAX_FRAME_BYTES = 16 * 1024 * 1024  # 16 MiB defensive cap per RPC frame


class FrameError(ValueError):
    """Raised when an incoming frame violates length or JSON encoding rules."""


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Non-standard JSON numeric constant: {value}")


def read_frame(stream: BinaryIO) -> dict[str, Any] | None:
    """Read a single length-prefixed JSON object frame. Returns None on clean EOF."""
    header = _read_exact(stream, HEADER_STRUCT.size)
    if header is None:
        return None
    (length,) = HEADER_STRUCT.unpack(header)
    if length == 0 or length > MAX_FRAME_BYTES:
        raise FrameError(f"Invalid frame length: {length}")
    payload = _read_exact(stream, length)
    if payload is None:
        raise FrameError("Unexpected EOF while reading frame payload")
    try:
        decoded = json.loads(
            payload.decode("utf-8"),
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise FrameError(f"Invalid UTF-8 JSON payload: {exc}") from exc
    if not isinstance(decoded, dict):
        raise FrameError("JSON-RPC frame must be an object")
    return decoded


def write_frame(stream: BinaryIO, obj: dict[str, Any], lock: threading.Lock | None = None) -> None:
    """Serialize and atomically write a length-prefixed UTF-8 JSON frame."""
    try:
        encoded = json.dumps(
            obj,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise FrameError(f"Outgoing frame is not strict JSON: {exc}") from exc
    if len(encoded) > MAX_FRAME_BYTES:
        raise FrameError(f"Outgoing frame exceeds max size: {len(encoded)}")
    frame = HEADER_STRUCT.pack(len(encoded)) + encoded
    if lock is not None:
        with lock:
            stream.write(frame)
            stream.flush()
    else:
        stream.write(frame)
        stream.flush()


def _read_exact(stream: BinaryIO, count: int) -> bytes | None:
    chunks = bytearray()
    while len(chunks) < count:
        chunk = stream.read(count - len(chunks))
        if not chunk:
            if not chunks:
                return None
            raise FrameError(f"Truncated stream: expected {count} bytes, got {len(chunks)}")
        chunks.extend(chunk)
    return bytes(chunks)
