from reportlab import rl_config
from app.services import pdf, convert, organize, edit, images
from app.options import normalized
from app.services.validate import validate
from app.config import tools


# Keep generated streams readable by the restricted PDF filter validator.
rl_config.useA85 = 0


def process(tool, paths, out, options):
    spec = tools[tool]
    options = normalized(spec, options, len(paths))
    if spec["accept"] in ("docx", "xlsx", "pptx"):
        from app.services.packages import packages

        packages(paths, spec["accept"])
    elif spec["accept"] not in ("html", "csv"):
        validate(
            paths,
            spec["accept"],
            spec.get("second") or spec.get("attachment"),
            tool == "repair",
        )
    match tool:
        case "summarize" | "translate" | "ask":
            from app.services import intelligence

            intelligence.process(tool, paths[0], out, options)
        case "csv-xlsx" | "xlsx-csv" | "merge-xlsx" | "split-xlsx":
            from app.services import excel

            excel.convert(tool, paths, out, options)
        case (
            "docx-pdf"
            | "pptx-pdf"
            | "xlsx-pdf"
            | "html-pdf"
            | "pdf-a"
            | "ocr"
            | "pdf-docx"
            | "pdf-pptx"
            | "pdf-xlsx"
        ):
            from app.services import office

            office.convert(tool, paths[0], out)
        case "redact" | "sign" | "compare":
            from app.services import security

            security.process(tool, paths, out, options)
        case "merge":
            pdf.merge(paths, out)
        case "split":
            pdf.split(paths[0], out)
        case "compress":
            pdf.compress(paths[0], out)
        case "remove" | "extract" | "reorder" | "repair":
            organize.organize(tool, paths[0], out, options)
        case "rotate" | "numbers" | "crop" | "watermark" | "metadata":
            edit.edit(tool, paths, out, options)
        case (
            "compress-image"
            | "resize-image"
            | "rotate-image"
            | "crop-image"
            | "jpg-png"
            | "png-jpg"
            | "strip-exif"
        ):
            images.transform(tool, paths[0], out, options)
        case "jpg-pdf" | "scan":
            convert.jpg_pdf(paths, out)
        case "pdf-jpg":
            convert.pdf_jpg(paths[0], out, **options)
        case _:
            raise ValueError()
    pdf.bound(out)
