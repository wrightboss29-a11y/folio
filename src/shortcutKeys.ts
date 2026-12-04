// One list drives both the go-to key handler in App.tsx and the shortcut help. Never use S, J, K or M: the alert inbox and News list use them.
export const GO_TO_KEYS: Record<string, string> = { o: 'Overview', w: 'Watchlists', p: 'Portfolio', e: 'Events', a: 'Alerts', n: 'News', r: 'Reports', i: 'Analysis', t: 'Technicals', u: 'Updates', f: 'Financials' };
