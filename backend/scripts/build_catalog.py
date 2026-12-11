"""Build app/data/catalog.json from MIT OpenCourseWare videos hosted on archive.org.

Usage (from backend/):  python scripts/build_catalog.py [--courses-per-dept 3] [--lectures 6]

Only the Python standard library is needed. The output is committed so the app
never calls archive.org at startup; re-run the script to refresh or enlarge it.
Content licence: MIT OCW, Creative Commons BY-NC-SA (kept per course in the JSON).
"""
import argparse
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://archive.org'
OUT = Path(__file__).resolve().parents[1] / 'app' / 'data' / 'catalog.json'

# MIT department number -> French topic shown in the catalogue.
DEPARTMENTS = {
    '1': 'Génie civil et environnement', '2': 'Génie mécanique', '3': 'Science des matériaux',
    '4': 'Architecture', '5': 'Chimie', '6': 'Informatique et électronique', '7': 'Biologie',
    '8': 'Physique', '9': 'Neurosciences et sciences cognitives', '10': 'Génie chimique',
    '11': 'Urbanisme', '12': 'Sciences de la Terre', '14': 'Économie', '15': 'Management',
    '16': 'Aéronautique et astronautique', '18': 'Mathématiques', '20': 'Génie biologique',
    '21M': 'Musique', '21L': 'Littérature', '21H': 'Histoire', '21A': 'Anthropologie',
    '21W': 'Écriture', '22': 'Génie nucléaire', '24': 'Philosophie et linguistique',
    'CMS': 'Médias comparés', 'HST': 'Sciences de la santé', 'STS': 'Science, technologie et société',
    'ESD': 'Ingénierie des systèmes', 'MAS': 'Arts et sciences des médias',
}
TITLE = re.compile(r'^MIT\s*([0-9]+[A-Z]*|[A-Z]+)\.([0-9A-Z]+)')


def get(path, **params):
    url = f'{API}{path}?{urllib.parse.urlencode(params, doseq=True)}' if params else f'{API}{path}'
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'learning-recsys-catalog-builder/1.0'})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as error:  # network hiccups: retry with backoff
            if attempt == 3:
                raise
            print(f'  retry {url}: {error}', file=sys.stderr)
            time.sleep(2 ** attempt)


def clean(text, limit):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text or ''))
    text = re.split(r'View the complete course|License:', text)[0]
    text = re.sub(r'\s+', ' ', text).strip()
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + '…'


def level(number):
    """Heuristic from the MIT subject number.

    18.01 / 6.0001 / 8.02 -> intro; old two-digit numbers (5.60) are undergraduate;
    three-digit numbers starting with 4+ (16.412, 6.867) are graduate subjects.
    """
    digits = re.match(r'\d+', number)
    if not digits:
        return 'Intermédiaire'
    n = digits.group()
    if n[0] == '0':
        return 'Débutant'
    if len(n) <= 2 or n[0] in '123':
        return 'Intermédiaire'
    return 'Avancé'


def as_list(value):
    if isinstance(value, list):
        return value
    return [v.strip() for v in str(value or '').split(';') if v.strip()]


def lectures(files, limit):
    """One entry per lecture, keeping the lightest MP4 rendition of each."""
    best = {}
    for f in files:
        if not f['name'].lower().endswith('.mp4') or not f.get('length'):
            continue
        try:
            length = float(f['length'])
        except ValueError:
            continue
        if length < 60:
            continue
        key = re.sub(r'_\d+k(?=\.mp4$)', '', f['name'], flags=re.I)
        size = int(f.get('size') or 0)
        if key not in best or size < best[key][0]:
            best[key] = (size, f['name'], length, f.get('title') or '')
    return [best[k][1:] for k in sorted(best)][:limit]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--courses-per-dept', type=int, default=3)
    ap.add_argument('--lectures', type=int, default=6)
    args = ap.parse_args()

    docs = get('/advancedsearch.php', q='collection:mit_ocw AND mediatype:movies',
               **{'fl[]': ['identifier', 'title', 'downloads'], 'rows': 1000, 'output': 'json',
                  'sort[]': 'downloads desc'})['response']['docs']
    picked, per_dept = [], {}
    for d in docs:  # most downloaded first, a few per department
        m = TITLE.match(d.get('title', ''))
        if not m or m.group(1) not in DEPARTMENTS:
            continue
        if per_dept.get(m.group(1), 0) < args.courses_per_dept:
            per_dept[m.group(1)] = per_dept.get(m.group(1), 0) + 1
            picked.append((d['identifier'], m.group(1), m.group(2)))

    courses, resources = [], []
    for identifier, dept, number in picked:
        meta = get(f'/metadata/{identifier}')
        md = meta.get('metadata', {})
        items = lectures(meta.get('files', []), args.lectures)
        if not items:
            print(f'skip {identifier}: no usable MP4', file=sys.stderr)
            continue
        title = clean(md.get('title', identifier), 200)
        summary = clean(md.get('description', ''), 1200)
        course_id = f'mit-{identifier.lower()}'
        tags = [t[:80] for t in as_list(md.get('subject')) if t.lower() not in ('mit', 'ocw')][:20]
        courses.append({'id': course_id, 'title': title, 'description': summary,
                        'source': f'https://archive.org/details/{identifier}',
                        'license': md.get('licenseurl', '')})
        for i, (name, length, lec_title) in enumerate(items, 1):
            lec_title = clean(lec_title, 150) or f'Lecture {i}'
            resources.append({
                'id': f'{course_id}-{i:02d}',
                'title': clean(f'{lec_title} — {title}', 200),
                'description': clean(f'{lec_title}. {summary}', 1500),
                'topic': DEPARTMENTS[dept], 'level': level(number), 'kind': 'video',
                'duration': round(length, 1),
                'url': f'https://archive.org/download/{identifier}/{urllib.parse.quote(name)}',
                'tags': tags, 'course_id': course_id,
            })
        print(f'{identifier}: {len(items)} lectures', file=sys.stderr)
        time.sleep(0.3)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({'source': 'MIT OpenCourseWare via archive.org (collection mit_ocw)',
                               'courses': courses, 'resources': resources},
                              ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'wrote {OUT}: {len(courses)} courses, {len(resources)} resources', file=sys.stderr)


if __name__ == '__main__':
    main()
