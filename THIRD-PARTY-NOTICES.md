# Third-party notices

## D3 hierarchy squarify layout

`src/marketCapTreemapLayout.ts` adapts the golden-ratio squarify and row placement logic from D3's `d3-hierarchy` treemap implementation. Folio includes only this small layout adaptation and does not add the D3 package as a dependency.

- Project: https://d3js.org/d3-hierarchy/
- Adapted source: https://github.com/d3/d3-hierarchy/blob/main/src/treemap/squarify.js
- License: ISC

Copyright 2010–2026 Mike Bostock

Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is hereby granted, provided that the above copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

## exchange_calendars

Folio uses the `exchange_calendars` package's XNYS schedule for exchange holidays, regular opens/closes, and early-close dates. Folio labels the pre-market and after-hours windows as general clock periods; those labels do not guarantee that a selected price provider supplies extended-hours quotes.

- Project and source: https://github.com/gerrymanoim/exchange_calendars
- Package: https://pypi.org/project/exchange_calendars/
- License: Apache-2.0
- Version range in `requirements.txt`: `>=4.13.4,<5`

## Alpaca Python SDK

Folio uses the official SDK for its optional authenticated stock market-data WebSocket. Market credentials stay in Folio's existing protected settings and are passed to the SDK at runtime.

- Project: https://github.com/alpacahq/alpaca-py
- Package: https://pypi.org/project/alpaca-py/
- License: Apache-2.0
- Version in `requirements.txt`: `0.45.0`

## Python inside the desktop installers

The installers include CPython builds from python-build-standalone (PSF License and the licenses of the libraries
it contains) and the packages listed in requirements.txt, each with its license file in its package folder.
