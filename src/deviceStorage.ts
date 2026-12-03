/** This browser's localStorage, or undefined when it is blocked (reading it can throw in some privacy modes). */
export const deviceStorage = (): Storage | undefined => {
  try { return globalThis.localStorage; } catch { return undefined; }
};
