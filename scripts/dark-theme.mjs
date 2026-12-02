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
  if (role === 'ring') return Math.max(L, 0.74);     // focus outlines must stay visible
  // 'auto' (fill, stroke, stop-color): flip clear extremes, keep mid-light tones.
  if (L >= 0.75) return mapLightness(L, 'border');
  if (L <= 0.6) return Math.max(0.68, mapLightness(L, 'fg'));
  return L;
}

const CHROMA = { bg: 0.6, fg: 1, border: 0.7, auto: 1, ring: 1 };

export function mapColor(rgb, role) {
  const [L, a, b] = rgbToOklab(rgb);
  const k = mapLightness(L, role) === L ? 1 : CHROMA[role];
  return oklabToRgb([mapLightness(L, role), a * k, b * k]);
}

// ---------- parsing ----------
// CSS named colors (values read from Chromium); transparent/currentcolor are not colors to map.
const NAMED = Object.fromEntries('aliceblue:f0f8ff antiquewhite:faebd7 aqua:00ffff aquamarine:7fffd4 azure:f0ffff beige:f5f5dc bisque:ffe4c4 black:000000 blanchedalmond:ffebcd blue:0000ff blueviolet:8a2be2 brown:a52a2a burlywood:deb887 cadetblue:5f9ea0 chartreuse:7fff00 chocolate:d2691e coral:ff7f50 cornflowerblue:6495ed cornsilk:fff8dc crimson:dc143c cyan:00ffff darkblue:00008b darkcyan:008b8b darkgoldenrod:b8860b darkgray:a9a9a9 darkgreen:006400 darkgrey:a9a9a9 darkkhaki:bdb76b darkmagenta:8b008b darkolivegreen:556b2f darkorange:ff8c00 darkorchid:9932cc darkred:8b0000 darksalmon:e9967a darkseagreen:8fbc8f darkslateblue:483d8b darkslategray:2f4f4f darkslategrey:2f4f4f darkturquoise:00ced1 darkviolet:9400d3 deeppink:ff1493 deepskyblue:00bfff dimgray:696969 dimgrey:696969 dodgerblue:1e90ff firebrick:b22222 floralwhite:fffaf0 forestgreen:228b22 fuchsia:ff00ff gainsboro:dcdcdc ghostwhite:f8f8ff gold:ffd700 goldenrod:daa520 gray:808080 green:008000 greenyellow:adff2f grey:808080 honeydew:f0fff0 hotpink:ff69b4 indianred:cd5c5c indigo:4b0082 ivory:fffff0 khaki:f0e68c lavender:e6e6fa lavenderblush:fff0f5 lawngreen:7cfc00 lemonchiffon:fffacd lightblue:add8e6 lightcoral:f08080 lightcyan:e0ffff lightgoldenrodyellow:fafad2 lightgray:d3d3d3 lightgreen:90ee90 lightgrey:d3d3d3 lightpink:ffb6c1 lightsalmon:ffa07a lightseagreen:20b2aa lightskyblue:87cefa lightslategray:778899 lightslategrey:778899 lightsteelblue:b0c4de lightyellow:ffffe0 lime:00ff00 limegreen:32cd32 linen:faf0e6 magenta:ff00ff maroon:800000 mediumaquamarine:66cdaa mediumblue:0000cd mediumorchid:ba55d3 mediumpurple:9370db mediumseagreen:3cb371 mediumslateblue:7b68ee mediumspringgreen:00fa9a mediumturquoise:48d1cc mediumvioletred:c71585 midnightblue:191970 mintcream:f5fffa mistyrose:ffe4e1 moccasin:ffe4b5 navajowhite:ffdead navy:000080 oldlace:fdf5e6 olive:808000 olivedrab:6b8e23 orange:ffa500 orangered:ff4500 orchid:da70d6 palegoldenrod:eee8aa palegreen:98fb98 paleturquoise:afeeee palevioletred:db7093 papayawhip:ffefd5 peachpuff:ffdab9 peru:cd853f pink:ffc0cb plum:dda0dd powderblue:b0e0e6 purple:800080 rebeccapurple:663399 red:ff0000 rosybrown:bc8f8f royalblue:4169e1 saddlebrown:8b4513 salmon:fa8072 sandybrown:f4a460 seagreen:2e8b57 seashell:fff5ee sienna:a0522d silver:c0c0c0 skyblue:87ceeb slateblue:6a5acd slategray:708090 slategrey:708090 snow:fffafa springgreen:00ff7f steelblue:4682b4 tan:d2b48c teal:008080 thistle:d8bfd8 tomato:ff6347 turquoise:40e0d0 violet:ee82ee wheat:f5deb3 white:ffffff whitesmoke:f5f5f5 yellow:ffff00 yellowgreen:9acd32'.split(' ').map(e => { const [n, h] = e.split(':'); return [n, [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16))]; }));
// url(...) and quoted strings are matched first so file names and content are never recolored.
const COLOR_RE = new RegExp(`url\\([^)]*\\)|"[^"]*"|'[^']*'|#[0-9a-fA-F]{3,8}\\b|(?:rgba?|hsla?|hwb|oklab|oklch)\\([^)]*\\)|(?<![\\w-])(?:${Object.keys(NAMED).join('|')})(?![\\w(-])`, 'gi');
export const colorsIn = value => (value.match(COLOR_RE) || []).filter(t => !/^(url\(|["'])/i.test(t));

const num = (p, pct = 1) => (p === 'none' ? 0 : p.endsWith('%') ? (parseFloat(p) * pct) / 100 : parseFloat(p));
const hue = p => { const v = parseFloat(p); return (/turn$/.test(p) ? v * 360 : /rad$/.test(p) ? (v * 180) / Math.PI : /grad$/.test(p) ? v * 0.9 : v) % 360; };
function hslToRgb(h, s, l) {
  const f = n => { const k = (n + h / 30) % 12; return l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)); };
  return [f(0), f(8), f(4)].map(v => v * 255);
}

export function parseColor(token) {
  token = token.trim();
  const lower = token.toLowerCase();
  if (NAMED[lower]) return { rgb: NAMED[lower], alpha: null };
  if (token[0] === '#') {
    let hex = token.slice(1);
    if (![3, 4, 6, 8].includes(hex.length)) return null;
    if (hex.length <= 4) hex = [...hex].map(c => c + c).join('');
    const n = [0, 2, 4, 6].slice(0, hex.length / 2).map(i => parseInt(hex.slice(i, i + 2), 16));
    return { rgb: n.slice(0, 3), alpha: n.length === 4 ? n[3] / 255 : null };
  }
  const fn = lower.match(/^([a-z]+)\(/)?.[1];
  const parts = lower.replace(/^[a-z]+\(|\)$/g, '').split(/[\s,/]+/).filter(Boolean);
  if (!fn || parts.length < 3) return null;
  const alpha = parts[3] == null ? null : num(parts[3]);
  if (parts.slice(0, 3).some(p => p === 'from' || p.includes('('))) return null;
  let rgb;
  if (fn === 'rgb' || fn === 'rgba') rgb = parts.slice(0, 3).map(p => num(p, 255));
  else if (fn === 'hsl' || fn === 'hsla') rgb = hslToRgb(hue(parts[0]), num(parts[1]), num(parts[2]));
  else if (fn === 'hwb') {
    const [w, b] = [num(parts[1]), num(parts[2])], k = w + b > 1 ? w + b : 1;
    rgb = hslToRgb(hue(parts[0]), 1, 0.5).map(v => (v / 255 * (1 - w / k - b / k) + w / k) * 255);
  } else if (fn === 'oklab' || fn === 'oklch') {
    const L = num(parts[0]), x = num(parts[1], 0.4), y = num(parts[2], fn === 'oklab' ? 0.4 : 360);
    const [a, b] = fn === 'oklab' ? [x, y] : [x * Math.cos(hue(parts[2]) * Math.PI / 180), x * Math.sin(hue(parts[2]) * Math.PI / 180)];
    rgb = oklabToLinear([L, a, b]).map(v => Math.round(Math.min(1, Math.max(0, toGamma(Math.min(1, Math.max(0, v))))) * 255));
  } else return null;
  if (rgb.some(v => !Number.isFinite(v)) || (alpha != null && !Number.isFinite(alpha))) return null;
  return { rgb: rgb.map(v => Math.min(255, Math.max(0, v))), alpha };
}

const hex2 = v => Math.round(v).toString(16).padStart(2, '0');
function formatColor(rgb, alpha) {
  if (alpha == null || alpha >= 1) return '#' + rgb.map(hex2).join('');
  return `rgba(${rgb.map(Math.round).join(',')},${+alpha.toFixed(3)})`;
}

export function roleFor(prop) {
  const p = prop.toLowerCase();
  if (p.startsWith('--')) {
    if (/shadow|elevation|elev(?![a-z])/.test(p)) return 'shadow';
    if (/ring|focus|outline/.test(p)) return 'ring';
    if (/bg|background|surface|cream|paper|panel|card|fill-area/.test(p)) return 'bg';
    if (/line|border|rule|grid|divider/.test(p)) return 'border';
    if (/ink|text|muted|fg/.test(p)) return 'fg';
    return 'auto';
  }
  if (p === 'background' || p === 'background-color' || p === 'background-image') return 'bg';
  if (p === 'color' || p === '-webkit-text-fill-color' || p === 'caret-color' || p === 'text-decoration-color' || p === 'text-decoration') return 'fg';
  if (p === 'outline' || p === 'outline-color') return 'ring';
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

// Color notations the generator cannot map. They are listed in a build warning
// so a new style is not silently left light in the dark theme.
export function unmappedColors(value) {
  const bad = colorsIn(value).filter(t => !parseColor(t));
  const rest = value.replace(COLOR_RE, ' ');
  bad.push(...(rest.match(/\b(?:lab|lch|light-dark|color)\([^)]*\)?|\b(?:rgba?|hsla?|hwb|oklab|oklch)\(\s*from\b[^)]*\)?/gi) || []));
  if (/\bcolor-mix\(/i.test(value) && /\b(?:var\(|currentcolor)/i.test(value)) bad.push(value);
  return bad;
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
    for (const token of colorsIn(decl.value)) {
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
  rule.each(decl => { if (decl.type === 'decl' && roleFor(decl.prop) && colorsIn(decl.value).length) twin.append(decl.clone()); });
  return twin;
}

export default function folioDarkTheme() {
  return {
    postcssPlugin: 'folio-dark-theme',
    Once(root, { result }) {
      const file = root.source?.input?.file || '';
      if (!/[\\/]src[\\/]/.test(file) || SKIP_FILES.some(re => re.test(file))) return;
      const isIsland = findIslands(root);
      const unmapped = [];
      root.walkDecls(decl => {
        if (inKeyframes(decl) || /data-theme|data-screen/.test(decl.parent?.selector || '') || !roleFor(decl.prop)) return;
        for (const token of unmappedColors(decl.value)) unmapped.push({ decl, text: `${decl.prop}: ${token}` });
      });
      if (unmapped.length) {
        const shown = unmapped.slice(0, 8).map(u => `line ${u.decl.source?.start?.line ?? '?'} ${u.text}`).join('; ');
        result.warn(`folio-dark-theme: ${unmapped.length} color value(s) cannot be mapped to the dark theme and stay as written: ${shown}${unmapped.length > 8 ? '; ...' : ''}`, { node: unmapped[0].decl });
      }
      const rules = [];
      root.walkRules(rule => rules.push(rule));
      for (const rule of rules) {
        if (inKeyframes(rule) || /data-theme|data-screen/.test(rule.selector)) continue;
        const ctx = context(rule);
        if (/@media[^@]*print/.test(ctx)) continue; // paper is always light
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
