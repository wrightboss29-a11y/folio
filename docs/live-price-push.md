# Live price push

Folio now has a browser update path for quote batches already accepted by its optional Alpaca stream.

## Update path

`AlpacaStreamWorker` persists a quote through the existing `Store.put_live_snapshot` path, which continues to drive price alerts and intraday history. After a saved batch, it calls the in-process `LiveUpdateHub`. Authenticated browser clients read `/api/live-updates`; the frontend merges each quote into the current snapshot without refetching every panel.

The route reuses Folio's existing allowed-origin and session checks. It accepts the same bearer token or session cookie as the other API routes, rejects query parameters, and rechecks the session before each event or heartbeat. A revoked or expired session ends the stream. The HTTP response is close-delimited and the connection is not reused after streaming. Disconnects and application shutdown release the subscription and close the connection.

## Limits and recovery

- At most 8 simultaneous browser subscribers.
- Each subscriber keeps at most 500 pending symbols. Updates coalesce to the newest quote per symbol; oldest queued symbols are dropped only if that cap is exceeded.
- A heartbeat is sent every 15 seconds. The browser retries a dropped connection after 5 seconds.
- The browser still fetches a full state snapshot every 10 seconds while push is connected, every 3 seconds if the Alpaca stream is active but browser push is disconnected, and every 15 seconds when the stream is not active. These snapshots keep portfolio-wide totals and other server-derived sections current.
- If no accepted Alpaca quote arrives, SSE has no new price to send; existing snapshot provider behavior remains responsible for other supported feeds.

## Protocol and implementation source

This uses the standard server-sent events framing from the [WHATWG HTML standard](https://html.spec.whatwg.org/multipage/server-sent-events.html). The browser uses `fetch` and parses the event stream so it can send Folio's bearer authorization header; native `EventSource` does not offer a way to set that header. The protocol follows the documented [MDN EventSource event-stream format](https://developer.mozilla.org/en-US/docs/Web/API/EventSource).

No new package or third-party source code was added for this transport. Python's standard library provides the server fan-out and streaming response, and the browser uses the existing Fetch API.

## Verification boundary

The API and frontend source are included in the current source build. TypeScript and Vite production build passed (1,766 modules); Vite reported a 513.86 kB main JavaScript chunk advisory. The active Windows service, Alpaca account connection, and live browser stream still need an in-app runtime check; the service was not restarted as part of this change. Tests were not run.
