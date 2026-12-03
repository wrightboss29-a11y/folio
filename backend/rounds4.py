"""Round-4 additions: day change by group, notes Markdown export, 52-week range alerts from saved closes."""
import json

from .rounds import _as_of

RANGE_MIN_BARS = 120


def group_performance(store):
    """Average day change per group over priced members; a ticker counts in every group it belongs to."""
    items = [i for i in store.snapshot()['instruments'] if i['status'] in ('watching', 'holding')]
    groups = {}
    for i in items:
        pct = (i['indicators'] or {}).get('daily_pct')
        for name in i['groups'] or ['Ungrouped']:
            g = groups.setdefault(name, {'count': 0, 'moves': []})
            g['count'] += 1
            if pct is not None:g['moves'].append({'symbol': i['symbol'], 'change_pct': pct})
    out = []
    for name in sorted(groups):
        g = groups[name];moves = sorted(g['moves'], key=lambda m: m['change_pct'])
        out.append({'name': name, 'count': g['count'], 'priced': len(moves),
                    'avg_change_pct': sum(m['change_pct'] for m in moves) / len(moves) if moves else None,
                    'best': moves[-1] if moves else None, 'worst': moves[0] if moves else None})
    return {'as_of': _as_of(items), 'groups': out}


def notes_markdown(store):
    rows = store.rows('SELECT * FROM ticker_notes ORDER BY updated_at DESC, symbol')
    if not rows:return '# Folio notes\n\nNo notes saved.\n'
    parts = ['# Folio notes\n']
    for r in rows:
        tags = json.loads(r['tags_json'])
        parts.append(f"## {r['symbol']}\n\n_Updated {r['updated_at']}_\n")
        if tags:parts.append('Tags: ' + ', '.join(tags) + '\n')
        if r['note']:parts.append(r['note'] + '\n')
    return '\n'.join(parts)
