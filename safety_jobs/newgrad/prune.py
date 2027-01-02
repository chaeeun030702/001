"""마감된 공고 삭제 (12/13 사용자 요청: "마감된 채용 공고는 삭제해줘. 앞으로 계속").

postings.json에서 접수 마감일(deadline, YYYY-MM-DD)이 오늘보다 앞선 공고를 지우고,
다시 수집되지 않도록 excluded.json에 '마감으로 삭제' 사유로 남긴다.
'채용 시 마감'처럼 날짜가 없는 공고는 그대로 둔다.

사용: python3 prune.py [YYYY-MM-DD]   (날짜를 빼면 오늘)
"""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    today = datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.date.today()
    pp = os.path.join(HERE, 'postings.json')
    d = json.load(open(pp))
    keep, gone = [], []
    for p in d['postings']:
        try:
            closed = datetime.date.fromisoformat(p['deadline']) < today
        except (ValueError, TypeError):
            closed = False
        (gone if closed else keep).append(p)
    if gone:
        d['postings'] = keep
        json.dump(d, open(pp, 'w'), ensure_ascii=False, indent=1)
        ep = os.path.join(HERE, 'excluded.json')
        e = json.load(open(ep))
        e['items'].append({'reason': f'{today.isoformat()} 마감으로 삭제',
                           'items': [f"{p['company']} · {p['title']} · {p['deadline']} 마감 · {p['url']}" for p in gone]})
        json.dump(e, open(ep, 'w'), ensure_ascii=False, indent=2)
    print(f'prune {today}: 삭제 {len(gone)}건 · 남음 {len(keep)}건')
    for p in gone:
        print('  -', p['deadline'], p['company'], '|', p['title'])


if __name__ == '__main__':
    main()
