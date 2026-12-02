import { useEffect, useState } from 'react';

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

export default function ArticleImage({ title, label, text }: { title: string; label: string; text?: string }) {
  const [images, setImages] = useState<{ file: Blob; name: string }[]>([]);
  const [previews, setPreviews] = useState<{ url: string; name: string }[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const entries = images.map(image => ({ name: image.name, url: URL.createObjectURL(image.file) }));
    setPreviews(entries);
    return () => entries.forEach(entry => URL.revokeObjectURL(entry.url));
  }, [images]);

  async function createImage() {
    if (!text) return;
    setBusy(true);
    setError('');
    try {
      const pages = await renderArticleImages(title, label, text);
      setImages(pages.map((file, index) => ({ file, name: pages.length > 1 ? `Folio-article-${index+1}.png` : 'Folio-article.png' })));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Image creation failed.');
    } finally {
      setBusy(false);
    }
  }

  return <details className="article-image">
    <summary>Article screenshots</summary>
    <p>For the publisher’s layout, open the article in your browser. Use its full-page screenshot tool, then pick the image here to read it in Folio for this session.</p>
    <div className="button-row">
      {text && <button className="button secondary" type="button" disabled={busy} onClick={() => void createImage()}>{busy ? 'Creating images…' : 'Make image of all saved text'}</button>}
      <label>Add a publisher screenshot <input type="file" disabled={busy} accept="image/png,image/jpeg,image/webp" onChange={event => {
        const file = event.currentTarget.files?.[0];
        event.currentTarget.value = '';
        if (!file) return;
        if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 20 * 1024 * 1024) {
          setError('Choose a PNG, JPEG or WebP image under 20 MB.');
          return;
        }
        setError('');
        setImages([{ file, name: file.name }]);
      }}/></label>
    </div>
    {error && <p role="alert">{error}</p>}
    {previews.length > 0 && <div className="article-image-pages" role="region" tabIndex={0} aria-label="Article images">
      {previews.map(({url, name}, index) => <figure key={url}>
        <img src={url} loading="lazy" alt={`Article image for ${title}, page ${index+1} of ${previews.length}`} onError={() => setError('The browser could not display this image.')}/>
        <figcaption><a className="text-button" href={url} download={name}>{previews.length === 1 ? 'Download image' : `Download page ${index+1} of ${previews.length}`}</a></figcaption>
      </figure>)}
    </div>}
  </details>;
}
