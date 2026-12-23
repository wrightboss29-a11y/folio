/** Plain-language list of what Folio keeps and where. Static: it states design facts, not live data. */
export default function DataPrivacySummary() {
  return <section className="panel settings-panel data-privacy-summary">
    <div className="panel-heading"><div><h2>Where your data lives</h2><p>Your records stay on your own Folio service.</p></div></div>
    <dl className="data-privacy-list">
      <div><dt>On the computer running the Folio service</dt><dd>Holdings, watchlists, alerts and rules, saved news and filings, reports, settings and price keys, in the service’s private data folder.</dd></div>
      <div><dt>In this browser or app window only</dt><dd>Theme, pinned companies, last page, search history and table choices, plus your private company notes, your saved-stories reading list and saved news views. Clearing this browser's site data resets the choices and permanently deletes the notes, reading list and saved views, so save them to a file first (Export notes, or "This browser's saved items" below). Your service records are unaffected.</dd></div>
      <div><dt>Sent to outside services</dt><dd>Only what you connect: price and news requests to the providers you enable, and SEC requests with your contact identity. No broker is connected and no orders are placed.</dd></div>
    </dl>
  </section>;
}
