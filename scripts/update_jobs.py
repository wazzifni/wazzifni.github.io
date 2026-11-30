#!/usr/bin/env python3
"""Refresh jobs.json for wazzafni from Sudanese job boards. Stdlib only."""
import html, json, re, sys, urllib.request
from datetime import date

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'}

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8', errors='ignore')

def clean(x):
    return html.unescape(re.sub(r'<[^>]+>', '', x)).strip()

def scrape_sudanjob():
    s = fetch('https://www.sudanjob.net/')
    pat = re.compile(
        r'<a\s+class="a_homelist"\s+href="jobview\.php\?id=(\d+)&s=">(.*?)</a>'
        r'.*?<font class="sudanjob_orang_color">(.*?)</font>'
        r'.*?Location:&nbsp;(.*?)<br>'
        r'.*?Closing date:&nbsp;\s*(\d{2} \w{3} \d{4})', re.S)
    out = []
    for jid, title, org, loc, close in pat.findall(s):
        out.append(dict(title=clean(title), org=clean(org), location=clean(loc),
                        closing=close.strip(),
                        url=f'https://www.sudanjob.net/jobview.php?id={jid}',
                        source='sudanjob.net'))
    return out

def scrape_sudancareer():
    s = fetch('https://www.sudancareer.com/')
    posts = re.findall(r'<h2[^>]*class="[^"]*entry-title[^"]*"[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', s, re.S)
    out = []
    for url, title in posts:
        t = clean(title)
        org = ''; loc = ''; name = t
        if ' – ' in t:
            name, org = t.rsplit(' – ', 1)
        m = re.search(r'\(([^)]+)\)\s*$', name)
        if m:
            loc = m.group(1); name = name[:m.start()].strip()
        # closing date from the post excerpt on the homepage, when shown
        out.append(dict(title=name.strip(), org=org.strip(), location=loc.strip(),
                        closing='', url=url, source='sudancareer.com'))
    # try to fill closing dates from homepage excerpts
    for block in re.findall(r'<article.*?</article>', s, re.S):
        bm = re.search(r'href="([^"]+)"[^>]*>\s*<', block)
        dm = re.search(r'(?:Closing Date|Apply Before|Deadline)\s*:?\s*(\d{1,2}\s+\w+\s+\d{4})', clean(block))
        if bm and dm:
            for j in out:
                if j['url'] == bm.group(1) and not j['closing']:
                    j['closing'] = dm.group(1).strip()
    return out

MONTHS = {m: i + 1 for i, m in enumerate(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])}

def norm(x):
    return re.sub(r'[^a-z0-9]+', ' ', x.lower()).strip()

def orgkey(o):
    o = norm(o)
    o = o.replace('action against hunger spain', 'action against hunger')
    o = o.replace('medecins sans frontieres holland', 'msf holland')
    return o[:25]

REGIONS = [
    ('الخرطوم', ['khartoum', 'national office']),
    ('بورتسودان', ['port sudan', 'portsudan', 'red sea']),
    ('النيل الأبيض', ['white nile', 'kosti', 'umrimta', 'aljabalain']),
    ('كردفان', ['kordofan', 'el obeid', 'el- obyed', 'elobeid', 'el-obeid', 'muglad', 'kadugli', 'abujubeiha', 'lerri']),
    ('القضارف', ['gedarif', 'gedaref']),
    ('كسلا', ['kassala']),
    ('دارفور', ['tawila', 'nyala', 'geneina', 'darfur']),
    ('النيل الأزرق', ['ad damazin', 'blue nile']),
]

def main():
    today = date.today()
    jobs = []
    errors = []
    for name, fn in [('sudanjob', scrape_sudanjob), ('sudancareer', scrape_sudancareer)]:
        try:
            got = fn()
            print(f'{name}: {len(got)} listings', file=sys.stderr)
            jobs.extend(got)
        except Exception as e:
            print(f'{name} FAILED: {e}', file=sys.stderr)
            errors.append(name)
    if not jobs:
        sys.exit('no listings scraped; keeping existing jobs.json')

    jobs.sort(key=lambda j: 0 if j['source'] == 'sudanjob.net' else 1)
    seen = {}
    out = []
    for j in jobs:
        key = (norm(j['title'])[:45], orgkey(j['org']))
        if key in seen:
            e = seen[key]
            if not e['closing'] and j['closing']:
                e['closing'] = j['closing']
            continue
        seen[key] = j
        out.append(j)

    kept = []
    for j in out:
        j['closing'] = j['closing'].strip()
        iso = ''
        if j['closing']:
            m = re.match(r'(\d{1,2})\s+(\w{3})\w*\s+(\d{4})', j['closing'])
            if m:
                d, mo, y = m.groups()
                if mo in MONTHS:
                    dd = date(int(y), MONTHS[mo], int(d))
                    if dd < today:
                        continue
                    iso = dd.isoformat()
        L = j['location'].lower()
        tags = [r for r, keys in REGIONS if any(k in L for k in keys)]
        kept.append({'title': j['title'], 'org': j['org'], 'location': j['location'],
                     'closing': iso, 'url': j['url'], 'source': j['source'],
                     'regions': tags or ['مناطق أخرى']})

    kept.sort(key=lambda j: (j['closing'] == '', j['closing'] or '9999', j['org'], j['title']))
    with open('jobs.json', 'w', encoding='utf-8') as f:
        json.dump({'generated': today.isoformat(), 'jobs': kept}, f, ensure_ascii=False, indent=1)
    print(f'wrote jobs.json: {len(kept)} open jobs', file=sys.stderr)
    if errors:
        sys.exit(2)

if __name__ == '__main__':
    main()
