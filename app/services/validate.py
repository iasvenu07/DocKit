import zlib
from app.options import matches
import pikepdf as pdf
from PIL import Image
from app.config import Invalid, limits, MB


def check_magic(path, kind):
    with path.open("rb") as f:
        if not matches(f.read(8), kind):
            raise Invalid("format")


def decoded_size(obj, remaining):
    filters = obj.get("/Filter")
    raw_size = int(obj.Length)
    if raw_size < 0 or raw_size > remaining:
        raise Invalid("size")
    if filters is None or raw_size == 0:
        return raw_size
    names = (
        [str(filters[i]) for i in range(len(filters))]
        if isinstance(filters, pdf.Array)
        else [str(filters)]
    )
    if names == ["/FlateDecode"]:
        decoder = zlib.decompressobj()
        data = obj.read_raw_bytes()
        total = 0
        while data:
            total += len(decoder.decompress(data, MB))
            if total > remaining:
                raise Invalid("size")
            data = decoder.unconsumed_tail
        if not decoder.eof:
            raise Invalid("format")
        return total
    if names == ["/DCTDecode"] and obj.get("/Subtype") == pdf.Name.Image:
        return raw_size
    raise Invalid("encoding")


def validate(paths, kind, second=None, repair=False, password=None):
    remaining = limits["decodedMB"] * MB
    pages = 0
    for index, path in enumerate(paths):
        if index == 1 and second:
            kind = second
        check_magic(path, kind)
        if kind != "pdf":
            with Image.open(path, formats=["JPEG", "PNG"]) as im:
                if getattr(im, "is_animated", False):
                    raise Invalid("animated")
                pixels = im.width * im.height
                if pixels > (
                    limits["signaturePixels"] if second == "png" else limits["pixels"]
                ):
                    raise Invalid("size")
                remaining -= pixels * 4
                im.verify()
            if not second:
                pages += 1
        else:
            try:
                with pdf.open(path, attempt_recovery=repair, password=password or "") as doc:
                    if doc.is_encrypted and password is None:
                        raise Invalid("encrypted")
                    if not len(doc.pages):
                        raise Invalid("empty")
                    pages += len(doc.pages)
                    if pages > limits["pages"]:
                        raise Invalid("pages")
                    for obj in doc.objects:
                        if isinstance(obj, pdf.Stream):
                            if obj.get("/Subtype") == pdf.Name.Image:
                                w, h = int(obj.Width), int(obj.Height)
                                if min(w, h) <= 0 or w * h > limits["pixels"]:
                                    raise Invalid("size")
                                remaining -= w * h * 4
                            remaining -= decoded_size(obj, remaining)
            except pdf.PasswordError:
                raise Invalid("password" if password is not None else "encrypted") from None
        if remaining < 0:
            raise Invalid("size")
        if pages > limits["pages"]:
            raise Invalid("pages")
