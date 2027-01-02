"""Claude 직접 조사용 후보 모으기 (ChatGPT를 쓰지 않는다).

안전 채용 게시판(아이세이프티·햄스터세이프티), 사람인(대기업·중견·상장·외국계·공공 필터), 인크루트 목록을 훑어
전에 보지 않은 공고만 보여 준다. 공고 번호로만 비교하고 회사 이름으로는 거르지 않는다.
  python3 safety_jobs/newgrad/scan.py            # 새 후보 출력
  python3 safety_jobs/newgrad/scan.py --mark     # 출력한 후보를 본 것으로 기록 (검토를 끝낸 뒤)
여기서 나온 제목은 후보일 뿐이다. 요건·마감은 원문을 열어 확인한 뒤 postings.json이나 excluded.json에 적는다.
"""
import html, json, os, re, subprocess, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SEEN = os.path.join(HERE, 'seen.json')
LAST = os.path.join(HERE, 'out', 'scan_last.json')
SAFE = re.compile(r'안전|EHS|ESH|HSE|SHE\b|Safety', re.I)
DROP = re.compile(r'감시단|유도원|신호수|안전시설물|전기안전관리|간호')
TYPES = ['', 'scale001', 'scale003', 'kospi', 'kosdaq', 'foreign', 'public']
KWS = ['안전관리자', '안전보건', 'EHS', '산업안전기사', '환경안전']


def get(u, enc='utf-8'):
    return subprocess.run(['curl', '-sL', '-m', '20', '-A', 'Mozilla/5.0', u], capture_output=True).stdout.decode(enc, 'ignore')


def text(x):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()


def links(s, pat):
    o = {}
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', s, re.S):
        h, t = html.unescape(m[1]).split('#')[0], text(m[2])
        if re.search(pat, h) and len(t) > 6:
            o.setdefault(h, t)
    return o


def isafety(p):
    return 'isafety', {'i' + re.search(r'/job/(\d+)', h)[1]: (t, re.sub(r'\?.*', '', h)) for h, t in links(get(f'https://isafety.co.kr/job?page={p}'), r'/job/\d+').items()}


def hamster(p):
    u = 'https://hamstersafety.co.kr/' + (f'page/{p}/' if p > 1 else '')
    return 'hamster', {'h' + re.search(r'jobs-sh-(\d+)', h)[1]: (t, h) for h, t in links(get(u), r'/jobs-sh-\d+').items()}


def saramin(a):
    q, ty = a
    s = get(f'https://www.saramin.co.kr/zf_user/search/recruit?recruitPageCount=40&recruitSort=reg_dt&company_type={ty}&searchword=' + urllib.parse.quote(q))
    o = {}
    for b in s.split('<div class="item_recruit"')[1:]:
        g = lambda p: (re.search(p, b, re.S) or [None, ''])[1]
        i = g(r'value="(\d+)"')
        if i:
            o['s' + i] = (' | '.join([text(g(r'class="corp_name">(.*?)</strong>')), html.unescape(g(r'class="job_tit">.*?title="([^"]*)"')),
                                      g(r'<span class="date">([^<]*)'), text(g(r'class="job_condition">(.*?)</div>'))]),
                          f'https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={i}')
    return 'saramin', o


def incruit(q):
    s = get('https://job.incruit.com/jobdb_list/searchjob.asp?kw=' + urllib.parse.quote(q.encode('cp949')), 'cp949')
    return 'incruit', {'c' + re.search(r'job=(\d+)', h)[1]: (t, h) for h, t in links(s, r'jobpost\.asp\?job=\d+').items()}


if __name__ == '__main__':
    seen = set(json.load(open(SEEN))) if os.path.exists(SEEN) else set()
    if '--mark' in sys.argv:
        seen |= set(json.load(open(LAST)))
        json.dump(sorted(seen), open(SEEN, 'w'), indent=0)
        sys.exit(f'본 공고 {len(seen)}건으로 기록')
    known = ''.join(open(os.path.join(HERE, f)).read() for f in ('postings.json', 'excluded.json', 'user_excluded.json'))
    jobs = [(isafety, p) for p in range(1, 5)] + [(hamster, p) for p in range(1, 5)] + [(saramin, (q, t)) for q in KWS for t in TYPES] \
        + [(saramin, (q, '')) for q in ('삼성물산 안전', '안전관리자 신입', '안전 인턴', '신입 공채 안전')] + [(incruit, q) for q in ('안전관리자', '안전보건', 'EHS')]
    got, n = {}, {}
    with ThreadPoolExecutor(8) as ex:
        for src, o in ex.map(lambda j: j[0](j[1]), jobs):
            n.setdefault(src, set()).update(o)
            got.update(o)
    print('읽은 공고:', ' · '.join(f'{k} {len(v)}건' + (' ← 0건이면 사이트 구조·접속 확인' if not v else '') for k, v in n.items()))
    new = {k: v for k, v in got.items() if k not in seen and not (k[0] in 'sc' and k[1:] in known)}
    os.makedirs(os.path.dirname(LAST), exist_ok=True)
    json.dump(sorted(new), open(LAST, 'w'))
    c = 0
    for k, (t, u) in sorted(new.items()):
        if DROP.search(t) or not (SAFE.search(t) or '신입 공채' in t or '부문' in t) :
            continue
        if re.search(r'경력\.\)|경력 ?\d', t) and not re.search(r'신입|삼성물산', t):
            continue
        c += 1
        print(k, '|', t[:150], '|', u if k[0] in 'ih' else '')
    print(f'새 공고 {len(new)}건 중 확인할 후보 {c}건')
