// Folio dark theme generator (PostCSS plugin used by vite.config.ts).
//
// The light stylesheets are the single source of truth. For every rule that
// sets a color, this plugin emits a twin rule right after it, scoped to
// html[data-theme="dark"], with the colors remapped in OKLab:
//   - backgrounds become dark surfaces (white panels slightly above the page),
//   - text becomes light while keeping its relative emphasis,
//   - borders and gridlines become dim lines,
//   - hues are kept, so green/red gains and losses stay green/red.
// Rules that are already dark-on-light "islands" (hero banner, primary
// buttons, toasts) keep their colors. Rules that already mention data-theme
// are hand-written and left alone. Light mode output is unchanged.

const DARK = 'html[data-theme="dark"]';
const SKIP_FILES = [/market-screen\.css$/, /dark-mode\.css$/];

// ---------- color math (sRGB <-> OKLab) ----------
const toLinear = c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const toGamma = c => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

export function rgbToOklab([r, g, b]) {
  const [lr, lg, lb] = [r, g, b].map(v => toLinear(v / 255));
  const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb);
  const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb);
  const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

function oklabToLinear([L, a, b]) {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
}

export function oklabToRgb([L, a, b]) {
  // Reduce chroma until the color fits in sRGB, keeping lightness and hue.
  for (let k = 1; k >= 0; k -= 0.05) {
    const lin = oklabToLinear([L, a * k, b * k]);
    if (lin.every(v => v >= -0.0005 && v <= 1.0005) || k < 0.05)
      return lin.map(v => Math.round(Math.min(1, Math.max(0, toGamma(Math.min(1, Math.max(0, v))))) * 255));
  }
  return [0, 0, 0];
}

export const relativeLuminance = rgb => {
  const [r, g, b] = rgb.map(v => toLinear(v / 255));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

// ---------- lightness mapping per role ----------
export function mapLightness(L, role) {
  if (role === 'bg') {
    if (L >= 0.96) return 0.2 - (1 - L);            // white panel .20, page .175
    if (L >= 0.6) return 0.16 + (0.96 - L) * 0.6;   // tinted chips, hovers
    if (L >= 0.4) return L * 0.8;                    // mid accent swatches
    return L;                                        // already dark
  }
  if (role === 'fg') {
    if (L > 0.85) return L;                          // already light text
    return Math.max(0.62, 0.98 - L * 0.5);           // dark ink -> light ink
  }
  if (role === 'border') {
    if (L >= 0.6) return 0.27 + (1 - L) * 0.5;
    return L;
  }
  // 'auto' (fill, stroke, stop-color): flip clear extremes, keep mid-light tones.
  if (L >= 0.75) return mapLightness(L, 'border');
  if (L <= 0.6) return Math.max(0.68, mapLightness(L, 'fg'));
  return L;
}

const CHROMA = { bg: 0.6, fg: 1, border: 0.7, auto: 1 };

export function mapColor(rgb, role) {
  const [L, a, b] = rgbToOklab(rgb);
  const k = mapLightness(L, role) === L ? 1 : CHROMA[role];
  return oklabToRgb([mapLightness(L, role), a * k, b * k]);
}

// ---------- parsing ----------
const COLOR_RE = /#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|\bwhite\b/g;

export function parseColor(token) {
  if (token === 'white') return { rgb: [255, 255, 255], alpha: null };
  if (token[0] === '#') {
    let hex = token.slice(1);
    if (![3, 4, 6, 8].includes(hex.length)) return null;
    if (hex.length <= 4) hex = [...hex].map(c => c + c).join('');
    const n = [0, 2, 4, 6].slice(0, hex.length / 2).map(i => parseInt(hex.slice(i, i + 2), 16));
    return { rgb: n.slice(0, 3), alpha: n.length === 4 ? n[3] / 255 : null };
  }
  const parts = token.replace(/rgba?\(|\)/g, '').split(/[\s,/]+/).filter(Boolean);
  if (parts.length < 3) return null;
  const rgb = parts.slice(0, 3).map(p => (p.endsWith('%') ? (parseFloat(p) * 255) / 100 : parseFloat(p)));
  if (rgb.some(v => !Number.isFinite(v))) return null;
  const alpha = parts[3] == null ? null : parts[3].endsWith('%') ? parseFloat(parts[3]) / 100 : parseFloat(parts[3]);
  return { rgb, alpha };
}

const hex2 = v => Math.round(v).toString(16).padStart(2, '0');
function formatColor(rgb, alpha) {
  if (alpha == null || alpha >= 1) return '#' + rgb.map(hex2).join('');
  return `rgba(${rgb.map(Math.round).join(',')},${+alpha.toFixed(3)})`;
}

export function roleFor(prop) {
  const p = prop.toLowerCase();
  if (p.startsWith('--')) {
    if (/bg|background|surface|cream|paper|panel|card|fill-area/.test(p)) return 'bg';
    if (/line|border|rule|grid|divider/.test(p)) return 'border';
    if (/ink|text|muted|fg/.test(p)) return 'fg';
    return 'auto';
  }
  if (p === 'background' || p === 'background-color' || p === 'background-image') return 'bg';
  if (p === 'color' || p === '-webkit-text-fill-color' || p === 'caret-color' || p === 'text-decoration-color' || p === 'text-decoration') return 'fg';
  if (p.startsWith('border') || p.startsWith('outline') || p === 'column-rule' || p === 'column-rule-color') return 'border';
  if (p === 'fill' || p === 'stroke' || p === 'stop-color' || p === 'flood-color' || p === 'lighting-color') return 'auto';
  if (p === 'box-shadow' || p === 'text-shadow') return 'shadow';
  return null;
}

export function mapValue(value, role) {
  return value.replace(COLOR_RE, token => {
    const parsed = parseColor(token);
    if (!parsed) return token;
    if (parsed.alpha === 0) return token;
    if (role === 'shadow') {
      // Dark shadows stay; light highlights become dim lines.
      const [L] = rgbToOklab(parsed.rgb);
      if (L < 0.6) return token;
      return formatColor(mapColor(parsed.rgb, 'border'), parsed.alpha);
    }
    return formatColor(mapColor(parsed.rgb, role), parsed.alpha);
  });
}

// ---------- selectors ----------
export function splitSelectors(selector) {
  const out = [];
  let depth = 0, quote = null, start = 0;
  for (let i = 0; i < selector.length; i++) {
    const c = selector[i];
    if (quote) { if (c === quote && selector[i - 1] !== '\\') quote = null; continue; }
    if (c === '"' || c === "'") quote = c;
    else if (c === '(' || c === '[') depth++;
    else if (c === ')' || c === ']') depth--;
    else if (c === ',' && depth === 0) { out.push(selector.slice(start, i).trim()); start = i + 1; }
  }
  out.push(selector.slice(start).trim());
  return out.filter(Boolean);
}

export function darkSelector(selector) {
  return splitSelectors(selector).map(s => {
    if (s.startsWith(':root')) return DARK + s.slice(5);
    if (/^html(?![\w-])/.test(s)) return DARK + s.slice(4);
    return `${DARK} ${s}`;
  }).join(',\n');
}

// ---------- selector structure (for per-selector dark islands) ----------
// "a .b > c.d:hover" -> [{comb:'',tokens:['a']},{comb:' ',tokens:['.b']},{comb:'>',tokens:['c','.d',':hover']}]
export function parseCompounds(selector) {
  const out = [];
  let depth = 0, quote = null, comb = '', cur = '';
  const flush = () => { if (cur) { out.push({ comb, tokens: simpleSelectors(cur) }); cur = ''; comb = ''; } };
  for (let i = 0; i < selector.length; i++) {
    const c = selector[i];
    if (quote) { cur += c; if (c === quote && selector[i - 1] !== '\\') quote = null; continue; }
    if (c === '"' || c === "'") { quote = c; cur += c; continue; }
    if (c === '(' || c === '[') depth++;
    if (c === ')' || c === ']') depth--;
    if (depth === 0 && /[\s>+~]/.test(c)) {
      flush();
      if (/\s/.test(c)) { if (!comb) comb = ' '; } else comb = c;
      continue;
    }
    cur += c;
  }
  flush();
  return out;
}

function simpleSelectors(compound) {
  const out = [];
  let depth = 0, start = 0;
  for (let i = 1; i <= compound.length; i++) {
    if (i < compound.length) {
      const c = compound[i];
      if (c === '(' || c === '[') depth++;
      else if (c === ')' || c === ']') depth--;
      if (depth > 0 || !(c === '.' || c === '#' || c === '[' || (c === ':' && compound[i - 1] !== ':'))) continue;
    }
    out.push(compound.slice(start, i)); start = i;
  }
  return out.filter(t => t !== '*' && t !== '&');
}

const compoundCovers = (a, b) => b.tokens.every(t => a.tokens.includes(t));

// True when every element matched by selector S is an element matched by I or
// a descendant of one: S's chain contains I's whole chain, and each of S's
// compounds along it is at least as specific as I's.
export function selectorCovers(S, I) {
  const m = I.length - 1;
  const prefix = (k, mi) => {
    if (mi === 0) return true;
    const comb = I[mi].comb;
    if (comb !== ' ') return k > 0 && S[k].comb === comb && compoundCovers(S[k - 1], I[mi - 1]) && prefix(k - 1, mi - 1);
    for (let j = k - 1; j >= 0; j--) {
      if (!/^[ >]$/.test(S[j + 1].comb)) break;
      if (compoundCovers(S[j], I[mi - 1]) && prefix(j, mi - 1)) return true;
    }
    return false;
  };
  return S.some((c, k) => compoundCovers(c, I[m]) && prefix(k, m));
}

// 'dark' when the rule's own opaque background is already dark, 'light' when
// it is clearly light, otherwise null.
function backgroundTone(rule) {
  let tone = null;
  rule.walkDecls(decl => {
    if (roleFor(decl.prop) !== 'bg') return;
    for (const token of decl.value.match(COLOR_RE) || []) {
      const parsed = parseColor(token);
      if (!parsed || (parsed.alpha != null && parsed.alpha < 0.5)) continue;
      const L = rgbToOklab(parsed.rgb)[0];
      if (L < 0.5) tone = 'dark';
      else if (L > 0.85 && tone !== 'dark') tone = 'light';
    }
  });
  return tone;
}

function inKeyframes(node) {
  for (let p = node.parent; p; p = p.parent) if (p.type === 'atrule' && /keyframes$/i.test(p.name)) return true;
  return false;
}

// "@media(max-width:760px)": the at-rules around a rule.
function context(node) {
  const parts = [];
  for (let p = node.parent; p && p.type !== 'root'; p = p.parent) if (p.type === 'atrule') parts.unshift(`@${p.name}${p.params.replace(/\s+/g, '')}`);
  return parts.join('');
}

// Dark islands are found per full selector, state and media context, not per
// class name: ".calendar-day.today .calendar-day-number" is an island, plain
// ".calendar-day-number" is not. A light rule inside an island (a light card in
// the dark hero) cancels the island for its own subtree. Returns a predicate
// isIsland(selector, ctx) for one comma-free selector.
export function findIslands(root) {
  const islands = [], lights = [];
  root.walkRules(rule => {
    if (inKeyframes(rule) || rule.selector.includes('data-theme')) return;
    const tone = backgroundTone(rule);
    if (!tone) return;
    const ctx = context(rule);
    for (const s of splitSelectors(rule.selector)) (tone === 'dark' ? islands : lights).push({ sel: parseCompounds(s), ctx });
  });
  // An island from the base stylesheet applies in every media context; one
  // inside @media only applies in that context.
  const reaches = (ctx, scope) => scope === '' || ctx.startsWith(scope);
  return (selector, ctx = '') => {
    const sel = parseCompounds(selector);
    return islands.some(i => reaches(ctx, i.ctx) && selectorCovers(sel, i.sel) &&
      !lights.some(l => reaches(ctx, l.ctx) && reaches(l.ctx, i.ctx) && selectorCovers(l.sel, i.sel) && selectorCovers(sel, l.sel)));
  };
}

// The island rule's colors, unchanged, under the dark scope. They then win over
// the twins of less specific rules, e.g. ".banner-meta" vs ".desk-banner .banner-meta".
function pinnedTwin(rule, selector) {
  const twin = rule.clone({ selector: darkSelector(selector) });
  twin.removeAll();
  rule.each(decl => { if (decl.type === 'decl' && roleFor(decl.prop) && decl.value.match(COLOR_RE)) twin.append(decl.clone()); });
  return twin;
}

export default function folioDarkTheme() {
  return {
    postcssPlugin: 'folio-dark-theme',
    Once(root) {
      const file = root.source?.input?.file || '';
      if (!/[\\/]src[\\/]/.test(file) || SKIP_FILES.some(re => re.test(file))) return;
      const isIsland = findIslands(root);
      const rules = [];
      root.walkRules(rule => rules.push(rule));
      for (const rule of rules) {
        if (inKeyframes(rule) || /data-theme|data-screen/.test(rule.selector)) continue;
        const ctx = context(rule);
        const island = [], normal = [];
        for (const s of splitSelectors(rule.selector)) (isIsland(s, ctx) ? island : normal).push(s);
        const added = [];
        if (normal.length) {
          const twin = rule.clone({ selector: darkSelector(normal.join(',')) });
          twin.removeAll();
          rule.each(decl => {
            if (decl.type !== 'decl') return;
            const role = roleFor(decl.prop);
            if (!role) return;
            const value = mapValue(decl.value, role);
            if (value !== decl.value) twin.append(decl.clone({ value }));
          });
          if (twin.nodes.length) added.push(twin);
        }
        if (island.length) { const twin = pinnedTwin(rule, island.join(',')); if (twin.nodes.length) added.push(twin); }
        let anchor = rule;
        for (const twin of added) { anchor.after(twin); anchor = twin; }
      }
    },
  };
}
folioDarkTheme.postcss = true;
