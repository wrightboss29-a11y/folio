// Zone names the browser knows, for the Settings timezone suggestions. Empty when the browser cannot list them (typing still works).
export function timezoneNames(intl: { supportedValuesOf?: (key: string) => string[] } = Intl as never): string[] {
  try { const names = intl.supportedValuesOf?.('timeZone'); return Array.isArray(names) ? names.filter(n => typeof n === 'string' && n) : []; }
  catch { return []; }
}
