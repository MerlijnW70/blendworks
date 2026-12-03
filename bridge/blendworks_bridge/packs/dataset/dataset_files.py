import json
import os
import struct
import zlib

import numpy as np

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
GREY = 0
RGB = 2


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def write_png(path, pixels):
    pixels = np.ascontiguousarray(pixels)
    height, width = pixels.shape[:2]
    if pixels.dtype == np.uint16:
        depth, colour, rows = 16, GREY, pixels.astype(">u2").reshape(height, -1).view(np.uint8)
    else:
        depth, colour, rows = 8, RGB if pixels.ndim == 3 else GREY, pixels.astype(np.uint8).reshape(height, -1)
    raw = np.concatenate([np.zeros((height, 1), dtype=np.uint8), rows], axis=1).tobytes()
    header = struct.pack(">IIBBBBB", width, height, depth, colour, 0, 0, 0)
    with open(path, "wb") as handle:
        handle.write(PNG_SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def read_png(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:8] != PNG_SIGNATURE:
        raise ValueError(f"{path} is not a PNG")
    position, header, compressed = 8, None, b""
    while position < len(data):
        length = struct.unpack(">I", data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        body = data[position + 8:position + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            compressed += body
        position += 12 + length
    width, height, depth, colour = header[:4]
    channels = 3 if colour == RGB else 1
    size = depth // 8
    raw = np.frombuffer(zlib.decompress(compressed), dtype=np.uint8).reshape(height, 1 + width * channels * size)
    if raw[:, 0].any():
        raise ValueError(f"{path} uses PNG row filters this reader does not undo")
    rows = raw[:, 1:]
    if size == 2:
        return rows.copy().view(">u2").astype(np.uint16).reshape(height, width)
    return rows.reshape(height, width, channels) if channels == 3 else rows.reshape(height, width)


def run_lengths(mask):
    flat = np.asarray(mask, dtype=bool).ravel(order="F")
    changes = np.flatnonzero(np.diff(flat.astype(np.int8))) + 1
    bounds = np.concatenate([[0], changes, [flat.size]])
    counts = np.diff(bounds).tolist()
    if flat.size and flat[0]:
        counts = [0] + counts
    return counts


def compressed_counts(counts):
    out = []
    for index, count in enumerate(counts):
        value = count - counts[index - 2] if index > 2 else count
        more = True
        while more:
            piece = value & 0x1F
            value >>= 5
            more = value != -1 if piece & 0x10 else value != 0
            if more:
                piece |= 0x20
            out.append(chr(piece + 48))
    return "".join(out)


def expanded_counts(text):
    counts, position = [], 0
    while position < len(text):
        value, shift, more = 0, 0, True
        while more:
            piece = ord(text[position]) - 48
            value |= (piece & 0x1F) << (5 * shift)
            more = bool(piece & 0x20)
            position += 1
            shift += 1
            if not more and piece & 0x10:
                value |= -1 << (5 * shift)
        if len(counts) > 2:
            value += counts[-2]
        counts.append(value)
    return counts


def rle(mask):
    height, width = mask.shape
    return {"size": [int(height), int(width)], "counts": compressed_counts(run_lengths(mask))}


def decoded(encoded):
    height, width = encoded["size"]
    flat = np.zeros(height * width, dtype=bool)
    position, value = 0, False
    for count in expanded_counts(encoded["counts"]):
        flat[position:position + count] = value
        position += count
        value = not value
    return flat.reshape((height, width), order="F")


def write_json(path, value):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=1, sort_keys=True, allow_nan=False)


def folder(root, *parts):
    path = os.path.join(root, *parts)
    os.makedirs(path, exist_ok=True)
    return path
