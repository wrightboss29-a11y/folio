export const geopoliticsTopics = [
  {label:'Trade and export controls',pattern:/\b(tariffs?|export controls?|export bans?|export privileges?|entity list|trade restrictions?|trade war|sanctions?|trade deals?)\b/i},
  {label:'Government and regulation',pattern:/\b(congress|elections?|antitrust|legislation|subsidies|executive orders?|regulations?|government contracts?|defen[cs]e spending)\b/i},
  {label:'Conflicts and supply chains',pattern:/\b(geopolitic\w*|ceasefire|military conflict|red sea|strait of hormuz|taiwan strait|ukraine|supply chain disruptions?)\b/i},
];

export function policyDate(value:string, precision:'day'|'instant'|null|undefined, timezone:string):string {
  const date=new Date(value);
  if(!Number.isFinite(date.getTime()))return 'Date unavailable';
  return precision==='day'||/^\d{4}-\d{2}-\d{2}$/.test(value.trim())
    ? date.toLocaleDateString('en-US',{timeZone:'UTC',year:'numeric',month:'short',day:'numeric'})+' · date only'
    : date.toLocaleString('en-US',{timeZone:timezone});
}
