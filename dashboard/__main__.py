"""
python -m dashboard   (env: ACCESS_TOKEN, a token of the account the dashboard describes)

Fetches GitHub data into .cache/data, computes the metrics and writes dashboard-dark.svg and dashboard-light.svg.
If anything fails, the previous images are left untouched, so a bad run never publishes a broken one. Every run writes
the images, so "Updated" always shows the latest hourly check, not the last time the numbers changed.
"""
import os
import sys

from . import fetch, metrics, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, '.cache', 'data')
FILES_CACHE = os.path.join(ROOT, '.cache', 'commit-files.json')
OUTPUT = os.path.join(ROOT, 'dashboard-{}.svg')


def main():
    token = os.environ.get('ACCESS_TOKEN')
    if not token:
        sys.exit('ACCESS_TOKEN must be set.')
    fetch.collect(token, DATA, FILES_CACHE)
    data = metrics.build(DATA)
    svgs = {theme: render.render(data, theme) for theme in render.THEMES}  # render both before writing either
    for theme, svg in svgs.items():
        path = OUTPUT.format(theme)
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            f.write(svg)
        os.replace(path + '.tmp', path)
        print('wrote {} ({:,} bytes)'.format(os.path.basename(path), len(svg.encode())))


if __name__ == '__main__':
    main()
