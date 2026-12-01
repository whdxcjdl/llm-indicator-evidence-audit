"""Compare the archived clause texts of two statutes with the official pages.

What it checks: for every clause in the released corpus file, is the clause text a contiguous
substring of the text of the official page, after (1) NFKC normalisation (unifies full-width and
half-width characters and punctuation) and (2) removing all whitespace?
It does NOT check that the archive contains every sentence of the page (the page has headings,
navigation, and footers), only that nothing in the archive differs from the page.

Run on a machine with internet access, from the repository root:
    python code/compare_statutes_with_official.py
Output goes to statute_check/: statute_compare_log.csv, statute_compare_summary.md, page_<name>.html
"""
import csv, datetime, hashlib, json, os, re, unicodedata
import urllib.request
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, 'data_public', 'sources_public')
OUT = os.path.join(ROOT, 'statute_check')
os.makedirs(OUT, exist_ok=True)
LAWS = ['中华人民共和国安全生产法', '中华人民共和国核安全法']


class Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.buf = []; self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def norm(s):
    s = unicodedata.normalize('NFKC', s)
    return re.sub(r'\s+', '', s)


rows, md = [], ['# 官方页面逐字比对记录', '', '运行时间：%s' % datetime.datetime.now().isoformat(timespec='seconds'), '']
for name in LAWS:
    d = json.load(open(os.path.join(SRC, name + '.json'), encoding='utf8'))
    url = d['url']
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        status, content = resp.status, resp.read()
    try:
        text = content.decode('utf-8')
    except UnicodeDecodeError:
        text = content.decode('gb18030', errors='replace')
    open(os.path.join(OUT, 'page_%s.html' % name), 'w', encoding='utf8').write(text)
    p = Text(); p.feed(text)
    page = norm(''.join(p.buf))
    found = 0
    for c in d['clauses']:
        ok = norm(c['text']) in page
        found += ok
        rows.append([name, c['no'], int(ok)])
    sha = hashlib.sha256(content).hexdigest()
    md += ['## %s' % name, '- URL：%s' % url, '- HTTP 状态：%s' % status,
           '- 页面 SHA-256：%s' % sha, '- 条款逐字命中：%d / %d' % (found, len(d['clauses'])), '']
    print(name, status, found, '/', len(d['clauses']))
with open(os.path.join(OUT, 'statute_compare_log.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['law', 'clause_no', 'verbatim_in_official_page']); w.writerows(rows)
open(os.path.join(OUT, 'statute_compare_summary.md'), 'w', encoding='utf8').write('\n'.join(md))
