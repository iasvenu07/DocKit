import shutil
from PIL import Image, ImageOps
from app.config import Invalid, limits, MB


def flatten(image):
    rgba = image.convert("RGBA")
    result = Image.new("RGB", rgba.size, "white")
    result.paste(rgba, mask=rgba.getchannel("A"))
    return result


def oriented(source):
    image = ImageOps.exif_transpose(source)
    alpha = "A" in image.getbands() or "transparency" in image.info
    image = image.convert("RGBA" if alpha else "RGB")
    image.info.clear()
    return image


def transform(tool, path, out, opt):
    with Image.open(path) as source:
        fmt = source.format
        if fmt == "PNG" and tool == "compress-image":
            image = ImageOps.exif_transpose(source)
        else:
            image = oriented(source)
    w, h = image.size
    if tool == "resize-image":
        width = opt["width"] or max(1, round(opt["height"] * w / h))
        height = opt["height"] or max(1, round(opt["width"] * h / w))
        if width * height > min(limits["pixels"], limits["decodedMB"] * MB // 4):
            raise Invalid("size")
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    elif tool == "crop-image":
        box = (
            w * opt["left"] // 100,
            h * opt["top"] // 100,
            w - w * opt["right"] // 100,
            h - h * opt["bottom"] // 100,
        )
        image = image.crop(box)
    elif tool == "rotate-image":
        image = image.rotate(-opt["clockwise"], expand=True)
    elif tool == "jpg-png":
        fmt = "PNG"
    elif tool == "png-jpg":
        fmt = "JPEG"
    if fmt == "JPEG":
        if image.mode != "RGB":
            image = flatten(image)
        image.save(out, "JPEG", quality=opt.get("quality", 95), optimize=True)
    else:
        image.save(out, "PNG", optimize=tool == "compress-image")
    if tool == "compress-image" and out.stat().st_size >= path.stat().st_size:
        shutil.copyfile(path, out)
