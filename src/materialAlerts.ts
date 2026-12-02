export type MaterialAlert={id:string;kind:string;created_at:string;read_at:string|null;headline_topics?:string[]};
/** Include scheduled company reminders and headline-classified issuer events. */
export function recentMaterialAlerts<T extends MaterialAlert>(alerts:T[],now:number):T[]{
 return alerts.filter(alert=>{
  if(alert.read_at)return false;
  const time=Date.parse(alert.created_at);
  if(!Number.isFinite(time)||time>now||now-time>7*86400000)return false;
  return ['filing','earnings','macro'].includes(alert.kind)||alert.kind.startsWith('company_')||
    (alert.kind==='company'&&(alert.id.startsWith('reminder:')||(alert.headline_topics?.length||0)>0));
 }).sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at));
}
