import { isTauri } from '@tauri-apps/api/core';
import { WebviewWindow } from '@tauri-apps/api/webviewWindow';
import { safePublisherUrl } from './publisherArticle';

let articleWindowSequence = 0;

/** Open a publisher page in a separate Folio webview without Folio app permissions. */
export function openPublisherArticleWindow(value: string, title: string, source?: string): Promise<void> {
  const url = safePublisherUrl(value);
  if (!url) return Promise.reject(new Error('This story does not have a safe HTTPS publisher link.'));
  if (!isTauri()) return Promise.reject(new Error('Publisher reading windows are available in the Folio desktop app.'));

  return new Promise((resolve, reject) => {
    const label = `folio-article-${Date.now().toString(36)}-${(++articleWindowSequence).toString(36)}`;
    const publisher = source?.trim().slice(0, 50) || new URL(url).hostname;
    const windowTitle = `${title.trim().slice(0, 100) || 'Publisher article'} · ${publisher} · Folio`;
    const articleWindow = new WebviewWindow(label, {
      url,
      title: windowTitle,
      width: 1120,
      height: 860,
      minWidth: 640,
      minHeight: 520,
      center: true,
      focus: true,
      resizable: true,
    });
    let finished = false;
    const timer = window.setTimeout(() => {
      if (finished) return;
      finished = true;
      reject(new Error('The publisher window did not finish opening. Use the original publisher link instead.'));
    }, 20_000);
    void articleWindow.once('tauri://created', () => {
      if (finished) return;
      finished = true;
      window.clearTimeout(timer);
      resolve();
    });
    void articleWindow.once('tauri://error', () => {
      if (finished) return;
      finished = true;
      window.clearTimeout(timer);
      reject(new Error('Folio could not open this publisher page. Use the original publisher link instead.'));
    });
  });
}
