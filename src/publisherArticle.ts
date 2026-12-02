/** Accept ordinary HTTPS publisher links without embedded credentials or local hosts. */
export function safePublisherUrl(value: string): string | undefined {
  try {
    const parsed = new URL(value);
    const hostname = parsed.hostname.toLowerCase().replace(/\.$/, '');
    const localHost = hostname === 'localhost' || /\.(localhost|local|internal|test|invalid)$/.test(hostname);
    const ipLiteral = hostname.startsWith('[') || /^[\d.]+$/.test(hostname) || hostname.includes(':');
    if (parsed.protocol !== 'https:' || parsed.username || parsed.password || !hostname || localHost || ipLiteral) return undefined;
    return parsed.href;
  } catch {
    return undefined;
  }
}

/** A Techmeme link saved without its original publisher is a roundup. */
export function isNewsRoundup(value:string):boolean {
  const safe=safePublisherUrl(value);
  if(!safe)return false;
  return new URL(safe).hostname.toLowerCase().replace(/\.$/,'').replace(/^www\./,'')==='techmeme.com';
}
