export type AIWorkerStatus = { status: string; message: string; models: string[] };

export function aiReadiness(enabled: boolean, configuredModel: string, worker: AIWorkerStatus) {
  if (!enabled) return { label: 'Local AI off', tone: '', detail: 'Local analysis is disabled in Research settings.' };
  if (worker.status === 'ready' && configuredModel && worker.models.includes(configuredModel)) {
    return { label: 'Local AI ready', tone: 'green', detail: worker.message };
  }
  if (worker.status === 'offline') {
    return { label: 'AI worker offline', tone: 'amber', detail: worker.message };
  }
  if (worker.status === 'ready') {
    return { label: configuredModel ? 'Configured model unavailable' : 'Choose an AI model', tone: 'amber', detail: worker.message };
  }
  if (worker.status === 'setup') {
    return { label: 'AI setup not checked', tone: 'amber', detail: worker.message };
  }
  return { label: 'AI status unknown', tone: 'amber', detail: worker.message };
}
