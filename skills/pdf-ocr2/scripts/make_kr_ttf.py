#!/usr/bin/env python3
"""한글 OTF(CFF) 글꼴을 pdf_ocr.py 편집 레이어용 TTF로 바꾼다.

컨테이너에 한글 TTF가 없고 Noto Sans KR/CJK OTF만 있을 때 쓴다.
  python3 make_kr_ttf.py NotoSansKR-Medium.otf NotoSansKR-Medium.ttf
  python3 pdf_ocr.py 입력.pdf 출력.pdf --font NotoSansKR-Medium.ttf

CFF 곡선(3차)을 TrueType 곡선(2차)으로 근사 변환(cu2qu)하고
glyf/loca 테이블을 만든 뒤 post 표를 3.0(글리프 이름 없음)으로 줄인다.
.ttc(글꼴 모음)는 --index 로 몇 번째 글꼴인지 고른다.
"""
import argparse, sys
from fontTools.ttLib import TTFont, newTable
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen


def otf_to_ttf(src, dst, index=0, max_err=1.0):
    f = TTFont(src, fontNumber=index)
    if 'CFF ' not in f:
        if 'glyf' in f:
            f.save(dst); return dst
        sys.exit('CFF·glyf 표가 모두 없습니다: ' + src)
    order = f.getGlyphOrder()
    gs = f.getGlyphSet()
    glyf = newTable('glyf'); glyf.glyphOrder = order; glyf.glyphs = {}
    for name in order:
        pen = TTGlyphPen(gs)
        try:
            gs[name].draw(Cu2QuPen(pen, max_err, reverse_direction=True))
            glyf.glyphs[name] = pen.glyph()
        except Exception:
            glyf.glyphs[name] = TTGlyphPen(gs).glyph()   # 그릴 수 없는 글리프는 빈 글리프
    f['glyf'] = glyf
    f['loca'] = newTable('loca')
    del f['CFF ']
    if 'VORG' in f: del f['VORG']
    f['maxp'].tableVersion = 0x00010000
    for k in ('maxZones', 'maxTwilightPoints', 'maxStorage', 'maxFunctionDefs', 'maxInstructionDefs',
              'maxStackElements', 'maxSizeOfInstructions', 'maxComponentElements', 'maxPoints',
              'maxContours', 'maxCompositePoints', 'maxCompositeContours', 'maxComponentDepth'):
        setattr(f['maxp'], k, 0)
    f['maxp'].maxZones = 1
    f['head'].indexToLocFormat = 1; f['head'].glyphDataFormat = 0
    f['post'].formatType = 3.0
    f.sfntVersion = '\x00\x01\x00\x00'
    f.save(dst)
    return dst


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--index', type=int, default=0, help='.ttc 안 글꼴 번호')
    a = ap.parse_args()
    out = otf_to_ttf(a.src, a.dst, a.index)
    import pymupdf
    F = pymupdf.Font(fontfile=out)
    miss = [c for c in '가나다한글검색글자' if not F.has_glyph(ord(c))]
    print(out, '한글 확인:', '정상' if not miss else '빠진 글자 ' + ''.join(miss))
