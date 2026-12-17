"""Validate Office Open XML containers without extracting paths."""

import re
import stat
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED
from lxml import etree
from PIL import Image
from app.config import Invalid, limits, MB

MAIN = {
    "docx": ("word/document.xml", "wordprocessingml.document"),
    "xlsx": ("xl/workbook.xml", "spreadsheetml.sheet"),
    "pptx": ("ppt/presentation.xml", "presentationml.presentation"),
}


def check_xml(stream, name, part, content_type, counts):
    found = False
    parser = etree.iterparse(
        stream, events=("end",), resolve_entities=False, load_dtd=False, no_network=True
    )
    for _, element in parser:
        tag = etree.QName(element).localname
        if tag == "Override" and element.get("PartName") == "/" + part:
            found = element.get("ContentType") == content_type
        if tag == "Relationship":
            target = element.get("Target", "")
            if (
                element.get("TargetMode", "").lower() == "external"
                or re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:|^//", target)
                or "\\" in target
            ):
                raise Invalid("archive")
        if (
            tag in ("oleObject", "altChunk", "externalReference", "control")
            or "macroenabled" in element.get("ContentType", "").lower()
        ):
            raise Invalid("archive")
        if name.startswith("xl/worksheets/"):
            if tag == "row" and int(element.get("r", "0")) > limits["rows"]:
                raise Invalid("size")
            if tag == "c":
                counts["cells"] += 1
                if counts["cells"] > limits["cells"]:
                    raise Invalid("size")
        if name == "xl/workbook.xml" and tag == "sheet":
            counts["sheets"] += 1
            if counts["sheets"] > limits["sheets"]:
                raise Invalid("size")
        if name == "ppt/presentation.xml" and tag == "sldId":
            counts["slides"] += 1
            if counts["slides"] > limits["pages"]:
                raise Invalid("pages")
        element.clear()
        while element.getprevious() is not None:
            del element.getparent()[0]
    if parser.root.getroottree().docinfo.doctype:
        raise Invalid("archive")
    return found


def packages(paths, kind):
    part, mime = MAIN[kind]
    content_type = "application/vnd.openxmlformats-officedocument." + mime + ".main+xml"
    counts = {"cells": 0, "sheets": 0, "slides": 0}
    remaining = limits["decodedMB"] * MB
    try:
        for path in paths:
            with ZipFile(path) as archive:
                if len(archive.infolist()) > limits["entries"]:
                    raise Invalid("size")
                names = set()
                valid = False
                for info in archive.infolist():
                    name = info.filename
                    lower = name.casefold()
                    if (
                        lower in names
                        or name.startswith("/")
                        or "\\" in name
                        or ":" in name
                        or ".." in name.split("/")
                        or info.flag_bits & 1
                        or stat.S_ISLNK(info.external_attr >> 16)
                        or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or (
                            lower.endswith(".bin")
                            and not re.fullmatch(
                                r"(ppt|xl|word)/printersettings/printersettings[0-9]+[.]bin",
                                lower,
                            )
                        )
                        or lower.endswith((".exe", ".dll", ".zip", ".vbs", ".js"))
                        or any(
                            x in lower
                            for x in (
                                "/embeddings/",
                                "/activex/",
                                "/externallinks/",
                                "vbaproject",
                            )
                        )
                    ):
                        raise Invalid("archive")
                    names.add(lower)
                    remaining -= info.file_size
                    if (
                        remaining < 0
                        or info.file_size > max(info.compress_size, 1) * limits["archiveRatio"]
                    ):
                        raise Invalid("size")
                    with archive.open(info) as f:
                        if lower.endswith((".xml", ".rels")):
                            ok = check_xml(f, name, part, content_type, counts)
                            if name == "[Content_Types].xml":
                                valid = ok
                        elif "/media/" in lower or lower.endswith((".png", ".jpg", ".jpeg")):
                            with Image.open(f, formats=["JPEG", "PNG"]) as im:
                                pixels = im.width * im.height
                                remaining -= pixels * 4
                                if (
                                    pixels > limits["pixels"]
                                    or remaining < 0
                                    or getattr(im, "is_animated", False)
                                ):
                                    raise Invalid("size")
                                im.verify()
                        else:
                            while f.read(MB):
                                pass
                if not valid or part not in archive.namelist() or "_rels/.rels" not in names:
                    raise Invalid("archive")
    except (
        BadZipFile,
        etree.XMLSyntaxError,
        ValueError,
        OSError,
        KeyError,
        NotImplementedError,
    ):
        raise Invalid("archive") from None
