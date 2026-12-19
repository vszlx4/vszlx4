"""
Draws the dashboard SVG (dark) from the numbers in metrics.build().

Layout: 12 columns of 56px with 16px gutters and 24px margins (896px wide), in four rows. Cards use GitHub's 6px corners
and 20px padding.
Two themes follow GitHub's own dark and light palettes. The interface is monochrome and brightness marks emphasis;
green, red and amber carry meaning only (added, pass/fail, activity status). Language and commit-type hues identify
a language or a type of change and nothing else.
"""
import math

from . import charts as ch
from . import metrics

M, G, COL = 24, 16, 56
W = M * 2 + 12 * COL + 11 * G  # 896
P = 20  # card padding
R = 6  # card radius, GitHub's (Primer) medium radius
R_INNER = 4  # tooltips and other boxes inside a card
ROW_H = 216  # height of rows 2 and 3

SANS = "'Geist','SF Pro Text','Segoe UI Variable Text','Segoe UI',system-ui,sans-serif"
THEMES = {
    'dark': dict(  # GitHub dark: canvas #0d1117, overlays #161b22, borders #30363d
        bg='#0d1117', card='#161b22', line='#30363d', inset='#0d1117', grid='#21262d',
        text='#e6edf3', text2='#9198a1', muted='#7d8590', faint='#21262d', mid='#6e7681', dim='#3d444d',
        green='#3fb950', red='#f85149', amber='#d29922', blue='#4493f8', purple='#ab7df8',
        lang={'Python': '#f5d547', 'Svelte': '#f0661f', 'TypeScript': '#4a8fe0', 'HTML': '#cc2f5a', 'CSS': '#c4a1ff',
              'JavaScript': '#e8c547', 'Go': '#3fc1d9', 'Rust': '#d9875a', 'Shell': '#89e051', 'Other': '#6e7681'},
        spare=['#2dba9f', '#e05dad', '#a3b8ff', '#b08d57', '#9fbf3b'],  # for languages without a colour above
        types={'Feature': '#3fb950', 'Fix': '#4493f8', 'Refactor': '#f0883e', 'Test': '#ab7df8', 'Docs': '#39c5cf',
               'Maintenance': '#6e7681'},
    ),
    'light': dict(  # GitHub light: canvas #ffffff, muted surfaces #f6f8fa, borders #d1d9e0
        bg='#ffffff', card='#f6f8fa', line='#d1d9e0', inset='#ffffff', grid='#e6eaef',
        text='#1f2328', text2='#59636e', muted='#6e7781', faint='#e6eaef', mid='#8c959f', dim='#c8d1da',
        green='#1a7f37', red='#d1242f', amber='#9a6700', blue='#0969da', purple='#8250df',
        lang={'Python': '#9a6700', 'Svelte': '#f0781f', 'TypeScript': '#0969da', 'HTML': '#a0114a', 'CSS': '#c49cf7',
              'JavaScript': '#bf8700', 'Go': '#1b7c83', 'Rust': '#bc4c00', 'Shell': '#4d8a1f', 'Other': '#8c959f'},
        spare=['#0e8a6f', '#bf3989', '#5a6fd6', '#8a6a3b', '#6b8a1f'],
        types={'Feature': '#1a7f37', 'Fix': '#0969da', 'Refactor': '#bc4c00', 'Test': '#8250df', 'Docs': '#1b7c83',
               'Maintenance': '#8c959f'},
    ),
}
T, LANG, TYPE = THEMES['dark'], THEMES['dark']['lang'], THEMES['dark']['types']
TYPE_LABEL = {'Docs': 'Documentation'}
STATUS_TONE = {'Active': 'green', 'Production': 'blue', 'On Hold': 'purple', 'Off Track': 'amber', 'Deprecated': 'red'}  # others neutral
MAX_REPO_ROWS = 10  # the ten repositories with the most recent commits
LANG_LABEL = {'Jupyter Notebook': 'Jupyter', 'Visual Basic .NET': 'VB.NET', 'Vim Script': 'Vim'}  # GitHub names too long to fit


def col(i):
    return M + i * (COL + G)


def span(n):
    return n * COL + (n - 1) * G


def tw(s, size):
    """Approximate rendered width of sans text; numbers are tabular so this is stable."""
    return len(s) * size * 0.56


def twb(s, size):
    """Approximate width of semibold text, which runs wider than tw() allows for (digits and % especially)."""
    return len(s) * size * 0.6


def fit(s, size, width):
    """s, cut short with an ellipsis if it would be wider than width."""
    n = int(width / (size * 0.56))
    return s if len(s) <= n else s[:max(1, n - 1)].rstrip() + '…'


class D(ch.Svg):
    def tx(self, x, y, s, size=12, fill=None, weight=None, anchor=None, cls=None):
        self.o.append('<text x="{}" y="{}" font-size="{}" fill="{}"{}{}{}>{}</text>'.format(
            ch._num(x), ch._num(y), size, fill or T['text'], ' font-weight="{}"'.format(weight) if weight else '',
            ' text-anchor="{}"'.format(anchor) if anchor else '', ' class="{}"'.format(cls) if cls else '', ch.esc(s)))

    def card(self, x, y, w, h, title, sub=None):
        self.el('rect', x=x + 0.5, y=y + 0.5, width=w - 1, height=h - 1, rx=R, fill=T['card'], stroke=T['line'])
        self.tx(x + P, y + 28, title, 14, T['text'], 600)
        if sub:
            self.tx(x + P, y + 45, sub, 11.5, T['muted'])

    def pill(self, x, y, label, tone=None, anchor='start'):
        """Rounded chip; tone tints it (green/red/amber), otherwise neutral."""
        w = tw(label, 11) + 18
        x0 = x - w if anchor == 'end' else x
        fill = tone or T['text2']
        self.el('rect', x=x0, y=y, width=w, height=22, rx=11, fill=fill, fill_opacity=0.12 if tone else 0.06,
                stroke=fill, stroke_opacity=0.25 if tone else 0.12)
        self.tx(x0 + w / 2, y + 15, label, 11, tone or T['text2'], 500, 'middle')
        return w

    def tag(self, x, y, label, tone=None, width=56):
        """Fixed-width status tag with square corners, so a column of them stacks evenly."""
        fill = tone or T['text2']
        self.el('rect', x=x, y=y, width=width, height=20, rx=2, fill=fill, fill_opacity=0.12 if tone else 0.07,
                stroke=fill, stroke_opacity=0.3 if tone else 0.18)
        self.tx(x + width / 2, y + 14, label, 11, tone or T['text2'], 500, 'middle')

    def dot_label(self, x_right, y, label, size, fill, dot, weight=None):
        """Status dot and label in one right-aligned text element, so the browser keeps the gap and the right edge exact."""
        self.o.append('<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="end"{w}>'
                      '<tspan fill="{dot}" font-size="{ds}" dy="-1">\u25cf</tspan><tspan dx="5" dy="1">{label}</tspan></text>'.format(
                          x=ch._num(x_right), y=ch._num(y), size=size, fill=fill, w=' font-weight="{}"'.format(weight) if weight else '',
                          dot=dot, ds=ch._num(size * 0.7), label=ch.esc(label)))

    def legend(self, x_right, y, items):
        """Legend items (label, colour, dashed) in one right-aligned text element, so it ends exactly on x_right like the
        card's other content. A dot marks a solid series and a dash pair a dashed one."""
        parts = []
        for i, (label, color, dashed) in enumerate(items):
            marker = ('<tspan fill="{c}" font-size="11"{dx} dy="-0.5" letter-spacing="1">\u2013\u2013</tspan>' if dashed else
                      '<tspan fill="{c}" font-size="8" dy="-1"{dx}>\u25cf</tspan>').format(c=color, dx=' dx="16"' if i else '')
            parts.append(marker + '<tspan dx="5" dy="{}">{}</tspan>'.format(0.5 if dashed else 1, ch.esc(label)))
        self.o.append('<text x="{}" y="{}" font-size="11" fill="{}" text-anchor="end">{}</text>'.format(
            ch._num(x_right), ch._num(y), T['text2'], ''.join(parts)))


def monotone(points):
    """Monotone cubic (Fritsch-Carlson) path: smooth, never overshoots the data."""
    n = len(points)
    if n < 2:
        return ''
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [d[0]] + [0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            s = a * a + b * b
            if s > 9:
                k = 3 / math.sqrt(s)
                m[i], m[i + 1] = k * a * d[i], k * b * d[i]
    out = 'M {:.1f} {:.1f}'.format(xs[0], ys[0])
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        out += ' C {:.1f} {:.1f} {:.1f} {:.1f} {:.1f} {:.1f}'.format(xs[i] + h / 3, ys[i] + m[i] * h / 3,
                                                                    xs[i + 1] - h / 3, ys[i + 1] - m[i + 1] * h / 3, xs[i + 1], ys[i + 1])
    return out


def change(now, base):
    """Pill text and tone for now vs a baseline."""
    if base <= 0:
        return ('New', T['green']) if now else ('No change', None)
    r = now / base - 1
    if abs(r) < 0.005:
        return 'No change', None
    txt = '{:.1f}×'.format(now / base) if r >= 1 else ('+' if r > 0 else '−') + '{:.0f}%'.format(abs(r) * 100)  # 12.8×, not +12.8×
    return txt, T['green'] if r > 0 else T['red']


def day(d):
    """'3 Oct' style date, no leading zero."""
    return '{} {}'.format(d.day, d.strftime('%b'))


def stamp(d):
    return '{} {} {}, {}'.format(d.day, d.strftime('%b'), d.year, d.strftime('%H:%M'))


def duration(sec):
    if sec is None:
        return '-'
    if sec < 90:
        return '{:.0f}s'.format(sec)
    if sec < 5400:
        return '{:.0f}m'.format(sec / 60)
    if sec < 172800:
        return '{:.1f}h'.format(sec / 3600)
    return '{:.1f}d'.format(sec / 86400)


def draw(m):
    H = 2000  # trimmed to the content at the end
    s = D(W, H, T)
    s.o.append('<style>text{{font-family:{};font-variant-numeric:tabular-nums}}.num{{letter-spacing:-0.02em}}</style>'.format(SANS))
    s.rect(0, 0, W, H, T['bg'])
    tot, runs, mo, now = m['totals'], m['runs'], m['momentum'], m['now']
    rows_y = [M]  # top of each row
    heights = [76, ROW_H, ROW_H]
    for h_ in heights:
        rows_y.append(rows_y[-1] + h_ + G)

    # ---------------------------------------------------------------- row 1: lifetime totals and the last 30 days, one strip
    y, h = rows_y[0], heights[0]
    x, w = col(0), span(12)
    s.el('rect', x=x + 0.5, y=y + 0.5, width=w - 1, height=h - 1, rx=R, fill=T['card'], stroke=T['line'])
    figs = [('Total Commits', ch.fmt_int(tot['commits']), None), ('Lines Added', ch.fmt_compact(tot['added']), None),
            ('Repositories', ch.fmt_int(len(m['repo_table'])), None),
            ('Commits, Last 30 Days', ch.fmt_int(mo['last']['commits']), change(mo['last']['commits'], mo['prev']['commits'])),
            ('Active Days, Last 30 Days', ch.fmt_int(mo['last']['days']), change(mo['last']['days'], mo['prev']['days']))]
    cw = (w - 2 * P) / len(figs)
    for i, (lab, val, delta) in enumerate(figs):
        fx = x + P + i * cw
        if i:
            s.vline(fx - 12, y + 16, y + h - 16, T['line'])
        s.tx(fx, y + 27, lab, 11.5, T['text2'])
        s.tx(fx, y + 58, val, 24, T['text'], 600, cls='num')
        if delta:  # change against the 30 days before, beside the figure
            txt, tone = delta
            arrow = '↗ ' if tone == T['green'] else '↘ ' if tone == T['red'] else ''
            s.pill(fx + tw(val, 24) * 1.02 + 8, y + 40, arrow + txt, tone)

    # ---------------------------------------------------------------- row 2 left: commit activity, last 30 days, daily
    y, h = rows_y[1], ROW_H
    x, w = col(0), span(6)
    days = m['days_last']
    vals = [v for _, v in days]
    prev = [v for _, v in m['days_prev']]  # the 30 days before, day i drawn under day i of the current window
    s.card(x, y, w, h, 'Commit Activity', 'Daily commits over the last 30 days')
    s.legend(x + w - P, y + 28, [('Last 30 days', T['text'], False), ('Prior 30 days', T['mid'], True)])
    gx0, gx1, gt, gb = x + P + 28, x + w - P, y + 70, y + h - 36
    ticks = ch.nice_ticks(max(vals + prev + [1]), 4)
    sc = ch.Linear(0, ticks[-1], gb, gt)
    for v in ticks:
        s.hline(gx0, gx1, sc(v), T['grid'], dash=None if v == 0 else '2 4')
        s.tx(gx0 - 10, sc(v) + 4, ch.fmt_int(v), 10.5, T['muted'], anchor='end')
    xs = lambda i: gx0 + i / 29 * (gx1 - gx0)
    pts = [(xs(i), sc(v)) for i, v in enumerate(vals)]
    s.o.append('<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c}" stop-opacity="0.16"/>'
               '<stop offset="1" stop-color="{c}" stop-opacity="0"/></linearGradient></defs>'.format(c=T['text']))
    line = monotone(pts)
    s.el('path', d='{} L {:.1f} {:.1f} L {:.1f} {:.1f} Z'.format(line, gx1, gb, gx0, gb), fill='url(#area)')
    s.el('path', d=monotone([(xs(i), sc(v)) for i, v in enumerate(prev)]), fill='none', stroke=T['mid'], stroke_width=1.5,
         stroke_dasharray='4 3', stroke_linejoin='round')
    s.el('path', d=line, fill='none', stroke=T['text'], stroke_width=2, stroke_linejoin='round', stroke_linecap='round')
    for i in range(0, 28, 7):  # weekly labels, clear of "Today"
        s.tx(xs(i), gb + 20, day(days[i][0]), 10.5, T['muted'], anchor='middle')
    s.tx(gx1, gb + 20, 'Today', 10.5, T['muted'], anchor='end')
    if max(vals) > 0:
        pk = max(range(30), key=lambda i: (vals[i], i))
        px, py = pts[pk]
        # amber, so the busiest-day marker can't be mistaken for the grey dashed prior-period line
        s.el('line', x1=px, y1=gt - 4, x2=px, y2=gb, stroke=T['amber'], stroke_dasharray='3 3')
        s.el('circle', cx=px, cy=py, r=5, fill=T['card'], stroke=T['text'], stroke_width=2)
        l1, l2 = day(days[pk][0]) + ' ' + str(days[pk][0].year), '{} commits'.format(vals[pk])
        bw = max(tw(l1, 11), tw(l2, 13)) + 20
        bx = px + 10 if px + 10 + bw < gx1 else px - 10 - bw
        by = max(gt - 4, py - 16)
        s.el('rect', x=bx, y=by, width=bw, height=40, rx=R_INNER, fill=T['inset'], stroke=T['line'])
        s.tx(bx + 10, by + 16, l1, 11, T['text2'])
        s.tx(bx + 10, by + 32, l2, 13, T['text'], 600)
    else:
        s.tx((gx0 + gx1) / 2, (gt + gb) / 2, 'No commits in the last 30 days', 12, T['muted'], anchor='middle')

    # ---------------------------------------------------------------- row 2 right: commit categories, ranked list + monthly columns
    x, w = col(6), span(6)
    types = m['types']
    total_t = sum(types.values()) or 1
    s.card(x, y, w, h, 'Commit Categories', 'Classified by commit message prefix and keywords')
    lx0, lx1 = x + P, x + P + 168
    ranked = sorted((t_ for t_ in metrics.TYPES if types.get(t_)), key=lambda k: -types[k])
    top_n = max(types.values()) if types else 1
    for i, t_ in enumerate(ranked):
        ry = y + 76 + i * 23
        s.rect(lx0, ry - 9, 10, 10, TYPE[t_], rx=2)
        s.tx(lx0 + 18, ry, TYPE_LABEL.get(t_, t_), 12, T['text'], 500)
        s.tx(lx1 - 38, ry, ch.fmt_int(types[t_]), 12, T['text'], 600, 'end')
        s.tx(lx1, ry, ch.fmt_pct(types[t_] / total_t), 12, T['muted'], anchor='end')
        s.rect(lx0 + 18, ry + 5, (lx1 - lx0 - 18) * types[t_] / top_n, 2.5, TYPE[t_], rx=1.25)
    s.vline(lx1 + 16, y + 62, y + h - 18, T['line'])
    periods = m['periods']
    gx0, gx1, gt, gb = lx1 + 48, x + w - P, y + 70, y + h - 40
    ticks = ch.nice_ticks(max([p['commits'] for p in periods] + [1]), 3)
    sc = ch.Linear(0, ticks[-1], gb, gt)
    for v in ticks:
        s.hline(gx0, gx1, sc(v), T['grid'], dash=None if v == 0 else '2 4')
        s.tx(gx0 - 8, sc(v) + 4, ch.fmt_int(v), 10.5, T['muted'], anchor='end')
    band = (gx1 - gx0) / len(periods)
    bw = max(2, min(22, band * 0.62))
    for i, p in enumerate(periods):
        cxb = gx0 + band * (i + 0.5)
        acc = 0
        for t_ in metrics.TYPES:  # Feature at the bottom, same order as the list colours
            v = p['types'].get(t_, 0)
            if not v:
                continue
            y_top, y_bot = sc(acc + v), sc(acc)
            s.rect(cxb - bw / 2, y_top, bw, max(1, y_bot - y_top - (1.5 if acc else 0)), TYPE[t_], rx=1.5)
            acc += v
        if not p['commits']:
            s.rect(cxb - bw / 2, gb - 2, bw, 2, T['faint'], rx=1)
    long_span = len(periods) > 24
    last_x = -1e9
    for i, p in enumerate(periods):
        if long_span and not (i == 0 or p['key'][1] == 1):
            continue
        cxb = gx0 + band * (i + 0.5)
        if cxb - last_x >= 30:
            s.tx(cxb, gb + 20, str(p['year']) if long_span else p['label'], 10.5, T['muted'], anchor='middle')
            last_x = cxb

    # ---------------------------------------------------------------- row 3 left: language distribution (donut)
    y, h = rows_y[2], ROW_H
    x, w = col(0), span(4)
    langs = m['languages']
    vals_l = [(l, langs['totals'][l] if l != 'Other' else sum(v for k, v in langs['totals'].items() if k not in langs['top']))
              for l in langs['order']]
    grand = sum(v for _, v in vals_l) or 1
    spare = iter(T['spare'])
    color = {l: LANG[l] if l in LANG else next(spare, LANG['Other']) for l, _ in vals_l}
    s.card(x, y, w, h, 'Language Distribution', 'Current code: {} in {} repositor{}'.format(
        ch.fmt_bytes(grand), langs['repos'], 'y' if langs['repos'] == 1 else 'ies'))
    cx, cy, r = x + P + 50, y + 138, 46
    a = -math.pi / 2
    for l, v in vals_l:
        sw = 2 * math.pi * v / grand
        if sw > 0.04:
            s.el('path', d=_arc(cx, cy, r, a + 0.02, a + sw - 0.02), fill='none', stroke=color[l], stroke_width=14)
        a += sw
    if vals_l:
        top_l, top_v = vals_l[0]
        s.tx(cx, cy - 4, fit(LANG_LABEL.get(top_l, top_l), 11, 2 * r - 24), 11, T['text2'], anchor='middle')
        s.tx(cx, cy + 15, ch.fmt_pct(top_v / grand), 18, T['text'], 600, 'middle', cls='num')
    lx0, lx1 = x + P + 116, x + w - P
    top_y = cy - (len(vals_l) - 1) * 21 / 2 + 4  # legend centred on the ring
    for i, (l, v) in enumerate(vals_l):
        ry = top_y + i * 21
        s.el('circle', cx=lx0 + 4, cy=ry - 4, r=4, fill=color[l])
        s.tx(lx0 + 14, ry, fit(LANG_LABEL.get(l, l), 12, lx1 - lx0 - 14 - tw('00%', 12) - 4), 12, T['text'])
        s.tx(lx1, ry, ch.fmt_pct(v / grand), 12, T['text2'], anchor='end')

    # ---------------------------------------------------------------- row 3 middle: continuous integration
    # success rate and latest run, a 30-day strip of daily runs (passed over failed), then the counts in one line
    x, w = col(4), span(4)
    done_n = runs['success'] + runs['failure']
    s.card(x, y, w, h, 'Continuous Integration', '{} runs in {} repositor{}'.format(
        ch.fmt_int(done_n), runs['repos'], 'y' if runs['repos'] == 1 else 'ies'))
    s.tx(x + P, y + 70, 'Success Rate', 11, T['muted'])
    s.tx(x + w - P, y + 70, 'Latest Run', 11, T['muted'], anchor='end')
    s.tx(x + P, y + 94, ch.fmt_pct(runs['success'] / done_n, 1) if done_n else '-', 22, T['text'], 600, cls='num')
    done_runs = [(d, c) for d, c in m.get('ci_runs', []) if c in ('success', 'failure')]
    last = max(done_runs, key=lambda t_: t_[0]) if done_runs else None
    if last:
        ok = last[1] == 'success'
        label = ('Passed' if ok else 'Failed') + ', ' + day(last[0].astimezone(now.tzinfo))
        s.dot_label(x + w - P, y + 92, label, 12, T['text'], T['green'] if ok else T['red'], 500)
    else:
        s.tx(x + w - P, y + 92, 'None', 12, T['muted'], anchor='end')
    sx0, sx1, st, sb = x + P, x + w - P, y + 108, y + 144
    ci_days = m.get('ci_days') or []
    peak = max([p_ + f_ for _, p_, f_ in ci_days] + [1])
    slot = (sx1 - sx0) / max(len(ci_days), 1)
    bw = slot * 0.66
    for i, (_, p_, f_) in enumerate(ci_days):  # passed in green with failed stacked above in red
        bx = sx0 + i * slot + (slot - bw) / 2
        if not p_ + f_:
            s.rect(bx, sb - 2, bw, 2, T['faint'], rx=1)
            continue
        hp, hf = (sb - st) * p_ / peak, (sb - st) * f_ / peak
        if p_:
            s.rect(bx, sb - max(hp, 2), bw, max(hp, 2), T['green'], rx=1)
        if f_:
            s.rect(bx, sb - max(hp, 2 if p_ else 0) - max(hf, 2) - (1 if p_ else 0), bw, max(hf, 2), T['red'], rx=1)
    s.tx(sx0, sb + 15, '30 days ago', 10, T['muted'])
    s.tx(sx1, sb + 15, 'Today', 10, T['muted'], anchor='end')
    s.hline(x + P, x + w - P, y + h - 44, T['line'])
    fx = x + P  # one line of counts, each value followed by its label
    for val, lab in ((ch.fmt_int(runs['success']), 'passed'), (ch.fmt_int(runs['failure']), 'failed'),
                     (duration(runs['median']), 'median')):
        s.tx(fx, y + h - 18, val, 12.5, T['text'], 600, cls='num')
        fx += twb(val, 12.5) + 4
        s.tx(fx, y + h - 18, lab, 11, T['muted'])
        fx += tw(lab, 11) + 16

    # ---------------------------------------------------------------- row 3 right: activity records
    # streaks as the headline with the last 14 days beneath them, then four peaks in a 2 x 2 grid
    x, w = col(8), span(4)
    s.card(x, y, w, h, 'Activity Records', 'Streaks and peak activity')
    rec = m['records']
    lg = rec['longest']
    half = (w - 2 * P) / 2
    cur = rec['current_streak']
    streaks = [
        ('Current Streak', '{} day{}'.format(cur, '' if cur == 1 else 's'),
         'Since ' + day(rec['current_since']) if rec['current_since'] else
         'Last commit ' + day(rec['last_active']) if rec['last_active'] else ''),
        ('Longest Streak', '{} days'.format(lg[2]) if lg[2] else '-', '{} – {}'.format(day(lg[0]), day(lg[1])) if lg[2] else ''),
    ]
    for i, (lab, val, sub) in enumerate(streaks):
        fx = x + P + i * half
        s.tx(fx, y + 68, lab, 11, T['muted'])
        s.tx(fx, y + 88, val, 18, T['text'], 600, cls='num')
        s.tx(fx, y + 103, sub, 10.5, T['muted'])
    recent = m['days_last'][-14:]  # the last 14 days, today on the right; brighter for more commits
    busiest = max([v for _, v in recent] + [1])
    slot = (w - 2 * P + 4) / len(recent)
    for i, (_, v) in enumerate(recent):
        sx = x + P + i * slot
        if v:
            s.rect(sx, y + 113, slot - 4, 9, T['green'], rx=2, fill_opacity=round(0.35 + 0.65 * v / busiest, 2))
        else:
            s.rect(sx, y + 113, slot - 4, 9, T['faint'], rx=2)
    s.hline(x + P, x + w - P, y + 134, T['line'])
    wd = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    bd, bm = rec['busiest_day'], rec['busiest_month']
    peaks = [
        ('Busiest Day', '{} commits'.format(bd[1]) if bd else '-', '{} {}'.format(day(bd[0]), bd[0].year) if bd else ''),
        ('Busiest Month', '{} commits'.format(bm['commits']) if bm else '-', '{} {}'.format(bm['label'], bm['year']) if bm else ''),
        ('Top Weekday', wd[rec['weekday'][0]] if rec['weekday'] else '-',
         ch.fmt_pct(rec['weekday'][1] / tot['commits']) if rec['weekday'] else ''),
        ('Peak Hour', '{:02d}:00'.format(rec['hour'][0]) if rec['hour'] else '-', m['tz_label']),
    ]
    sub_x = x + w - P - 62  # context in a fixed column on the right, values right-aligned just before it
    for i, (lab, val, sub) in enumerate(peaks):
        ry = y + 154 + i * 17
        s.tx(x + P, ry, lab, 11, T['muted'])
        s.tx(sub_x - 8, ry, val, 11.5, T['text'], 600, 'end')
        s.tx(sub_x, ry, sub, 11, T['muted'])

    # ---------------------------------------------------------------- row 4: repositories, full width
    y = rows_y[3]
    # the repositories committed to most recently, public and private; private ones carry a lock and a muted name
    rows = sorted(m['repo_table'], key=lambda r_: r_['last'], reverse=True)[:MAX_REPO_ROWS]
    hy, pitch = y + 72, 28  # column header baseline, row pitch
    h = max(140, hy - y + 30 + (len(rows) - 1) * pitch + 18)
    x, w = col(0), span(12)
    total = len(m['repo_table'])
    s.card(x, y, w, h, 'Repositories', 'Most recent commits first' + ('' if total == len(rows) else ', {} of {} shown'.format(len(rows), total)))
    upd = 'Updated {} {}'.format(stamp(now), m['tz_label'])
    s.dot_label(x + w - P, y + 28, upd, 11, T['muted'], T['green'])
    X = dict(name=x + P, status=x + 160, lang=x + 248,  # a 20px gap between the status tags and the language dots
             commits=x + 376, d30=x + 434, added=x + 496, started=x + 578,
             prs=x + 618, tests=x + 666, ci=x + 690, last=x + w - P)
    for k, lab, anc in (('name', 'Repository', None), ('status', 'Status', None), ('lang', 'Language', None),
                        ('commits', 'Commits', 'end'), ('d30', '30 Days', 'end'), ('added', 'Lines', 'end'),
                        ('started', 'Started', 'end'), ('prs', 'PRs', 'end'), ('tests', 'Tests', 'end'), ('ci', 'CI', None),
                        ('last', 'Last Commit', 'end')):
        s.tx(X[k], hy, lab, 11, T['muted'], anchor=anc)
    s.hline(x + P, x + w - P, hy + 9, T['line'])
    for i, r_ in enumerate(rows):
        ry = hy + 30 + i * pitch
        if i:
            s.hline(x + P, x + w - P, ry - 18, T['grid'])
        status = r_['status']
        tone = T[STATUS_TONE[status]] if status in STATUS_TONE else None
        name_x, name_w = X['name'], X['status'] - X['name'] - 10
        if r_['private']:
            _lock(s, name_x, ry, T['muted'])
            name_x, name_w = name_x + 11, name_w - 11
        s.tx(name_x, ry, fit(r_['name'], 12.5, name_w), 12, T['muted'] if r_['private'] else T['text'], None if r_['private'] else 500)
        s.tag(X['status'], ry - 14, status, tone, width=68)
        if r_['language']:
            s.el('circle', cx=X['lang'] + 4, cy=ry - 4, r=4, fill=color.get(r_['language'], LANG.get(r_['language'], LANG['Other'])))
            s.tx(X['lang'] + 14, ry, fit(LANG_LABEL.get(r_['language'], r_['language']), 12, X['commits'] - X['lang'] - 14 - tw('000', 12) - 8),
                 12, T['text2'])
        else:
            s.tx(X['lang'], ry, '-', 12, T['muted'])
        s.tx(X['commits'], ry, ch.fmt_int(r_['commits']), 12, T['text'], 500, 'end')
        s.tx(X['d30'], ry, ch.fmt_int(r_['commits_30d']), 12, T['text'] if r_['commits_30d'] else T['muted'], anchor='end')
        s.tx(X['added'], ry, '+' + ch.fmt_compact(r_['added']), 12, T['green'], anchor='end')
        s.tx(X['started'], ry, r_['first'].astimezone(now.tzinfo).strftime('%b %Y'), 12, T['text2'], anchor='end')  # first commit
        for key, v in (('prs', r_['merged_prs']), ('tests', r_['test_files'])):  # None: not readable, shown as "-"
            s.tx(X[key], ry, '-' if v is None else ch.fmt_int(v), 12, T['muted'] if v is None else T['text2'], anchor='end')
        if r_['ci']:  # the repository's latest finished workflow run
            ok = r_['ci'] == 'success'
            s.el('circle', cx=X['ci'] + 4, cy=ry - 4, r=3.5, fill=T['green'] if ok else T['red'])
            s.tx(X['ci'] + 13, ry, 'Passed' if ok else 'Failed', 12, T['text2'])
        else:
            s.tx(X['ci'], ry, '-', 12, T['muted'])
        last_d = r_['last'].astimezone(now.tzinfo)
        s.tx(X['last'], ry, day(last_d) + ('' if last_d.year == now.year else ' ' + str(last_d.year)), 12, T['text2'], anchor='end')

    final_h = y + h + M
    s.o[1] = s.o[1].replace('height="{}"'.format(H), 'height="{}"'.format(final_h))
    s.h = final_h
    return s


def _lock(s, x, y, color):
    """7x8px padlock for private repositories, centred on the lowercase letters of text whose baseline is y."""
    s.el('rect', x=x, y=y - 4.5, width=7, height=5, rx=1, fill=color)
    s.el('path', d='M {:.2f} {:.2f} v -1.25 a 1.75 1.75 0 0 1 3.5 0 v 1.25'.format(x + 1.75, y - 4.5), fill='none', stroke=color,
         stroke_width=1.2)


def _arc(cx, cy, r, a0, a1):
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    return 'M {:.2f} {:.2f} A {} {} 0 {} 1 {:.2f} {:.2f}'.format(x0, y0, r, r, 1 if a1 - a0 > math.pi else 0, x1, y1)


def render(m, theme='dark'):
    global T, LANG, TYPE
    T, LANG, TYPE = THEMES[theme], THEMES[theme]['lang'], THEMES[theme]['types']
    svg = draw(m).render('Development activity dashboard')
    return svg.replace('role="img"', 'role="img" style="color-scheme:{}"'.format(theme), 1)
