export function canonicalNewsUrl(value:string):string|null;
export function newsCardIdentity(value:string,fallback:string):string;
export function hasDuplicateCanonicalSource(selected:{url:string}[],candidate:{url:string}):boolean;
