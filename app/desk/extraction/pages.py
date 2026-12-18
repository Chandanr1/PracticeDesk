"""Decode bounded byte streams. PDF coordinates are converted to displayed page pixels."""
import math
from contextlib import closing
from io import BytesIO

import pypdfium2 as pdf
from PIL import Image

from . import ocr
from .layout import Span, inverse_matrix, lines, merge, original_box, reading_order

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 25_000_000
MAX_PAGES = 100
MAX_CHARS = 100_000


class ExtractionError(ValueError):
    """Only a stable, public failure code crosses the service boundary."""


def dimensions(w, h):
    if min(w, h) < 1 or max(w, h) > 20000 or w*h > MAX_PIXELS:
        raise ExtractionError("pixel_limit")


def pdf_box(rect, bounds, rotation, w, h):
    left, bottom, right, top = bounds
    coords = []
    for x in rect[::2]:
        for y in rect[1::2]:
            u, v = (x-left)/(right-left), (top-y)/(top-bottom)
            for _ in range(rotation//90):
                u, v = 1-v, u
            coords.append((min(w, max(0, u*w)), min(h, max(0, v*h))))
    xs, ys = zip(*coords)
    return min(xs), min(ys), max(xs), max(ys)


def native(page, size):
    bounds = page.get_bbox()
    rotation = page.get_rotation()
    pixels_per_point = size[0]/page.get_width()

    def box(rect):
        return pdf_box(rect, bounds, rotation, *size)

    images = [box(o.get_bounds()) for o in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])]
    words = []
    with closing(page.get_textpage()) as text:
        count = text.count_chars()
        if count > MAX_CHARS:
            raise ExtractionError("text_limit")
        current = []
        for i in range(count):
            code = pdf.raw.FPDFText_GetUnicode(text, i)
            char = chr(code) if 0 < code <= 0x10ffff else " "
            if not char.isprintable() or char.isspace():
                if current:
                    words.append(merge(current, ""))
                    current = []
                continue
            rect = box(text.get_charbox(i))
            if rect[2] <= rect[0] or rect[3] <= rect[1]:
                continue
            if current:
                prev = current[-1]
                em = pdf.raw.FPDFText_GetFontSize(text, i) * pixels_per_point
                if (rect[0] - prev.box[2] > .55 * em or rect[0] < prev.x - .25 * em
                        or abs((rect[1]+rect[3])/2-prev.y) > .88 * em):
                    words.append(merge(current, ""))
                    current = []
            current.append(Span(char, rect))
        if current:
            words.append(merge(current, ""))
    return words, images


def sources(data):
    if len(data) > MAX_BYTES:
        raise ExtractionError("size_limit")
    if data.startswith(b"%PDF-"):
        with pdf.PdfDocument(data) as document:
            if not 1 <= len(document) <= MAX_PAGES:
                raise ExtractionError("page_limit")
            for idx in range(len(document)):
                with closing(document[idx]) as page:
                    w, h = page.get_size()
                    if not (0 < w <= 20000 and 0 < h <= 20000):
                        raise ExtractionError("pixel_limit")
                    scale = min(2., 3200/max(w, h))
                    size = (math.ceil(w*scale), math.ceil(h*scale))
                    dimensions(*size)
                    words, images = native(page, size)
                    bitmap = page.render(scale=scale)
                    try:
                        yield bitmap.to_pil().convert("RGB"), words, images, page.get_rotation(), scale
                    finally:
                        bitmap.close()
    elif data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        with Image.open(BytesIO(data), formats=("PNG", "JPEG")) as source:
            dimensions(*source.size)
            if getattr(source, "n_frames", 1) != 1:
                raise ExtractionError("animated_image")
            image = source.convert("RGBA")
            rgb = Image.new("RGB", image.size, "white")
            rgb.paste(image, mask=image.getchannel("A"))
            yield rgb, [], [], 0, 1.
    else:
        raise ExtractionError("unsupported_format")


def analyze(source, directory):
    image, words, images, rotation, scale = source
    w, h = image.size
    angle = skew = 0
    size = image.size
    identity = inverse_matrix(w, h, w, h, 0)
    chars = "".join(s.text for s in words)
    weak = sum(ch.isalnum() for ch in chars) < 10 or chars.count("\ufffd") > .1 * len(chars)
    large = [b for b in images if (b[2]-b[0])*(b[3]-b[1]) >= .025*w*h]
    route = "native"
    if weak or large:
        if not all((directory/name).is_file() for name in ("eng.traineddata", "ink.onnx", "ink.yml")):
            raise ExtractionError("ocr_unavailable")
        if weak:
            spans, size, angle, skew = ocr.read(image, directory)
            if any(s.text for s in spans):
                words = spans
                route = "ocr"
            elif not chars:
                raise ExtractionError("unreadable_page")
        else:
            # Recognize image regions in place. Native glyphs own overlapping locations.
            if len(large) > 12:
                raise ExtractionError("image_region_limit")
            for rect in large:
                left, top, right, bottom = map(round, rect)
                if min(right-left, bottom-top) < 32:
                    continue
                crop = image.crop((left, top, right, bottom))
                extra, aligned, turn, tilt = ocr.read(crop, directory)
                matrix = inverse_matrix(*aligned, *crop.size, turn+tilt)
                for s in extra:
                    a, b, c, d = original_box(s.box, matrix)
                    s.box = (left+a*crop.width, top+b*crop.height,
                             left+c*crop.width, top+d*crop.height)
                    if not any(v.x < s.box[2] and v.box[2] > s.x
                               and v.box[1] < s.box[3] and v.box[3] > s.box[1] for v in words):
                        words.append(s)
                route = "mixed"
                rect_index = images.index(rect)
                images[rect_index] = {"source_rect": rect, "rotation": turn, "deskew": tilt,
                                      "aligned_to_crop": matrix, "aligned_size": aligned}
    if not any(x.text.strip() for x in words):
        raise ExtractionError("unreadable_page")
    transform = {"pdf_rotation": rotation, "render_scale": scale, "source_size": (w, h),
                 "rotation_ccw": angle, "deskew_ccw": skew, "aligned_size": size,
                 "to_original": inverse_matrix(*size, w, h, angle+skew) if angle or skew else identity,
                 "images": images}
    return list(reading_order(list(lines(words)), size[0])), transform, route
