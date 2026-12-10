import { useEffect, useRef, useState } from 'react';
import { deleteArticleCapture, loadArticleCapture, saveArticleCapture, type ArticleImageEntry } from './articleImageStore';

async function renderArticleImages(title: string, label: string, text: string): Promise<Blob[]> {
  const canvas = document.createElement('canvas');
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Image creation is unavailable in this browser.');
  const width = 880;
  const padding = 48;
  const lines: { text: string; font: string; height: number }[] = [];
  function addParagraph(paragraph: string, font: string, height: number) {
    if (!paragraph.trim()) return;
    context!.font = font;
    let line = '';
    for (const word of paragraph.split(/\s+/u)) {
      if (!word) continue;
      let next = line ? line + ' ' + word : word;
      if (line && context!.measureText(next).width > width - 2 * padding) {
        lines.push({ text: line, font, height });
        next = word;
      }
      while (context!.measureText(next).width > width - 2 * padding) {
        let end = Math.min(next.length, 80);
        while (end > 1 && context!.measureText(next.slice(0, end)).width > width - 2 * padding) end--;
        lines.push({ text: next.slice(0, end), font, height });
        next = next.slice(end);
      }
      line = next;
    }
    if (line) lines.push({ text: line, font, height });
    lines.push({ text: '', font, height: 12 });
  }
  addParagraph(title, 'bold 36px Georgia', 46);
  addParagraph(label, '16px sans-serif', 24);
  text.split(/\n\s*\n/u).forEach(paragraph => addParagraph(paragraph, '21px Georgia', 32));
  const pages: Blob[] = [];
  let start = 0;
  while (start < lines.length) {
    let end = start;
    let height = 2 * padding;
    while (end < lines.length && height + lines[end].height <= 5000) height += lines[end++].height;
    canvas.width = width;
    canvas.height = height;
    context.fillStyle = '#fffdf7';
    context.fillRect(0, 0, width, height);
    context.fillStyle = '#172b23';
    context.textBaseline = 'top';
    let y = padding;
    for (const line of lines.slice(start, end)) {
      context.font = line.font;
      context.fillText(line.text, padding, y);
      y += line.height;
    }
    pages.push(await new Promise<Blob>((resolve, reject) => canvas.toBlob(
      blob => blob ? resolve(blob) : reject(new Error('The browser could not create a PNG.')), 'image/png',
    )));
    start = end;
  }
  return pages;
}

export default function ArticleImage({ title, label, text, storageKey, contentVersion }: { title: string; label: string; text?: string; storageKey: string; contentVersion: string }) {
  const [images, setImages] = useState<ArticleImageEntry[]>([]);
  const [previews, setPreviews] = useState<{ url: string; name: string }[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadingSaved, setLoadingSaved] = useState(false);
  const [hasSavedCopy, setHasSavedCopy] = useState(false);
  const [matchesSaved, setMatchesSaved] = useState(false);
  const [storageStatus, setStorageStatus] = useState('Open this section to check for saved images.');
  const interactionVersion = useRef(0);
  const loadStarted = useRef(false);
  useEffect(() => {
    const entries = images.map(image => ({ name: image.name, url: URL.createObjectURL(image.file) }));
    setPreviews(entries);
    return () => entries.forEach(entry => URL.revokeObjectURL(entry.url));
  }, [images]);

  async function restoreSavedImages() {
    if (loadStarted.current) return;
    loadStarted.current = true;
    setLoadingSaved(true);
    const versionWhenOpened = interactionVersion.current;
    try {
      const saved = await loadArticleCapture(storageKey);
      setHasSavedCopy(Boolean(saved));
      if (interactionVersion.current !== versionWhenOpened) {
        if (saved) setStorageStatus('A saved copy exists. Your newer session images are still unsaved.');
        return;
      }
      if (saved) {
        const restored = saved.images.map(({ name, blob }) => ({ name, file: blob }));
        const stale = (Boolean(saved.contentVersion && contentVersion) && saved.contentVersion !== contentVersion)
          || saved.title !== title;
        setImages(restored);
        setMatchesSaved(!stale);
        setStorageStatus(stale
          ? `Restored ${restored.length} saved image${restored.length === 1 ? '' : 's'} from this device. The article has since changed; review the image or update it.`
          : `Restored ${restored.length} saved image${restored.length === 1 ? '' : 's'} from this device.`);
      } else {
        setStorageStatus('No saved images for this article. New images stay in this session until you save them.');
      }
    } catch {
      setStorageStatus('Local screenshot storage is unavailable in this browser. Images will remain session-only.');
    } finally {
      setLoadingSaved(false);
    }
  }

  function replaceImages(next: ArticleImageEntry[]) {
    interactionVersion.current += 1;
    setImages(next);
    setMatchesSaved(false);
    setStorageStatus(hasSavedCopy
      ? 'These updated images are not saved yet. Choose Update saved copy to keep them.'
      : 'These images are available for this session. Choose Save on this device to keep them.');
  }

  async function createImage() {
    if (!text) return;
    setBusy(true);
    setError('');
    try {
      const pages = await renderArticleImages(title, label, text);
      replaceImages(pages.map((file, index) => ({ file, name: pages.length > 1 ? `Folio-article-${index+1}.png` : 'Folio-article.png' })));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Image creation failed.');
    } finally {
      setBusy(false);
    }
  }

  async function saveImages() {
    if (!images.length || loadingSaved) return;
    setSaving(true);
    setError('');
    try {
      const saved = await saveArticleCapture(storageKey, title, contentVersion, images);
      setHasSavedCopy(true);
      setMatchesSaved(true);
      setStorageStatus(`Saved ${saved.images.length} image${saved.images.length === 1 ? '' : 's'} on this device.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save images on this device.');
    } finally {
      setSaving(false);
    }
  }

  async function removeSavedImages() {
    setSaving(true);
    setError('');
    try {
      await deleteArticleCapture(storageKey);
      setHasSavedCopy(false);
      setMatchesSaved(false);
      setStorageStatus('Saved copy removed. The current preview remains until this article is closed.');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not remove the saved images.');
    } finally {
      setSaving(false);
    }
  }

  return <details className="article-image" onToggle={event => { if (event.currentTarget.open) void restoreSavedImages(); }}>
    <summary>Article screenshots</summary>
    <p>For the publisher’s layout, open the article in your browser and use its full-page screenshot tool. You can also make images of the text Folio saved. Screenshots stay on this device only when you choose to save them; they are not synced.</p>
    <div className="button-row">
      {text && <button className="button secondary" type="button" disabled={busy} onClick={() => void createImage()}>{busy ? 'Creating images…' : 'Make image of all saved text'}</button>}
      <label>Add publisher screenshots <input type="file" multiple disabled={busy} accept="image/png,image/jpeg,image/webp" onChange={event => {
        const files = Array.from(event.currentTarget.files || []);
        event.currentTarget.value = '';
        if (!files.length) return;
        if (files.some(file => !['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 20 * 1024 * 1024)) {
          setError('Choose PNG, JPEG or WebP images under 20 MB each. No images were added.');
          return;
        }
        setError('');
        replaceImages([...images, ...files.map(file => ({ file, name: file.name }))]);
      }}/></label>
      {images.length > 0 && <button className="button secondary" type="button" disabled={saving || loadingSaved} onClick={() => void saveImages()}>
        {loadingSaved ? 'Checking saved images…' : saving ? 'Saving…' : matchesSaved ? 'Saved on this device' : hasSavedCopy ? 'Update saved copy' : 'Save on this device'}
      </button>}
      {hasSavedCopy && <button className="button secondary" type="button" disabled={saving || loadingSaved} onClick={() => void removeSavedImages()}>Remove saved copy</button>}
    </div>
    {error && <p role="alert">{error}</p>}
    <p className="article-image-storage-status" role="status" aria-live="polite">{storageStatus}</p>
    <p className="article-image-storage-note">Local storage limit: 25 MB per article and 100 MB total in this browser. Remove a saved copy to free space. Nothing is deleted automatically.</p>
    {previews.length > 0 && <div className="article-image-pages" role="region" tabIndex={0} aria-label="Article images">
      {previews.map(({url, name}, index) => <figure key={url}>
        <img src={url} loading="lazy" alt={`Article image for ${title}, page ${index+1} of ${previews.length}`} onError={() => setError('The browser could not display this image.')}/>
        <figcaption><a className="text-button" href={url} download={name}>{previews.length === 1 ? 'Download image' : `Download page ${index+1} of ${previews.length}`}</a> <button type="button" className="text-button" disabled={saving || loadingSaved} onClick={() => replaceImages(images.filter((_, imageIndex) => imageIndex !== index))}>Remove page {index+1}</button></figcaption>
      </figure>)}
    </div>}
  </details>;
}
