const STYLE_PROPS = ['fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-dasharray', 'stroke-opacity', 'stroke-linecap', 'stroke-linejoin', 'opacity', 'font-family', 'font-size', 'font-weight', 'text-anchor'];

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = filename; link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const downloadText = (text: string, filename: string, type = 'text/csv;charset=utf-8') => downloadBlob(new Blob([text], { type }), filename);

function backdrop(element: Element) {
  for (let node: Element | null = element; node; node = node.parentElement) {
    const color = getComputedStyle(node).backgroundColor;
    if (color && !/rgba?\(.*,\s*0\)$|transparent/.test(color)) return color;
  }
  return getComputedStyle(document.documentElement).colorScheme === 'dark' ? '#0f1411' : '#ffffff';
}

/**
 * Save the chart exactly as drawn (the shown bars only) as a PNG, with caption lines above it.
 * Stylesheet colours are copied onto the clone so the picture matches the current theme.
 */
async function renderSvgPng(svg: SVGSVGElement, caption: string[]): Promise<Blob> {
  const box = svg.viewBox.baseVal;
  const width = box.width || svg.clientWidth, height = box.height || svg.clientHeight;
  const clone = svg.cloneNode(true) as SVGSVGElement;
  const sources = [svg, ...svg.querySelectorAll('*')], targets = [clone, ...clone.querySelectorAll('*')];
  sources.forEach((source, index) => {
    const computed = getComputedStyle(source);
    const target = targets[index] as SVGElement;
    for (const prop of STYLE_PROPS) {
      const value = computed.getPropertyValue(prop);
      if (!value.startsWith('url(')) target.style.setProperty(prop, value);
    }
  });
  // The export is the data, not the pointer: leave out the hover crosshair and dot.
  clone.querySelectorAll('.price-action-crosshair, .price-action-dot').forEach(node => node.remove());
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  clone.setAttribute('width', String(width)); clone.setAttribute('height', String(height));
  const scale = 2, lineHeight = 18, top = 14 + caption.length * lineHeight;
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * scale); canvas.height = Math.round((height + top) * scale);
  const context = canvas.getContext('2d');
  if (!context) throw new Error('This browser cannot draw the chart image.');
  context.scale(scale, scale);
  context.fillStyle = backdrop(svg); context.fillRect(0, 0, width, height + top);
  context.fillStyle = getComputedStyle(svg.closest('section') || svg).color || '#222';
  caption.forEach((line, index) => { context.font = `${index === 0 ? '600 13px' : '11px'} system-ui, sans-serif`; context.fillText(line, 10, 18 + index * lineHeight, width - 20); });
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)], { type: 'image/svg+xml;charset=utf-8' }));
  try {
    const image = new Image();
    await new Promise<void>((resolve, reject) => { image.onload = () => resolve(); image.onerror = () => reject(new Error('The chart image could not be drawn.')); image.src = url; });
    context.drawImage(image, 0, top, width, height);
  } finally { URL.revokeObjectURL(url); }
  const png = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/png'));
  if (!png) throw new Error('The chart image could not be saved.');
  return png;
}

export async function downloadSvgPng(svg: SVGSVGElement, filename: string, caption: string[]) {
  downloadBlob(await renderSvgPng(svg, caption), filename);
}

/** True when this browser can put an image on the clipboard (needs a secure page; absent in some browsers). */
export const canCopyImage = (): boolean => typeof ClipboardItem !== 'undefined' && !!globalThis.navigator?.clipboard?.write;

/** Same picture as the PNG download, placed on the clipboard so it can be pasted into a note or message. */
export async function copySvgPng(svg: SVGSVGElement, caption: string[]) {
  if (!canCopyImage()) throw new Error('This browser cannot copy images. Use the PNG button to save the chart instead.');
  const png = await renderSvgPng(svg, caption);
  try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })]); }
  catch { throw new Error('The browser blocked copying the chart image. Use the PNG button to save it instead.'); }
}
