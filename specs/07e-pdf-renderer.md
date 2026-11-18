# Spec 07e: The branded PDF renderer
**Depends on:** 07a, 01d (O-2 branding inputs). **Slice:** 1b.

## Goal
The `what-we-heard` document, and later client documents, render as a branded PDF from a template, offline, with the same no-ids, no-jargon rules as the HTML. **An optional handover how-to guide (CR-19)** renders the same way.

## In scope
- A template using the owner's name, logo and colours (O-2; if unanswered, a neutral template and the question stays open).
- Rendering through the installed Chrome headless (`--no-pdf-header-footer`, an outline), run by `eng close` offline with network denied; the HTML stays the source.
- The existing jargon and id scan runs on the rendered text; fonts and images are local files.
- **Handover how-to guide (CR-19, optional):** a document type for the client that explains how to use what was built, produced from the Implement outputs (07f) and rendered by this renderer with the same jargon and id scan. Screenshots and photos reach the agent **only as text descriptions that a person has confirmed** at intake (default; a room denies `Read` of images and PDFs because their results cannot be fenced); the template places the local image file the person supplies and uses the confirmed description as its alternative text. A guide whose image has no confirmed description is refused. A guide is never required to close a project.

## Out of scope
Other document types (they arrive with 07b and 07c); the guide's content comes from 07f, here it is tested on a fixture.

## Tests (write first)
T27 on the PDF (no ids, no jargon; extracted text equals the HTML's), **T37** (a handover guide fixture renders with the same scan; an image without a confirmed description is refused; the confirmed description is the alternative text; the guide is optional); the renderer fails closed if Chrome is missing (the HTML still builds); a planted external image URL is refused; page count and outline present.

## Done when
The practice client's `what-we-heard` exists as a branded PDF and the owner confirms it looks client-readable.

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** not started; the handover guide (CR-19) is added to the scope above.