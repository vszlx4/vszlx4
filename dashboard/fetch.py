"""
Collects everything the dashboard needs from the GitHub API into a data directory (see metrics.py for the layout).

Commits come from GraphQL (the author date keeps its original timezone offset); the file list of each commit comes
from REST and is cached by commit id in `files_cache`, so after the first run only new commits cost a request.
Standard library only.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = 'https://api.github.com'
TEST_PATH = re.compile(r'(^|/)(tests?|e2e|__tests__)/|(_test|\.test|\.spec)\.\w+$|(^|/)test_\w+\.py$')
FILES_PER_RUN = 1500  # REST budget for uncached commits in one run; the rest are fetched next run
MAX_RUN_PAGES = 50  # Actions runs per repository: the newest 5,000 at most
PAGE_FILES = 300  # GitHub lists at most this many files per page of a commit
CACHE_VERSION = 2  # 2: file lists span every page of a commit

HISTORY = '''
query($owner: String!, $name: String!, $author: CommitAuthor!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef {
      target {
        ... on Commit {
          history(first: 100, after: $cursor, author: $author) {
            pageInfo { hasNextPage endCursor }
            nodes { oid messageHeadline additions deletions author { date } parents { totalCount } }
          }
        }
      }
    }
  }
}'''


def _next(headers):
    m = re.search(r'<([^>]+)>;\s*rel="next"', (headers or {}).get('Link') or '')
    return m.group(1) if m else None


def redact(url):
    """Logs of a public repository are public: never print which repository a request was for."""
    return re.sub(r'/repos/[^/?]+/[^/?]+', '/repos/<repo>', url)


class GitHub:
    def __init__(self, token):
        self.token = token
        self.calls = 0

    def _request(self, url, body=None):
        headers = {'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
                   'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'profile-dashboard'}
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(5):
            self.calls += 1
            req = urllib.request.Request(url, data=data, headers=headers, method='POST' if data else 'GET')
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return json.loads(resp.read() or b'null'), resp.headers
            except urllib.error.HTTPError as e:
                retry = e.code in (502, 503, 504) or (e.code in (403, 429) and (e.headers.get('Retry-After') or
                                                                             e.headers.get('X-RateLimit-Remaining') == '0'))
                if e.code == 409:  # empty repository
                    return None, e.headers
                if not retry or attempt == 4:
                    raise RuntimeError('{} {} for {}'.format(e.code, e.reason, redact(url))) from None
                wait = int(e.headers.get('Retry-After') or 0) or min(60, 2 ** attempt * 5)
                print('  retrying {} in {}s ({})'.format(redact(url), wait, e.code), flush=True)
                time.sleep(wait)
            except urllib.error.URLError:
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt * 3)

    def rest(self, path):
        return self._request(path if path.startswith('http') else API + path)[0]

    def pages(self, path, key=None, limit=None):
        """Every page of a list endpoint; `key` names the list inside an object response (Actions runs, commit files)."""
        url, out, n = API + path, [], 0
        while url and (limit is None or n < limit):
            data, headers = self._request(url)
            out += ((data or {}).get(key) if key else data) or []
            url, n = _next(headers), n + 1
        return out

    def graphql(self, query, variables):
        data, _ = self._request(API + '/graphql', {'query': query, 'variables': variables})
        if data.get('errors'):
            raise RuntimeError('GraphQL: ' + ', '.join(sorted({e.get('type', 'error') for e in data['errors']})))  # messages can name repos
        return data['data']


def _optional(call, what):
    """call(), or None when the token may not read it (e.g. Actions on a private repository without that permission)."""
    try:
        return call()
    except RuntimeError as e:
        print('  {} unavailable: {}'.format(what, e), flush=True)
        return None


def _dump(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def _history(gh, owner, name, author):
    """Every non-merge commit on the default branch that matches the author filter."""
    cursor = None
    while True:
        data = gh.graphql(HISTORY, {'owner': owner, 'name': name, 'author': author, 'cursor': cursor})
        ref = (data.get('repository') or {}).get('defaultBranchRef')
        if not ref:
            return
        hist = ref['target']['history']
        for c in hist['nodes']:
            if c['parents']['totalCount'] < 2:  # merge commits repeat work already counted; a first commit has none
                yield c
        if not hist['pageInfo']['hasNextPage']:
            return
        cursor = hist['pageInfo']['endCursor']


def extra_emails():
    """Further author addresses that count as the account's own, from the EXTRA_AUTHOR_EMAILS secret (comma-separated).

    They are masked in the Actions log and never written anywhere: matching happens in the API query only.
    """
    emails = sorted({e.strip() for e in os.environ.get('EXTRA_AUTHOR_EMAILS', '').split(',') if e.strip()})
    if os.environ.get('GITHUB_ACTIONS'):
        for e in emails:
            print('::add-mask::' + e, flush=True)
    return emails


def collect(token, out_dir, files_cache):
    os.makedirs(out_dir, exist_ok=True)
    gh = GitHub(token)
    try:
        with open(files_cache, encoding='utf-8') as f:
            stored = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        stored = {}
    if stored.get('version') == CACHE_VERSION:
        cache = stored['files']
    else:  # version 1 was a bare map that stopped at the first page of files: refetch lists that filled it
        cache = {k: v for k, v in stored.items() if len(v) != PAGE_FILES}

    # The account is the token's owner, read fresh each run, so a renamed account needs no configuration change.
    user = gh.graphql('query { viewer { login id createdAt } }', {})['viewer']
    login, user_id = user['login'], user['id']
    _dump(os.path.join(out_dir, 'user.json'), {'login': login, 'created_at': user['createdAt']})
    # Nothing is read from the profile repository (it holds this dashboard) or from archived repositories.
    profile = '{0}/{0}'.format(login).lower()
    repos = [r for r in gh.pages('/user/repos?affiliation=owner,collaborator,organization_member&per_page=100')
             if not r.get('fork') and not r.get('archived') and r['full_name'].lower() != profile]
    _dump(os.path.join(out_dir, 'repos.json'), repos)
    print('{} repositories'.format(len(repos)), flush=True)

    # Commits by the account, plus, in repositories it owns, commits by its extra addresses (shared addresses such
    # as a bot's must not pull in other people's commits from repositories the account only collaborates on).
    emails = extra_emails()
    commits, budget = [], FILES_PER_RUN
    for r in repos:
        owner, name = r['full_name'].split('/', 1)
        authors = [{'id': user_id}] + ([{'emails': emails}] if emails and owner.lower() == login.lower() else [])
        seen, n = set(), 0
        for author in authors:
            try:
                found = [c for c in _history(gh, owner, name, author) if c['oid'] not in seen]
            except RuntimeError as e:
                print('  skipped a repository: {}'.format(e), flush=True)
                break
            for c in found:
                oid = c['oid']
                seen.add(oid)
                if oid in cache and not cache[oid] and c['additions'] + c['deletions']:
                    del cache[oid]  # a failed lookup, not an empty commit
                if oid not in cache and budget > 0:
                    budget -= 1
                    try:
                        files = gh.pages('/repos/{}/commits/{}'.format(r['full_name'], oid), 'files')
                        cache[oid] = [[f['filename'], f.get('additions', 0), f.get('deletions', 0)] for f in files]
                    except RuntimeError as e:  # left uncached, so the next run tries again
                        print('  commit details unavailable: {}'.format(e), flush=True)
                commits.append(dict(repo=name, sha=oid, date=c['author']['date'], subject=c['messageHeadline'], signed=False,
                                    additions=c['additions'], deletions=c['deletions'], files=cache.get(oid, [])))
                n += 1
        if n:
            print('  {}: {} commits'.format('private' if r.get('private') else r['full_name'], n), flush=True)
    _dump(os.path.join(out_dir, 'commits.json'), commits)
    os.makedirs(os.path.dirname(files_cache) or '.', exist_ok=True)
    _dump(files_cache, {'version': CACHE_VERSION, 'files': cache})
    if budget <= 0:
        print('File-list budget reached; remaining commits are fetched on the next run.', flush=True)

    # Current code size per language (GitHub's own byte counts, as on each repository page) of every repository
    # with authored commits, so deleted or rewritten code no longer counts
    mine = {c['repo'] for c in commits}
    _dump(os.path.join(out_dir, 'languages.json'),
          {r['name']: gh.rest('/repos/{}/languages'.format(r['full_name'])) or {} for r in repos if r['name'] in mine})

    # Actions runs, issues/PRs and test files for owned repositories with commits, public and private
    tests = {}
    for r in repos:
        if r['owner']['login'].lower() != login.lower() or r['name'] not in mine:
            continue
        full, name = r['full_name'], r['name']
        # each is skipped on its own when the token may not read it, and the panel then shows "-"
        runs = _optional(lambda: gh.pages('/repos/{}/actions/runs?per_page=100'.format(full), 'workflow_runs', MAX_RUN_PAGES),
                         'Actions runs')
        if runs is not None:
            _dump(os.path.join(out_dir, 'runs_{}.json'.format(name)), {'workflow_runs': runs})
        issues = _optional(lambda: gh.pages('/repos/{}/issues?state=all&per_page=100'.format(full)), 'Issues and PRs')
        if issues is not None:
            _dump(os.path.join(out_dir, 'iss_{}.json'.format(name)), issues)
        tree = _optional(lambda: gh.rest('/repos/{}/git/trees/{}?recursive=1'.format(
            full, urllib.parse.quote(r.get('default_branch') or 'main'))) or {}, 'File tree')
        if tree is not None:
            tests[name] = sum(1 for t in tree.get('tree', []) if t.get('type') == 'blob' and TEST_PATH.search(t['path']))
    _dump(os.path.join(out_dir, 'tests.json'), tests)
    print('{} commits, {} API calls'.format(len(commits), gh.calls), flush=True)


if __name__ == '__main__':
    collect(os.environ['ACCESS_TOKEN'], sys.argv[1], sys.argv[2])
