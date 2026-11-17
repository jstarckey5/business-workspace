# Spec 07e: The branded PDF renderer
**Depends on:** 07a, 01d (O-2 branding inputs). **Slice:** 1b.

## Goal
The `what-we-heard` document, and later client documents, render as a branded PDF from a template, offline, with the same no-ids, no-jargon rules as the HTML.

## In scope
- A template using the owner's name, logo and colours (O-2; if unanswered, a neutral template and the question stays open).
- Rendering through the installed Chrome headless (`--no-pdf-header-footer`, an outline), run by `eng close` offline with network denied; the HTML stays the source.
- The existing jargon and id scan runs on the rendered text; fonts and images are local files.

## Out of scope
Other document types (they arrive with 07b and 07c).

## Tests (write first)
T27 on the PDF (no ids, no jargon; extracted text equals the HTML's); the renderer fails closed if Chrome is missing (the HTML still builds); a planted external image URL is refused; page count and outline present.

## Done when
The practice client's `what-we-heard` exists as a branded PDF and the owner confirms it looks client-readable.

## Status block
(fill at the end)
