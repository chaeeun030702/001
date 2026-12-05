#!/usr/bin/env python3
"""pdf_ocr.py 결과 검증.

  python3 verify_ocr.py 원본.pdf 출력.pdf [--words 낱말1,낱말2] [--sample 3,60,150] [--png 폴더]

확인 항목
 1) 쪽 수·쪽 크기가 원본과 같은지
 2) 편집 레이어(OCG) 2개가 있고 기본 꺼짐인지, Acrobat 레이어 패널(Order)에 나오는지
 3) 레이어를 끈 렌더링이 원본과 픽셀까지 같은지(표본 쪽)
 4) 레이어를 켜면 실제로 화면이 바뀌는지(표본 쪽) — 켠 이미지를 저장해 눈으로 위치 확인
 5) 그림 속 낱말이 검색되는지

주의: PyMuPDF에서 레이어를 켜 보려면 doc.set_layer_ui_config(번호, 0)을 쓴다.
doc.set_layer(-1, on=[...])는 렌더링에 반영되지 않아 '레이어가 안 들어갔다'고 잘못 판단하게 된다.
"""
import argparse, os, re
import numpy as np
import pymupdf as fitz


def px(page, dpi=60):
    p = page.get_pixmap(dpi=dpi)
    return p, np.frombuffer(p.samples, np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--words', default='')
    ap.add_argument('--sample', default='')
    ap.add_argument('--png', default='')
    a = ap.parse_args()
    s, o = fitz.open(a.src), fitz.open(a.out)
    ok = True

    print(f'[1] 쪽 수 {len(s)} / {len(o)}', '일치' if len(s) == len(o) else '불일치')
    bad = [i + 1 for i in range(min(len(s), len(o))) if s[i].rect != o[i].rect]
    print('    쪽 크기 다른 쪽:', bad or '없음'); ok &= not bad and len(s) == len(o)

    ocg = o.get_ocgs()
    names = [v['name'] for v in ocg.values()]
    print('[2] 레이어:', names, '기본 상태:', ['켜짐' if v['on'] else '꺼짐' for v in ocg.values()])
    ui = o.layer_ui_configs()
    print('    레이어 패널 표시:', [u['text'] for u in ui])
    ok &= len(ocg) == 2 and not any(v['on'] for v in ocg.values())

    def has_oc(i):
        return b'/OC ' in b''.join(o.xref_stream(c) or b'' for c in o[i].get_contents())
    edit_pages = [i for i in range(len(o)) if has_oc(i)]
    print(f'    편집층 들어간 쪽: {len(edit_pages)}/{len(o)}')

    if a.sample:
        idx = [int(x) - 1 for x in a.sample.split(',')]
    else:
        idx = edit_pages[:1] + edit_pages[len(edit_pages) // 2:len(edit_pages) // 2 + 1] + edit_pages[-1:]
    off = {}
    for i in idx:
        _, A = px(s[i]); _, B = px(o[i]); off[i] = B
        d = (A != B).mean()
        print(f'[3] p.{i+1} 레이어 끔 vs 원본 픽셀 차이 {d:.4%}'); ok &= d == 0
    for n in range(len(ui)):
        o.set_layer_ui_config(n, 0)          # 0 = 켬
    for i in idx:
        P, C = px(o[i]); d = (off[i] != C).mean()
        print(f'[4] p.{i+1} 레이어 켬 화면 변화 {d:.4%}', '(편집층 작동)' if d > 0 else '(변화 없음: 이 쪽은 편집층 없음 또는 오류)')
        if a.png:
            os.makedirs(a.png, exist_ok=True); P.save(os.path.join(a.png, f'layers_on_p{i+1}.png'))

    for w in [x for x in a.words.split(',') if x]:
        hits = [i + 1 for i in range(len(o)) if o[i].search_for(w)]
        print(f'[5] "{w}" 검색 {len(hits)}쪽', hits[:10])
    print('결과:', '통과' if ok else '확인 필요')


if __name__ == '__main__':
    main()
