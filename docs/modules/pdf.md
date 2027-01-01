# std/pdf

PDF files, written: invoices, reports, tickets, receipts. Text in the fonts that every reader has or in a TrueType font of your own, tables that go on over pages, lines, boxes, JPEG and PNG images, links.

```
pdf_new(d Pdf) Pdf                                           begins a document and its first page
pdf_text(d Pdf, text str, style PdfStyle)                    a text between the margins, in as many lines and pages as it needs
pdf_table(d Pdf, t PdfTable)                                 a table, its head again on each page
pdf_image(d Pdf, data str, width float)                      a JPEG or PNG image; the width 0 is its own size
pdf_space(d Pdf, points float)                               leaves room
pdf_page(d Pdf)                                              goes on with a new page
pdf_data(d Pdf) !str                                         the bytes of the file, or the first mistake of all calls before

pdf_text_at(d Pdf, x, y, width float, text str, style PdfStyle) float    a text at a place; gives its height
pdf_image_at(d Pdf, data str, x, y, w, h float)              an image at a place; a w or h of 0 follows from the other
pdf_line(d Pdf, x1, y1, x2, y2 float, pen PdfPen)
pdf_box(d Pdf, x, y, w, h float, pen PdfPen)
pdf_width(d Pdf, text str, style PdfStyle) float             how wide a text is
pdf_font(d Pdf, name, ttf str)                               gives the contents of a .ttf file a name for PdfStyle.font

struct Pdf { title author head foot str  width height margin float  font str  size float  image_max images_max int  y float  page int }
struct PdfStyle { size float  bold italic bool  font color align link str  line float }
struct PdfTable { head []str  rows [][]str  last []str  widths []float  align font str  size float  fill lines str }
struct PdfPen { color str  width float  fill str }
```

Every field may be left out. Places and sizes are in points, 1/72 inch, from the top left corner of the page.

```
import "std/fs"
import "std/pdf"

fn main() ! {
	d := pdf_new(Pdf{title: "Invoice 17", foot: "Page {page} of {pages}"})
	pdf_text(d, "Invoice 17", PdfStyle{size: 20, bold: true, color: "#1f4e79"})
	pdf_space(d, 12)
	pdf_table(d, PdfTable{head: ["Item", "Price €"], rows: [["Paper", "4.50"], ["Ink", "19.00"]], last: ["Total", "23.50"], align: "lr"})
	write_file("invoice.pdf", pdf_data(d)?)?
}
```

A larger program: [examples/invoice.lych](../../examples/invoice.lych).

## How a document grows

`d.y` is where the next text, table or image begins. Each call moves it down, and begins a page when something does not fit. Set it to go back up: for two blocks beside each other, keep `d.y`, write the left one, set `d.y` again and write the right one with `align: "right"`. The calls that end in `_at`, and lines and boxes, leave it alone and never begin a page.

`width` and `height` are those of the next page that begins, A4 when they are 0; letter is 612 x 792. `margin` is 50 when it is 0. `head` and `foot` stand in the middle of the upper and lower margin of every page; `{page}` and `{pages}` are numbers there.

No call but `pdf_data` can fail. It gives the first mistake, with its place: `pdf_text on page 2, "a letter Ж": the font helvetica has no letter Ж; give a TrueType font with pdf_font`. After `pdf_data` the document may go on. The same calls make the same bytes: a file has no date in it.

## Text

The fonts `helvetica` (when nothing else is said), `times` and `courier` are in every reader and take no room in the file. They have the letters of western Europe (Windows-1252). `symbol` has Greek and mathematical signs, `dingbats` ticks and arrows.

Any other letter needs `pdf_font(d, "sans", read_file("DejaVuSans.ttf")?)` and then `font: "sans"`, or `Pdf.font` for the whole document. Only the letters that are used go into the file, and a reader finds and copies the text. Fonts named `"sans bold"`, `"sans italic"` and `"sans bold italic"` are taken for bold and italic texts of `sans`; without them its letters are made thicker or slanted. Fonts with letters in the PostScript format (most `.otf` files) and fonts for the web (`.woff`) are refused, and so are those whose maker does not allow a part of them in a document.

Lines end at spaces, after a hyphen between letters, between Chinese, Japanese and Korean letters, and inside a word only when it is longer than a line. Letters stand one after the other from left to right, as they are: nothing is hyphenated, no pairs of letters are moved closer, and Arabic, Hebrew and the scripts of India do not come out right.

`link` takes addresses of `https`, `http`, `mailto` and `tel`.

## Tables

A column has the width in `widths`; where that is 0 or left out, the contents decide: short columns get what they need, and the long ones share the rest. Cells have as many lines as they need. A row goes to the next page as a whole; only one that is higher than a page is divided. `last` is a row in bold letters under a line, for a sum.

## Images

A JPEG goes into the file as it is, upright as the camera was held. So do the packed rows of a PNG; transparency is kept. An image that is used several times is in the file once. The check sums inside a PNG are not looked at.

Images and fonts may come from strangers. 30 KB of a PNG can unpack to gigabytes, so what one will take is known from its head, and one that takes more than `Pdf.image_max` is a mistake before anything is unpacked: `the PNG image is too large: 8000 x 8000 takes 256008000 bytes unpacked, and Pdf.image_max is 104857600`. 100 MB, when it is 0, is room for 25 million dots with transparency; give a larger number for more, or a smaller one in a server that many people use at once. An interlaced PNG counts twice, and a dot of a palette with transparency one byte more. Only an interlaced one is ever in memory as a whole: another is read in pieces, with about 40 MB beside what it leaves in the document. That can be far more than its file: the transparency of a palette becomes an image of its own, which packs less well, so that 62 KB with 7200 x 7200 dots left 13.7 MB in the document and took 2 seconds. All images together may therefore take `Pdf.images_max` bytes in the document, 200 MB when it is 0; the next one is a mistake, and none is read after it. `pdf_data` needs about three times what the document has. A server should set both limits lower, and say how many images a visitor may send, for each takes its time. A JPEG is not unpacked at all. Neither may have more than 250 million dots. How large a file may be that a visitor sends is for the server to say.

## What there is not

Reading PDF files, forms, signatures, passwords, outlines, and PDF/A.

## Tests

[tests/pdf.lych](../../tests/pdf.lych) reads back what stands in the files, makes images and a font by hand and damages them at random. By hand, in January 2027, a document with all standard fonts, three fonts of Windows, and 49 images was compared: MuPDF opened it without a warning and gave each PNG back dot by dot, JPEGs in all eight positions of a camera came out upright, pypdf read the text, fontTools the smaller fonts. Adobe Reader and printers were not tried.
