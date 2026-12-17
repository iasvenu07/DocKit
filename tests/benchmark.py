"""Time local PDF and JPEG operations. Fixture generation is outside the clock."""

from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import os
import pikepdf
from PIL import Image
from app.services import process


def fixture(path, size):
    with pikepdf.new() as doc:
        for _ in range(10):
            page = doc.add_blank_page()
            page.Resources.XObject = pikepdf.Dictionary(
                Im=doc.make_stream(
                    os.urandom(size // 10),
                    Type=pikepdf.Name.XObject,
                    Subtype=pikepdf.Name.Image,
                    Width=1000,
                    Height=size // 10000,
                    ColorSpace=pikepdf.Name.DeviceGray,
                    BitsPerComponent=8,
                )
            )
            page.Contents = doc.make_stream(b"q 500 0 0 500 0 0 cm /Im Do Q")
        doc.save(path, compress_streams=False)


with TemporaryDirectory() as tmp:
    base = Path(tmp)
    for tool, count in [("merge", 2), ("split", 1), ("compress-image", 1)]:
        inputs = [base / str(i) for i in range(count)]
        for path in inputs:
            if tool == "compress-image":
                with Image.frombytes("RGB", (2500, 2226), os.urandom(2500 * 2226 * 3)) as image:
                    image.save(path, "JPEG", quality=90)
            else:
                fixture(path, 10_000_000 // count)
        timings = []
        for _ in range(5):
            start = perf_counter()
            process(tool, inputs, base / f"{tool}-{_}", {})
            timings.append(perf_counter() - start)
        print(
            tool,
            sum(p.stat().st_size for p in inputs),
            "bytes",
            timings,
            "median",
            median(timings),
        )
