/** Bound browser setup steps that can otherwise wait indefinitely for permission or a provider. */
export async function withNotificationTimeout<T>(work: Promise<T>, milliseconds: number, message: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([work, new Promise<never>((_, reject) => {timer = setTimeout(() => reject(new Error(message)), milliseconds);})]);
  } finally {
    if (timer !== undefined) clearTimeout(timer);
  }
}
