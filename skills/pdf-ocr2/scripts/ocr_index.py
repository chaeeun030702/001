#!/usr/bin/env python3
"""OCR 결과 검색 색인(SQLite FTS5, trigram) — 분석 속도용.

색인 만들기 (OCR이 끝난 뒤 한 번):
  python3 ocr_index.py build 출력_OCR.pdf 색인.db [--orig 원본.pdf] [--pagemap 쪽표.json]
검색:
  python3 ocr_index.py search 색인.db 보험가입 대수선 [--new-only] [--exclude 관경고용,고용노동부] [--syn 동의어.json]

- 쪽마다 글자를 '원래 글자(vector)'와 'OCR로 새로 생긴 글자(ocr)'로 나눠 저장한다.
  --orig 를 주면 원본 PDF 글자와 비교해 나누고, 없으면 전부 ocr 로 저장한다.
- --new-only 는 OCR로 새로 검색되는 곳만 보여 준다('없음' 판정 재확인용).
- --pagemap 은 {"PDF쪽(1부터)": "인쇄 쪽 표기"} JSON. 결과에 인쇄 쪽을 함께 보인다.
- --syn 은 {"보험": ["부보","보험료","보험가입"]} 형태. 검색어마다 동의어를 함께 찾는다.
- --exclude 로 낱말만 겹치는 말(예: 관경고용테이프)이 든 결과를 뺀다.
- trigram 토크나이저라 3글자 미만 검색어는 LIKE로 찾는다(느리지만 정확).
"""
import argparse, json, re, sqlite3, sys
from collections import Counter
import pymupdf as fitz


def words(page):
    return [w[4] for w in page.get_text('words')]


def build(a):
    d = fitz.open(a.pdf); o = fitz.open(a.orig) if a.orig else None
    pm = json.load(open(a.pagemap, encoding='utf-8')) if a.pagemap else {}
    con = sqlite3.connect(a.db); con.execute('drop table if exists t'); con.execute('drop table if exists meta')
    con.execute("create virtual table t using fts5(pno unindexed, label unindexed, kind unindexed, body, tokenize='trigram')")
    con.execute('create table meta(k text primary key, v text)')
    n_new = 0
    for i, p in enumerate(d):
        allw = words(p)
        if o is not None and i < len(o):
            base = Counter(words(o[i])); vec = []; new = []
            for w in allw:
                if base[w] > 0: base[w] -= 1; vec.append(w)
                else: new.append(w)
        else:
            vec, new = [], allw
        lab = pm.get(str(i + 1), '')
        con.execute('insert into t values(?,?,?,?)', (i + 1, lab, 'vector', ' '.join(vec)))
        con.execute('insert into t values(?,?,?,?)', (i + 1, lab, 'ocr', ' '.join(new)))
        n_new += sum(len(w) for w in new)
    con.execute('insert into meta values(?,?)', ('source', a.pdf)); con.commit()
    print(f'색인 완료: {a.db} · {len(d)}쪽 · OCR로 새로 생긴 글자 {n_new:,}자')


def search(a):
    con = sqlite3.connect(a.db)
    syn = json.load(open(a.syn, encoding='utf-8')) if a.syn else {}
    exc = [x for x in (a.exclude or '').split(',') if x]
    for q in a.terms:
        terms = [q] + syn.get(q, [])
        hits = {}
        for t in terms:
            if len(t) >= 3:
                rows = con.execute('select pno,label,kind,body from t where body match ?', ('"' + t.replace('"', '') + '"',)).fetchall()
            else:
                rows = con.execute('select pno,label,kind,body from t where body like ?', ('%' + t + '%',)).fetchall()
            for pno, lab, kind, body in rows:
                if a.new_only and kind != 'ocr': continue
                for m in re.finditer(re.escape(t), body):
                    snip = body[max(0, m.start() - 25):m.end() + 25]
                    if any(e in body[max(0, m.start() - 10):m.end() + 10] for e in exc): continue
                    hits.setdefault((int(pno), lab), []).append((kind, t, snip))
        print(f'■ {q} ({", ".join(terms)}) — {len(hits)}쪽')
        for (pno, lab), hs in sorted(hits.items()):
            k = '그림OCR' if any(h[0] == 'ocr' for h in hs) else '본문'
            print(f'  PDF {pno}{" (" + lab + ")" if lab else ""} [{k}] … {hs[0][2]} …' + (f' 외 {len(hs) - 1}곳' if len(hs) > 1 else ''))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    b = sp.add_parser('build'); b.add_argument('pdf'); b.add_argument('db'); b.add_argument('--orig'); b.add_argument('--pagemap')
    s = sp.add_parser('search'); s.add_argument('db'); s.add_argument('terms', nargs='+')
    s.add_argument('--new-only', action='store_true'); s.add_argument('--exclude'); s.add_argument('--syn')
    a = ap.parse_args()
    build(a) if a.cmd == 'build' else search(a)
