"""Bounded, single-request protocol between the worker and offline converter."""

import os
import socket
import struct
from pathlib import Path
from app.config import limits, Invalid, MB

SOCKET = Path(os.getenv("CONVERTER_SOCKET", "/bridge/convert.sock"))
HEADER = struct.Struct("!8sQ")


def transfer(source, target, size):
    while size:
        block = source.read(min(MB, size))
        if not block:
            raise EOFError()
        target.write(block)
        size -= len(block)


def exchange(stream, kind, source, out):
    size = source.stat().st_size
    if size > limits["engineInputMB"] * MB:
        raise Invalid("size")
    stream.write(HEADER.pack(kind.encode("ascii"), size))
    with source.open("rb") as src:
        transfer(src, stream, size)
    stream.flush()
    status, length = HEADER.unpack(stream.read(HEADER.size))
    if status.rstrip(b"\0") != b"ok" or length == 0:
        raise Invalid("engine")
    if length > limits["outputMB"] * MB:
        raise Invalid("size")
    with out.open("xb") as dest:
        transfer(stream, dest, length)


def convert(kind, source, out):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(limits["engineSeconds"] + 10)
            sock.connect(str(SOCKET))
            with sock.makefile("rwb") as stream:
                exchange(stream, kind, source, out)
    except (OSError, EOFError, struct.error, AttributeError):
        raise Invalid("engine") from None
