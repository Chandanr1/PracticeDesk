"""Geometry in upright page coordinates until the final evidence mapping."""
import math
import re
from dataclasses import dataclass


@dataclass
class Span:
    text: str
    box: tuple
    method: str = "native"
    confidence: float | None = None
    review: bool = False

    @property
    def x(self):
        return self.box[0]

    @property
    def y(self):
        return (self.box[1] + self.box[3]) / 2

    @property
    def height(self):
        return self.box[3] - self.box[1]


def merge(spans, separator=" "):
    scores = [s.confidence for s in spans if s.confidence is not None]
    left, top, right, bottom = zip(*(s.box for s in spans))
    return Span(separator.join(s.text for s in spans),
                (min(left), min(top), max(right), max(bottom)),
                "+".join(sorted({s.method for s in spans})), min(scores, default=None),
                any(s.review for s in spans))


def lines(spans):
    """Group by baseline, then join word runs separated by ordinary spaces."""
    rows = []
    for s in sorted(spans, key=lambda a: a.y):
        if not rows or s.y - rows[-1][0].y > .55 * max(s.height, rows[-1][0].height):
            rows.append([])
        rows[-1].append(s)
    for row in rows:
        runs = []
        for s in sorted(row, key=lambda a: a.x):
            if (not runs or s.x - runs[-1][-1].box[2] > 1.05 * max(s.height, runs[-1][-1].height)
                    or s.method == "ink" or runs[-1][-1].method == "ink"):
                runs.append([])
            runs[-1].append(s)
        yield [merge(run) for run in runs]


def reading_order(rows, width):
    """Read adjacent address cards and parallel prose columns before the next column."""
    i = 0
    while i < len(rows):
        row = rows[i]
        pair = len(row) == 2 and row[1].x - row[0].box[2] > width * .04
        parties = pair and any(re.search(r"\b(supplier|seller|vendor|buyer|bill to|from|consignee|ship to)\b",
                                         s.text, re.I) for s in row)
        prose = pair and i+2 < len(rows) and all(
            len(r) == 2 and all(abs(s.x-ref.x) < .03*width and len(s.text.split()) >= 4
                                for s, ref in zip(r, row)) for r in rows[i:i+3])
        if (parties or prose) and not re.search(r"\d", row[1].text[:2]):
            split = row[1].x - .03 * width
            columns = [[], []]
            j = i
            while j < len(rows):
                current = rows[j]
                if len(current) > 2 or any(s.x < split < s.box[2] for s in current):
                    break
                if j > i and current[0].y - rows[j-1][0].y > 4 * max(current[0].height, row[0].height):
                    break
                for span in current:
                    columns[int(span.x >= split)].append([span])
                j += 1
            if j > i:
                yield from columns[0]
                yield from columns[1]
                i = j
                continue
        yield row
        i += 1


def inverse_matrix(width, height, source_width, source_height, degrees):
    # PIL rotates counterclockwise. Map pixel edges about the two image centres.
    angle = math.radians(degrees)
    c, s = math.cos(angle), math.sin(angle)
    return [c/source_width, -s/source_width, .5 + (-c*width+s*height)/(2*source_width),
            s/source_height, c/source_height, .5 - (s*width+c*height)/(2*source_height)]


def original_box(rect, matrix):
    a, b, c, d, e, f = matrix
    corners = [(a*x+b*y+c, d*x+e*y+f) for x in rect[::2] for y in rect[1::2]]
    xs, ys = zip(*corners)
    return [round(min(1., max(0., float(z))), 7) for z in (min(xs), min(ys), max(xs), max(ys))]
