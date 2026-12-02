"""Grey rasters written byte for byte: 8 and 16-bit PNG and 32-bit float OpenEXR, so the same grid gives the same file on every host."""

import struct
import zlib

import numpy

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
EXR_MAGIC = 20000630
EXR_VERSION = 2
EXR_FLOAT = 2
EXR_NO_COMPRESSION = 0
PNG_LEVEL = 9


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png_bytes(values, depth):
    rows, columns = values.shape
    dtype = ">u2" if depth == 16 else "u1"
    data = numpy.ascontiguousarray(values[::-1].astype(dtype))
    raw = b"".join(b"\x00" + data[row].tobytes() for row in range(rows))
    header = struct.pack(">IIBBBBB", columns, rows, depth, 0, 0, 0, 0)
    return PNG_SIGNATURE + png_chunk(b"IHDR", header) + png_chunk(b"IDAT", zlib.compress(raw, PNG_LEVEL)) + png_chunk(b"IEND", b"")


def read_png(data):
    position = len(PNG_SIGNATURE)
    chunks, header = [], None
    while position < len(data):
        length = struct.unpack(">I", data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        body = data[position + 8:position + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            chunks.append(body)
        position += 12 + length
    columns, rows, depth = header[0], header[1], header[2]
    raw = zlib.decompress(b"".join(chunks))
    width = columns * (2 if depth == 16 else 1)
    lines = [raw[row * (width + 1) + 1:(row + 1) * (width + 1)] for row in range(rows)]
    values = numpy.frombuffer(b"".join(lines), dtype=">u2" if depth == 16 else "u1").reshape(rows, columns)
    return values[::-1].astype(numpy.int64)


def exr_attribute(name, kind, value):
    return name.encode() + b"\x00" + kind.encode() + b"\x00" + struct.pack("<i", len(value)) + value


def exr_bytes(values):
    rows, columns = values.shape
    channels = b"Y\x00" + struct.pack("<iBBBBii", EXR_FLOAT, 0, 0, 0, 0, 1, 1) + b"\x00"
    window = struct.pack("<iiii", 0, 0, columns - 1, rows - 1)
    header = b"".join([
        struct.pack("<ii", EXR_MAGIC, EXR_VERSION),
        exr_attribute("channels", "chlist", channels),
        exr_attribute("compression", "compression", bytes([EXR_NO_COMPRESSION])),
        exr_attribute("dataWindow", "box2i", window),
        exr_attribute("displayWindow", "box2i", window),
        exr_attribute("lineOrder", "lineOrder", bytes([0])),
        exr_attribute("pixelAspectRatio", "float", struct.pack("<f", 1.0)),
        exr_attribute("screenWindowCenter", "v2f", struct.pack("<ff", 0.0, 0.0)),
        exr_attribute("screenWindowWidth", "float", struct.pack("<f", 1.0)),
        b"\x00",
    ])
    line_bytes = columns * 4
    table_start = len(header)
    first = table_start + 8 * rows
    offsets = struct.pack(f"<{rows}Q", *[first + row * (8 + line_bytes) for row in range(rows)])
    flipped = numpy.ascontiguousarray(values[::-1].astype("<f4"))
    lines = b"".join(struct.pack("<ii", row, line_bytes) + flipped[row].tobytes() for row in range(rows))
    return header + offsets + lines


def read_exr(data):
    position = 8
    window = None
    while data[position] != 0:
        name_end = data.index(b"\x00", position)
        kind_end = data.index(b"\x00", name_end + 1)
        size = struct.unpack("<i", data[kind_end + 1:kind_end + 5])[0]
        if data[position:name_end] == b"dataWindow":
            window = struct.unpack("<iiii", data[kind_end + 5:kind_end + 5 + size])
        position = kind_end + 5 + size
    columns, rows = window[2] - window[0] + 1, window[3] - window[1] + 1
    position += 1 + 8 * rows
    values = numpy.empty((rows, columns), dtype=numpy.float32)
    for row in range(rows):
        values[row] = numpy.frombuffer(data[position + 8:position + 8 + columns * 4], dtype="<f4")
        position += 8 + columns * 4
    return values[::-1].astype(numpy.float64)
