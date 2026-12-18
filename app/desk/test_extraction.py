import json
from copy import deepcopy
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from django.conf import settings
from django.core.management import call_command
from PIL import Image, ImageDraw, ImageFont

from .extraction import ExtractionError, extract, validate
from .extraction.blocks import add_page
from .extraction.invoice import invoice
from .extraction.layout import Span, inverse_matrix, original_box, reading_order
from .extraction.ocr import check_punctuation, masks
from .extraction.pages import MAX_BYTES, analyze, dimensions
from .extraction.schema import VERSION
from .extraction.tables import decimal_text, tables


def line(y, *parts):
    return [Span(text, (x, y, x+70, y+16)) for x, text in zip((25, 350, 480, 650, 790), parts) if text]


def structured(*pages):
    result = dict(schema=VERSION, document_id="synthetic", pages=[], tables=[], sections=[], warnings=[])
    for rows in pages:
        add_page(result, rows, {"aligned_size": [950, 750],
                                "to_original": inverse_matrix(950, 750, 950, 750, 0)}, "native")
    tables(result)
    invoice(result)
    validate(result)
    return result


def raster(format="PNG", angle=0):
    im = Image.new("RGB", (1050, 780), "white")
    draw = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=27)
    for row in [line(40, "Invoice No. AB-987"),
                line(100, "Vendor: Rowan Pottery"), line(160, "Customer: Cloud Gallery"),
                line(220, "Issued 2026-11-07 USD"),
                line(320, "Product", "Price", "Quantity", "Amount"),
                line(385, "Blue bowl", "50.00", "2", "100.00"),
                line(450, "Free sample", "0.00", "1", "0.00"),
                line(535, "VAT 7%: USD 7.00"), line(590, "Discount: USD 2.00"),
                line(655, "Grand total: USD 105.00")]:
        for s in row:
            draw.text((s.x, s.box[1]), s.text, font=font, fill="black")
    data = BytesIO()
    im.rotate(angle, expand=True).save(data, format, quality=95)
    return data.getvalue()


class ExtractionTests(TestCase):
    def test_muted_print_survives_near_coloured_ink(self):
        im = Image.new("RGB", (120, 60), "white")
        draw = ImageDraw.Draw(im)
        draw.line((20, 20, 20, 35), fill=(101, 114, 135), width=2)
        draw.line((40, 20, 65, 35), fill=(20, 65, 190), width=2)
        gray, ink, _ = masks(im)
        self.assertFalse(ink[25, 20])
        self.assertLess(gray[25, 20], 155)
        self.assertEqual(im.getpixel((48, 25)), (20, 65, 190))
        self.assertTrue(ink[25, 48])
        self.assertEqual(gray[25, 48], 255)

    def test_punctuation_guard_with_mocked_second_read(self):
        api = Mock()
        api.MeanTextConf.return_value = 93
        line = "Return one signed,copy to the issuing warehouse office"
        span = Span(line, (0, 0, 500, 18), "paddle", .95, True)
        crop = Image.new("L", (500, 18), 255)
        api.GetUTF8Text.return_value = line.replace("one", "two")+"."
        check_punctuation(span, crop, api)
        self.assertEqual(span.text, line)
        api.GetUTF8Text.return_value = line.replace(",", " ")+"."
        check_punctuation(span, crop, api)
        self.assertEqual(span.text, api.GetUTF8Text.return_value)
        self.assertTrue(span.review)
        numeric = Span(line+" 18.00", span.box)
        api.reset_mock()
        check_punctuation(numeric, crop, api)
        api.SetImage.assert_not_called()

    def test_mixed_page_keeps_native_layer_and_adds_only_new_text(self):
        image = Image.new("RGB", (850, 400), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=36)
        draw.text((80, 55), "Warehouse notice", fill="black", font=font)
        draw.text((80, 210), "Delivery 824", fill="black", font=font)
        words = [Span("Warehouse notice", (75, 45, 420, 105))]
        rows, transform, method = analyze((image, words, [(0, 0, 850, 400)], 0, 1), settings.TESSDATA)
        self.assertEqual(method, "mixed")
        self.assertEqual([s.text for row in rows for s in row], ["Warehouse notice", "Delivery 824"])
        self.assertEqual(rows[0][0].method, "native")
        self.assertIn("aligned_to_crop", transform["images"][0])

    def test_parallel_prose_and_adjacent_party_cards_are_column_first(self):
        rows = [line(20+i*24, f"Left paragraph line {i}", f"Right paragraph line {i}") for i in range(3)]
        ordered = list(reading_order(rows, 620))
        self.assertEqual([r[0].text for r in ordered], [s.text for column in zip(*rows) for s in column])
        cards = [line(20, "Supplier", "Buyer"), line(48, "Aurelia", "Delta"),
                 line(76, "GSTIN: A112", "GSTIN: B113")]
        d = structured([line(0, "Invoice A-32"), *reading_order(cards, 620)])
        self.assertEqual(d["fields"]["seller_gstin"]["raw"], "A112")
        self.assertEqual(d["fields"]["buyer_gstin"]["raw"], "B113")

    def test_page_carries_without_a_repeated_header(self):
        d = structured([line(20, "Product", "Price", "Quantity", "Amount"),
                        line(48, "Vase", "10.00", "2", "20.00")],
                       [line(53, "Tray", "3.10", "1", "3.10"), line(95, "Total: USD 23.10")])
        table = d["tables"][0]
        self.assertEqual(table["rows"][1]["header"], table["headers"][0])
        self.assertEqual(table["rows"][1]["anchor"]["page"], 2)
        self.assertEqual(d["reconciliation"]["status"], "balanced")

    def test_different_order_zero_missing_and_signed_adjustment(self):
        d = extract(raster(), "fresh")
        self.assertEqual(d["fields"]["seller"]["value"], "Rowan Pottery")
        self.assertEqual(d["fields"]["buyer"]["value"], "Cloud Gallery")
        self.assertEqual(d["fields"]["invoice_number"]["value"], "AB-987")
        self.assertEqual(d["fields"]["date"]["value"], "2026-11-07")
        self.assertIsNone(d["fields"]["manufacturer"])
        row = d["tables"][0]["rows"][1]["cells"]
        self.assertEqual(row["unit_price"]["value"], "0.00")
        self.assertIsNone(row["unit"])
        self.assertEqual(d["adjustments"][0]["value"], "-2.00")
        self.assertEqual(d["reconciliation"]["computed"], "105.00")
        self.assertEqual(d["reconciliation"]["status"], "balanced")
        validate(json.loads(json.dumps(d)))

    def test_rotated_jpeg_maps_to_source(self):
        d = extract(raster("JPEG", 90), "rotated")
        self.assertEqual(d["pages"][0]["transform"]["rotation_ccw"], 270)
        x, y, r, b = d["fields"]["invoice_number"]["anchor"]["box"]
        self.assertLess(x, .1)
        self.assertGreater(b, .94)
        self.assertLess(r, .15)
        self.assertGreater(y, .48)
        self.assertEqual(d["reconciliation"]["status"], "balanced")

    def test_reference_header_repeat_negative_and_tolerance(self):
        header = line(125, "SKU", "Description", "Qty/UOM", "Rate", "Amount")
        for total, status in [("-6.01", "balanced"), ("-5.98", "mismatch")]:
            d = structured([line(5, "Credit note CN-44"), line(30, "Original invoice: INV-43"),
                            header, line(160, "K-2", "Jar", "1 PC", "-2.00", "-2.00"),
                            line(210, "Page subtotal: USD -2.00")],
                           [header, line(170, "K-2", "Jar", "2 PC", "-2.00", "-4.00"),
                            line(220, "Amount due: USD "+total)])
            self.assertEqual(d["fields"]["original_reference"]["value"], "INV-43")
            self.assertEqual(d["reconciliation"]["computed"], "-6.00")
            self.assertEqual(d["reconciliation"]["status"], status)
            table = d["tables"][0]
            self.assertEqual(len(table["rows"]), 2)
            self.assertEqual(table["rows"][1]["header"], table["headers"][1])
            self.assertEqual(table["rows"][1]["cells"]["unit"]["value"], "PC")

    def test_null_amount_is_incomplete_and_number_normalization_is_explicit(self):
        d = structured([line(1, "Invoice A71"), line(70, "Product", "Quantity", "Price", "Amount"),
                        line(90, "Mug", "0", "3.50", ""), line(150, "Total: USD 0.00")])
        self.assertIsNone(d["tables"][0]["rows"][0]["cells"]["amount"])
        self.assertEqual(d["reconciliation"]["status"], "incomplete")
        self.assertEqual(decimal_text("1.200.30"), "1200.30")
        self.assertEqual(decimal_text("(1,200.30)"), "-1200.30")
        self.assertIsNone(decimal_text("unknown"))

    def test_corrupt_output_is_rejected(self):
        source = structured([line(1, "Invoice XYZ-9"), line(70, "Product", "Qty", "Price", "Amount"),
                             line(96, "Kit", "1", "0", "0"), line(130, "Total: USD 0")])
        for path, invalid in [(("pages", 0, "blocks", 0, "anchor", "page"), 0),
                              (("tables", 0, "rows", 0, "header"), "missing"),
                              (("fields", "total", "anchor", "document_id"), "foreign"),
                              (("fields", "total", "anchor", "box"), [0, .1, 1.3, .2]),
                              (("reconciliation",), {}),
                              (("reconciliation", "status"), "incomplete"),
                              (("reconciliation", "operands"), []),
                              (("reconciliation", "row_sum"), "900"),
                              (("tables", 0, "rows", 0, "cells", "unit_price", "value"), "7"),
                              (("reconciliation", "computed"), "800")]:
            doc = deepcopy(source)
            part = doc
            for key in path[:-1]:
                part = part[key]
            part[path[-1]] = invalid
            with self.assertRaisesRegex(ExtractionError, "invalid_schema"):
                validate(doc)

    def test_document_limits_and_damage(self):
        for data, reason in [(b"%PDF-1.7\nbroken", "unreadable_document"),
                             (b"ordinary text", "unsupported_format"),
                             (b"x"*(MAX_BYTES+1), "size_limit")]:
            with self.assertRaisesRegex(ExtractionError, reason):
                extract(data, "invalid")
        with self.assertRaisesRegex(ExtractionError, "pixel_limit"):
            dimensions(5001, 5000)
        with TemporaryDirectory() as empty, self.assertRaisesRegex(ExtractionError, "ocr_unavailable"):
            extract(raster(), "no-model", model_dir=empty)

    def test_inverse_deskew_preserves_original_centre(self):
        matrix = inverse_matrix(600, 800, 800, 600, 91.5)
        l, t, r, b = original_box((290, 390, 310, 410), matrix)
        self.assertAlmostEqual(l+r, 1)
        self.assertAlmostEqual(t+b, 1)
        self.assertLess(l, r)

    def test_local_report_handles_bad_file_and_escapes_names(self):
        with TemporaryDirectory() as tmp, patch.object(settings, "ROOT", Path(tmp)):
            path = Path(tmp)/"a&b.pdf"
            path.write_bytes(b"%PDF-1.2 broken")
            call_command("extract_local", str(path), expect_rejections=1, stdout=StringIO())
            output = next((Path(tmp)/"artifacts/extraction").glob("run-*"))
            self.assertIn("a&amp;b.pdf", (output/"index.html").read_text(encoding="utf8"))
            self.assertFalse(list(output.rglob("result.json")))
