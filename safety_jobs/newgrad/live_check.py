"""사람인 공고가 아직 접수 중인지 확인한다. 닫힌 공고는 실제 마감일을 deadline에 적어 prune.py가 지우게 한다.
접수 중이면 <title>에 (D-n)·(오늘 마감)·(채용시 마감)·(상시 채용) 중 하나가 붙고, 닫히면 붙지 않는다.
  python3 safety_jobs/newgrad/live_check.py   # prune.py 앞에 실행
"""
import json, os, re, subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(HERE, 'postings.json')
OPEN = re.compile(r'\((?:D-\d+|오늘\s*마감|내일\s*마감|채용시\s*마감|상시\s*채용)\)\s*-\s*사람인')


def check(p):
    m = re.search(r'rec_idx=(\d+)', p['url'])
    if 'saramin' not in p['url'] or not m:
        return p, None, None
    s = subprocess.run(['curl', '-s', '-m', '20', '-A', 'Mozilla/5.0', f'https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={m[1]}'],
                       capture_output=True, text=True, errors='ignore').stdout
    t, d = re.search(r'<title>([^<]*)', s), re.search(r'마감일:(\d{4}-\d\d-\d\d)', s)
    if not t or '사람인' not in t[1]:
        return p, None, None          # 못 읽음 → 판단하지 않는다
    return p, bool(OPEN.search(t[1])), d[1] if d else None


if __name__ == '__main__':
    d = json.load(open(F))
    with ThreadPoolExecutor(6) as ex:
        R = list(ex.map(check, d['postings']))
    closed = [(p, e) for p, o, e in R if o is False and e]
    for p, e in closed:
        print('닫힘', e, p['company'], '|', p['title'][:40], '| 저장된 마감:', p['deadline'])
        p['deadline'] = e
    json.dump(d, open(F, 'w'), ensure_ascii=False, indent=1)
    print(f"확인 {sum(o is not None for _, o, _ in R)}건 · 닫힘 {len(closed)}건 · 확인 못 함 {sum(o is None for _, o, _ in R)}건(사람인 아님·접속 실패)")
