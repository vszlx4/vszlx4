"""
Turns raw data into the numbers the dashboard shows. Pure functions, no drawing.

Inputs (a data directory written by fetch.py; never committed, because it holds private repository names):
  commits.json                  one record per authored commit: repo, date (ISO, with offset), subject, files [path, +, -]
  repos.json                    repositories the token can see (REST)
  languages.json                bytes of code per language, per repository with authored commits (GitHub's language stats)
  runs_<repo>.json, iss_<repo>.json, tests.json   Actions runs, issues/PRs and test-file counts per owned repository
"""
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

# Files left out of line counts: lock files, generated snapshots and bundles, and plain-text data such as word lists
EXCLUDE = re.compile(r'(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|Cargo\.lock|uv\.lock)$'
                     r'|(^|/)meta/\d+_snapshot\.json$|\.min\.(js|css)$|\.map$|\.txt$', re.IGNORECASE)
AUTOMATED_RUN = ('Graph Update', 'pip in', 'npm in', 'github_actions in', 'Dependabot')
TYPES = ['Feature', 'Fix', 'Refactor', 'Test', 'Docs', 'Maintenance']
# A repository's status is the label set for it in statuses.json; without one it is Archived (archived on GitHub),
# Active (a commit in the last 30 days) or Idle.
STATUS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'statuses.json')
LABELS = ('Production', 'Stable', 'On Hold', 'Off Track', 'Deprecated')
_PREFIX = {'feat': 'Feature', 'feature': 'Feature', 'fix': 'Fix', 'bugfix': 'Fix', 'hotfix': 'Fix', 'refactor': 'Refactor',
           'perf': 'Refactor', 'style': 'Refactor', 'test': 'Test', 'tests': 'Test', 'docs': 'Docs', 'doc': 'Docs',
           'chore': 'Maintenance', 'ci': 'Maintenance', 'build': 'Maintenance', 'deps': 'Maintenance', 'release': 'Maintenance',
           'revert': 'Maintenance'}
_KEYWORDS = [  # first match wins, for messages without a conventional prefix
    ('Fix', r'\b(fix(e[sd])?|bug|hot ?fix|patch|repair|resolve[sd]?|correct)\b'),
    ('Test', r'\b(tests?|testing|spec|coverage|e2e|pytest|vitest)\b'),
    ('Refactor', r'\b(refactor\w*|clean ?up|rename[sd]?|move[sd]?|extract|simplif\w*|restructur\w*|reorgani[sz]\w*|tidy)\b'),
    ('Docs', r'\b(docs?|readme|documentation|changelog|comments?|licen[cs]e)\b'),
    ('Maintenance', r'\b(chore|ci|workflow|deps?|dependenc\w*|bump|upgrade|config\w*|setup|release|version|merge)\b'),
]


def commit_type(subject):
    """Conventional-commit prefix if present, else keywords; anything else is a feature-sized change."""
    m = re.match(r'^\s*(\w+)(\([^)]*\))?!?:', subject or '')
    if m and m.group(1).lower() in _PREFIX:
        return _PREFIX[m.group(1).lower()]
    low = (subject or '').lower()
    for kind, pat in _KEYWORDS:
        if re.search(pat, low):
            return kind
    return 'Feature'


def _load(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _time(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def _lines(c):
    if not c['files'] and 'additions' in c:  # file list not fetched yet: totals only
        return c['additions'], c['deletions']
    files = [f for f in c['files'] if not EXCLUDE.search(f[0])]
    return sum(f[1] for f in files), sum(f[2] for f in files)


def _months(first, last):
    k, end, out = first.year * 12 + first.month - 1, last.year * 12 + last.month - 1, []
    while k <= end:
        out.append((k // 12, k % 12 + 1))
        k += 1
    return out


def build(data_dir, now=None):
    repos = {r['name']: r for r in _load(os.path.join(data_dir, 'repos.json'), []) if not r.get('fork')}
    user = _load(os.path.join(data_dir, 'user.json'), {}) or {}
    login = (user.get('login') or '').lower()
    commits = _load(os.path.join(data_dir, 'commits.json'), [])
    for c in commits:
        c['dt'] = datetime.fromisoformat(c['date'])
        c['add'], c['del'] = _lines(c)
    commits.sort(key=lambda c: c['dt'])
    # "Today" and every date shown follow the usual offset of the commits, not whichever one happened to be last.
    offsets = Counter(c['dt'].utcoffset() for c in commits)
    off = offsets.most_common(1)[0][0] if offsets else timedelta(0)
    now = now or datetime.now(timezone(off))
    first = commits[0]['dt'] if commits else now
    m = {'now': now, 'first': first}
    mins = int(off.total_seconds()) // 60
    m['tz_label'] = 'UTC{}{}'.format('-' if mins < 0 else '+', abs(mins) // 60) + (':{:02d}'.format(abs(mins) % 60) if mins % 60 else '')

    # ---- totals
    m['totals'] = dict(commits=len(commits), added=sum(c['add'] for c in commits), removed=sum(c['del'] for c in commits))

    # ---- months: commits and commit types
    per = defaultdict(lambda: dict(commits=0, types=Counter()))
    for c in commits:
        p = per[(c['dt'].year, c['dt'].month)]
        p['commits'] += 1
        p['types'][commit_type(c['subject'])] += 1
    m['periods'] = [dict(key=k, label=datetime(k[0], k[1], 1).strftime('%b'), year=k[0], **per[k]) for k in _months(first, now)]
    m['types'] = sum((p['types'] for p in m['periods']), Counter())

    # ---- languages: the code in those repositories today, in bytes
    by_repo = _load(os.path.join(data_dir, 'languages.json'), {}) or {}
    lang_total = sum((Counter(v) for v in by_repo.values()), Counter())
    top = [l for l, _ in lang_total.most_common(5)]
    m['languages'] = dict(order=top + (['Other'] if len(lang_total) > len(top) else []), totals=lang_total, top=top,
                          repos=sum(1 for v in by_repo.values() if v))

    # ---- last 30 days against the 30 days before them, day by day (oldest first, today last)
    today = now.date()
    by_day = Counter(c['dt'].date() for c in commits)
    m['days_last'] = [(today - timedelta(days=29 - i), by_day[today - timedelta(days=29 - i)]) for i in range(30)]
    m['days_prev'] = [(today - timedelta(days=59 - i), by_day[today - timedelta(days=59 - i)]) for i in range(30)]

    def window(start, end):
        cs = [c for c in commits if start <= c['dt'].date() <= end]
        return dict(commits=len(cs), days=len({c['dt'].date() for c in cs}))
    m['momentum'] = dict(last=window(today - timedelta(days=29), today), prev=window(today - timedelta(days=59), today - timedelta(days=30)))

    # ---- records: streaks, busiest day and month, most active weekday, peak hour
    active = sorted(by_day)
    longest, run_start, best = (None, None, 0), None, 0
    for i, d in enumerate(active):
        run_start = d if i == 0 or (d - active[i - 1]).days > 1 else run_start
        length = (d - run_start).days + 1
        if length > best:
            best, longest = length, (run_start, d, length)
    current, d = 0, today if today in by_day else today - timedelta(days=1)  # a streak survives until a full day is missed
    while d in by_day:
        current, d = current + 1, d - timedelta(days=1)
    busiest_day = max(by_day.items(), key=lambda kv: (kv[1], kv[0])) if by_day else None
    busiest_month = max(m['periods'], key=lambda p: p['commits']) if commits else None
    weekdays = Counter(c['dt'].weekday() for c in commits)
    hours = Counter(c['dt'].hour for c in commits)
    m['records'] = dict(
        current_streak=current, current_since=d + timedelta(days=1) if current else None, last_active=active[-1] if active else None,
        longest=longest,
        busiest_day=busiest_day, busiest_month=busiest_month,
        weekday=weekdays.most_common(1)[0] if weekdays else None, hour=hours.most_common(1)[0] if hours else None)

    # ---- repositories with authored commits, public and private
    tests = _load(os.path.join(data_dir, 'tests.json'), {}) or {}
    labels = _load(STATUS_FILE, {}) or {}
    unknown = {k: v for k, v in labels.items() if v not in LABELS}
    if unknown:  # a typo fails the run, which keeps the previous images, rather than showing a wrong status
        raise ValueError('Unknown status in statuses.json: {} (use one of: {})'.format(unknown, ', '.join(LABELS)))
    m['repo_table'], m['ci_runs'], m['prs'] = [], [], []
    durations = []
    concl = Counter()
    ci_repos = 0
    for name in sorted({c['repo'] for c in commits}):
        cs = [c for c in commits if c['repo'] == name]
        meta = repos.get(name, {})
        r = dict(name=name, commits=len(cs), commits_30d=sum(1 for c in cs if c['dt'].date() > today - timedelta(days=30)),
                 added=sum(c['add'] for c in cs), deleted=sum(c['del'] for c in cs), last=max(c['dt'] for c in cs),
                 private=bool(meta.get('private')), archived=bool(meta.get('archived')), language=meta.get('language'),
                 test_files=tests.get(name))
        r['status'] = (labels.get(name) or ('Archived' if r['archived'] else
                       'Active' if (now - r['last']).days <= 30 else 'Idle'))
        read = _load(os.path.join(data_dir, 'runs_{}.json'.format(r['name'])))  # None when it could not be read
        ci_repos += read is not None
        runs = [x for x in (read or {}).get('workflow_runs', [])
                if x.get('event') != 'dynamic' and not x.get('name', '').startswith(AUTOMATED_RUN)]  # repo-defined workflows only
        concl.update(x.get('conclusion') for x in runs)
        done = [x for x in runs if x.get('conclusion') in ('success', 'failure')]
        r['ci'] = max(done, key=lambda x: x['created_at'])['conclusion'] if done else None  # latest finished run
        m['ci_runs'] += [(_time(x['created_at']), x.get('conclusion')) for x in runs]
        durations += [(_time(x['updated_at']) - _time(x['run_started_at'])).total_seconds()
                      for x in runs if x.get('run_started_at') and x.get('conclusion') in ('success', 'failure')]
        issues = _load(os.path.join(data_dir, 'iss_{}.json'.format(r['name'])))  # None when it could not be read
        for x in issues or []:
            if 'pull_request' in x and (x.get('user') or {}).get('login', '').lower() == login:  # your PRs, not bots'
                merged = x['pull_request'].get('merged_at')
                m['prs'].append(dict(repo=r['name'], state=x['state'], merged=_time(merged) if merged else None))
        r['merged_prs'] = None if issues is None else sum(1 for p in m['prs'] if p['repo'] == name and p['merged'])
        m['repo_table'].append(r)
    durations.sort()
    ci_by_day = defaultdict(Counter)  # finished runs per local day, for the 30-day strip
    for t_, c in m['ci_runs']:
        ci_by_day[t_.astimezone(now.tzinfo).date()][c] += 1
    m['ci_days'] = [(d, ci_by_day[d]['success'], ci_by_day[d]['failure']) for d, _ in m['days_last']]
    m['runs'] = dict(success=concl['success'], failure=concl['failure'], skipped=concl['skipped'], repos=ci_repos,
                     median=durations[len(durations) // 2] if durations else None)
    return m
