from zipfile import ZipFile
import shutil
import pikepdf as pdf
from app.config import limits, MB, Invalid


def bound(path):
    if path.stat().st_size > limits["outputMB"] * MB:
        raise Invalid("size")


def merge(paths, out):
    with pdf.new() as result:
        for path in paths:
            with pdf.open(path) as src:
                result.pages.extend(src.pages)
        result.save(out)


def split(path, out):
    with pdf.open(path) as src, ZipFile(out, "w") as archive:
        for i, page in enumerate(src.pages, 1):
            with pdf.new() as dest:
                dest.pages.append(page)
                tmp = out.with_suffix(".part")
                dest.save(tmp)
                bound(tmp)
                archive.write(tmp, f"page-{i:04}.pdf")
                tmp.unlink()
                bound(out)


def compress(path, out):
    with pdf.open(path) as doc:
        doc.save(
            out,
            object_stream_mode=pdf.ObjectStreamMode.generate,
            recompress_flate=True,
            compress_streams=True,
        )
    if out.stat().st_size >= path.stat().st_size:
        shutil.copyfile(path, out)
