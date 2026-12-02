const TRACKING_KEYS=new Set(['gclid','dclid','fbclid','msclkid','mc_cid','mc_eid','_hsenc','_hsmi','_ga','_gl','ref_src','igshid','vero_id','vero_conv','oly_anon_id','oly_enc_id','s_cid']);

/** @param {string} value @returns {string|null} */
export function canonicalNewsUrl(value){
 try{
  const parsed=new URL(value.trim());
  if(!['http:','https:'].includes(parsed.protocol)||parsed.username||parsed.password)return null;
  let hostname=parsed.hostname.toLowerCase().replace(/\.$/,'');
  if(hostname.startsWith('www.'))hostname=hostname.slice(4);
  const query=new URLSearchParams();
  parsed.searchParams.forEach((item,key)=>{
   const normalized=key.toLowerCase();
   if(!normalized.startsWith('utm_')&&!TRACKING_KEYS.has(normalized))query.append(key,item);
  });
  const queryText=query.toString();
  return `${parsed.protocol}//${hostname}${parsed.port?`:${parsed.port}`:''}${parsed.pathname||'/'}${queryText?`?${queryText}`:''}`;
 }catch{return null;}
}

/** @param {{url:string}[]} selected @param {{url:string}} candidate @returns {boolean} */
export function hasDuplicateCanonicalSource(selected,candidate){
 const identity=canonicalNewsUrl(candidate.url);
 return !!identity&&selected.some(item=>canonicalNewsUrl(item.url)===identity);
}
