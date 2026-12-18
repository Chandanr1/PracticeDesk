"""Offline CPU recognition. Geometry and ink determine regions, never file names."""
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import tesserocr
from PIL import Image, ImageOps, ImageFilter

from .invoice import DATE, date_value
from .layout import Span

MAX_REGIONS = 600


def runs(profile, gap=0):
    ids = np.flatnonzero(profile)
    if not len(ids):
        return
    first = int(ids[0])
    for i in np.where(np.diff(ids) > gap + 1)[0]:
        yield first, int(ids[i])+1
        first = int(ids[i+1])
    yield first, int(ids[-1])+1


def deskew(mask, limit=4):
    small = Image.fromarray(mask.astype("uint8"))
    small.thumbnail((900, 900), Image.Resampling.NEAREST)

    def score(angle):
        profile = np.asarray(small.rotate(angle)).sum(axis=1).astype(float)
        return np.square(np.diff(profile)).sum()

    base = max(range(-limit, limit+1), key=score)
    best = max([base + i/10 for i in range(-6, 7)], key=score)
    return round(best, 1) if score(best) > score(0) * 1.04 else 0.


def upright(image, api):
    sample = image.convert("L")
    sample.thumbnail((1200, 1200))
    # Projection separates horizontal and vertical writing. Compare both polarities.
    pixels = np.asarray(sample) < 135
    start = 90 if pixels.mean(axis=0).var() > pixels.mean(axis=1).var() else 0
    scores = {}
    for angle in (start, start+180, (start+90) % 180, (start+90) % 180+180):
        preview = sample.rotate(angle, expand=True)
        api.SetPageSegMode(tesserocr.PSM.SPARSE_TEXT)
        api.SetImage(preview.crop((0, 0, preview.width, int(preview.height*.48))))
        api.Recognize()
        good = [v for v in api.AllWordConfidences() if v > 55]
        scores[angle] = sum(good)
        if len(good) >= 12 and sum(good)/len(good) > 82:
            break
    rotation = max(scores, key=scores.get)
    image = image.rotate(rotation, expand=True)
    skew = deskew(np.asarray(image.convert("L")) < 130)
    return image.rotate(skew, Image.Resampling.BICUBIC, fillcolor="white"), rotation, skew


@lru_cache(maxsize=1)
def model(directory):
    import onnxruntime as rt
    opts = rt.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    opts.log_severity_level = 3
    directory = Path(directory)
    session = rt.InferenceSession(str(directory/"ink.onnx"), opts, providers=["CPUExecutionProvider"])
    # Read only the literal, one-character alphabet in the hash-pinned model metadata.
    alphabet = (directory/"ink.yml").read_text(encoding="utf8").split("character_dict:\n")[1]
    keys = [line[4:] for line in alphabet.splitlines()]
    chars = [""] + [key[1:-1].replace("''", "'") if key.startswith("'") else key for key in keys] + [" "]
    if len(chars) != session.get_outputs()[0].shape[-1] or any(len(k) != 1 for k in chars[1:]):
        raise ValueError("invalid_ocr_model")
    return session, chars


def recognize(image, directory):
    session, chars = model(directory)
    width = min(1600, max(12, math.ceil(image.width*48/image.height)))
    rgb = np.asarray(image.convert("RGB").resize((width, 48)), dtype=np.float32)
    data = np.zeros((1, 3, 48, max(320, width)), dtype=np.float32)
    data[0, :, :, :width] = (rgb[:, :, ::-1].transpose(2, 0, 1)/127.5 - 1)
    scores = session.run(None, {session.get_inputs()[0].name: data})[0][0]
    tokens = scores.argmax(axis=1)
    keep = (tokens != 0) & (tokens != np.r_[-1, tokens[:-1]])
    text = "".join(chars[i] for i in tokens[keep]).strip()
    conf = float(scores[keep].max(axis=1).mean()) if keep.any() else 0.
    return text, round(conf, 4)


def masks(image):
    pixels = np.asarray(image)
    red, green, blue = pixels.transpose(2, 0, 1).astype(np.int16)
    gray = np.array(image.convert("L"))
    dark = gray < 145
    # Muted blue-grey type belongs to the printed layer. Treating a few such
    # pixels as pen strokes erases adjacent thin glyphs during mask dilation.
    blue_ink = (blue-red > 32) & (blue-green > 17) & (blue > 102)
    # Keep pale edges near a stronger pen stroke, even on a line of grey type.
    strong = blue_ink & (blue-red > 40)
    nearby = Image.fromarray(strong.astype("uint8")).filter(ImageFilter.MaxFilter(9))
    ink = (blue_ink & (np.asarray(nearby) > 0)) | ((red-blue > 50) & (red > 120))
    # Undo dark banners, leaving a margin at each edge of the coloured stripe.
    for top, bottom in runs(dark.mean(axis=1) > .55):
        if bottom-top < 6:
            gray[top:bottom] = 255
            continue
        for l, r in runs(dark[top:bottom].mean(axis=0) > .5, 12):
            if r-l > .25 * image.width:
                ink[top:bottom,l:r] = False
                gray[top:bottom,l:r] = 255-gray[top:bottom,l:r]
                gray[top:top+2,l:r] = gray[bottom-2:bottom,l:r] = 255
    ink[:, (dark.mean(axis=0) > .6)] = False
    erase = Image.fromarray(ink.astype("uint8")).filter(ImageFilter.MaxFilter(5))
    gray[np.asarray(erase) > 0] = 255
    gray[:, (gray < 160).mean(axis=0) > .55] = 255
    contrast = np.clip(255-(np.abs(blue-red)-12)*5, 0, 255).astype("uint8")
    return gray, ink, contrast


def regions(mask, ink):
    for top, bottom in runs(mask.sum(axis=1) >= 2, 3 if ink else 1):
        height = bottom-top
        if height < 5 or height > mask.shape[0] * .35:
            continue
        band = mask[top:bottom]
        for l, r in runs(band.any(axis=0), max(8, int(height * (.82 if ink else 1.1)))):
            ys = np.flatnonzero(band[:,l:r].any(axis=1))
            y, end = top+int(ys[0]), top+int(ys[-1])+1
            if r-l >= 3 and end-y >= 5 and mask[y:end,l:r].sum() >= 10:
                yield l, y, r, end


def straighten(crop):
    tilt = deskew(np.asarray(crop) < 190, 9)
    if tilt:
        crop = crop.rotate(tilt, Image.Resampling.BICUBIC, expand=True, fillcolor=255)
        bounds = crop.point(lambda v: 255 if v < 185 else 0).getbbox()
        if bounds:
            crop = crop.crop(bounds)
    return crop


def read_region(gray, box, ink, api, directory, original):
    l, y, r, end = box
    crop = Image.fromarray(gray[y:end,l:r])
    long_ink = ink and crop.width > 5*crop.height
    if long_ink:
        crop = straighten(crop)
    h = crop.height
    padded = ImageOps.expand(crop, max(2, int(h*.18)), fill=255)
    text, score = recognize(padded, directory)
    method = "ink" if ink else "paddle"
    conflict = False
    date = re.search(DATE, text)
    if ink or score < .94 or (date and not date_value(date[0])):
        # At most one tighter crop and one independent Tesseract read.
        if long_ink and score < .93:
            # A second colour separation suppresses overlapping dark printed strokes.
            colors = np.asarray(original.crop(box), dtype=np.int16)
            red, _, blue = colors.transpose(2, 0, 1)
            contrast = np.clip(255-(np.abs(blue-red)-20)*5, 0, 255)
            isolated = np.where(np.maximum(blue, red)>95, contrast, 255).astype("uint8")
            alt = recognize(ImageOps.expand(straighten(Image.fromarray(isolated)), 2, fill=255), directory)
        elif ink:
            raw = original.crop((l-2, y-2, r+2, end+2)).getchannel("R")
            alt = recognize(ImageOps.expand(ImageOps.autocontrast(raw), 4, fill=255), directory)
        else:
            alt = recognize(ImageOps.expand(crop, max(1, h//12), fill=255), directory)
        conflict = alt[1] > .8 and alt[0] != text
        if alt[1] > score:
            text, score = alt
        if score < .94 and not ink:
            api.SetPageSegMode(tesserocr.PSM.SINGLE_LINE)
            api.SetImage(padded.resize((min(2400, max(20, int(padded.width * 56/padded.height))), 56)))
            candidate, conf = api.GetUTF8Text().strip(), api.MeanTextConf()/100
            if candidate and conf > score:
                text, score, method = candidate, conf, "tesseract"
    if ink and (score < .65 or not re.search(r"[A-Za-z0-9]", text)
                or (len(text) <= 3 and (r-l) > h * 3)):
        return Span("", box, "ink", score, True)
    return Span(text, box, method, score, conflict or score < (.93 if ink else .87))


def check_punctuation(span, cleaned, api):
    """One independent read of long prose under ink. Never rewrite a number."""
    text = span.text
    if len(text.split()) < 8 or re.search(r"\d", text):
        return
    if text.endswith((".", "?", "!")) and not re.search(r"\w[,;:]\w", text):
        return
    crop = ImageOps.expand(cleaned, max(2, round(cleaned.height/4)), fill=255)
    api.SetPageSegMode(tesserocr.PSM.SINGLE_LINE)
    api.SetImage(crop.resize((min(2400, round(crop.width*48/crop.height)), 48)))
    alternative = api.GetUTF8Text().strip()
    confidence = api.MeanTextConf()/100
    # Require identical words in order. Only gaps and punctuation may change.
    if (confidence >= .9 and alternative.endswith((".", "?", "!"))
            and re.findall(r"\w+", alternative) == re.findall(r"\w+", text)):
        span.text, span.confidence, span.method = alternative, confidence, "tesseract"


def read(image, directory):
    with tesserocr.PyTessBaseAPI(path=str(directory), lang="eng") as api:
        aligned, rotation, skew = upright(image, api)
        gray, ink, contrast = masks(aligned)
        spans = []
        attempts = 0
        for colored, pixels, mask in [(False, gray, gray < 155), (True, contrast, ink)]:
            for box in regions(mask, colored):
                attempts += 1
                if attempts > MAX_REGIONS:
                    raise ValueError("region_limit")
                span = read_region(pixels, box, colored, api, directory, aligned)
                if span.text or colored:
                    spans.append(span)
        # Suppress fragments left by the ink mask alongside a crossed-out stroke.
        notes = [s for s in spans if s.method == "ink"]
        marks = [s for s in notes if not s.text]
        for s in spans:
            l, y, r, b = s.box
            if s.method == "ink" or not any(m.x < r and m.box[2] > l and m.box[1] < b
                                            and m.box[3] > y for m in notes):
                continue
            s.review = True
            # One extra pass for print under coloured strokes. Use the brightest
            # channel to keep black text, stopping short of the next printed cell.
            height = b-y
            right = min([aligned.width, r+2*height] + [v.x for v in spans if v.method != "ink"
                                                      and v.x >= r and y <= v.y <= b])
            mono = np.asarray(aligned.crop((l, y, right, b)), dtype=np.int16).max(axis=2)
            cleaned = Image.fromarray(np.clip((mono-80)*4, 0, 255).astype("uint8"))
            text, score = recognize(ImageOps.expand(cleaned, max(2, height//3), fill=255), directory)
            # A short fragment can score highly when the damaged suffix is missing.
            extends = len(text) >= len(s.text)+3 and text.startswith(s.text[:len(s.text)//2])
            if (score > s.confidence and len(text) >= .85 * len(s.text)) or (
                    extends and score >= max(.96, s.confidence-.015)):
                s.text, s.confidence, s.box, s.method = text, score, (l, y, right, b), "paddle"
                check_punctuation(s, cleaned, api)
        spans = [s for s in spans if s.method == "ink" or len(s.text) > 2 or not any(
            m.x - m.height <= s.x <= m.box[2] and abs(s.y-m.y) <= m.height for m in marks)]
    return spans, aligned.size, rotation, skew
