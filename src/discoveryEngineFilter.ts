export type EngineLead = { engines: string[] };

export function discoveryEngines(leads: EngineLead[]): string[] {
  return [...new Set(leads.flatMap(lead => lead.engines).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b));
}

export function matchesDiscoveryEngine(lead: EngineLead, engine: string): boolean {
  return engine === '' || lead.engines.includes(engine);
}
