#!/usr/bin/env python3
"""pdf-ocr2: PDF 그림 속 글자 OCR(검색층 + 편집 레이어, 기본 꺼짐) — 1판 품질 + 캐시판.

사용: python3 pdf_ocr2.py 입력.pdf 출력.pdf [--cache 폴더] [--pages 1,5-7] [--jobs N] [--dpi 300]
                         [--passes g11,m6,l11,l6,w11,r11,h11] [--fast] [--no-base] [--layers-on] [--font 경로.ttf]

처리 방식(full-v4)
  기본 OCR: ocrmypdf --redo-ocr (전 쪽)
  그림 OCR: 그림마다 300dpi로 전처리를 바꿔 6~7번 읽는다. 글자 없는 그림도 거르지 않는다.
            g11 흑백·대비 · m6 가장 어두운 색 채널 · l11/l6 주변 밝기 기준 흑백 · w11 진한 색 안 흰 글자(해당 그림만)
            r11 표·상자 테두리 선을 지운 그림 · h11 절반 크기로 줄인 그림(큰 글자용)
  편집 레이어: 모든 패스의 글줄을 합쳐 만든다(g11 우선, 나머지는 신뢰도 70 이상, 겹치면 버리되 더 온전한 줄이면 바꿈)
  회전 그림: 200px 넘는 그림은 모두 OSD로 방향 감지. 돌아간 그림은 바로 읽은 결과와 돌려 읽은 결과를 함께 씀

판이 바뀐 이유 (근거: references/속도_벤치마크.md)
  full-v2 → v3: 흑백 대비 늘림이 옅은 색 상자 안 글자를 지웠다. 전처리를 여러 가지로 늘렸다.
  full-v3 → v4: ① 테두리로 둘러싸인 글자(상자 라벨, 표 머리칸)를 Tesseract의 영역 나누기가 건너뛰었다 → r11
                ② 글자가 크게 들어간 그림(글자 높이 약 35px 이상)에서 psm 11이 글자를 놓쳤다 → h11
                ③ 편집 레이어를 g11 한 패스로만 만들어, 검색은 되는데 화면에서는 안 읽힌 것처럼 보였다 → 글줄 합치기
                시험 PDF 3종(정답 171낱말): 검색층 160 → 171, 편집층 119 → 145

1판 대비 추가한 것
  1) 그림 결과 캐시(--cache): 같은 그림(머리말·로고·반복 도식, 다시 돌리는 문서)은 한 번만 OCR.
     캐시 열쇠 = 렌더링 픽셀 + 크기 + dpi + 처리 방식 판번호 + 패스 목록 + Tesseract 버전 + 언어.
     이 중 하나라도 바뀌면 캐시를 쓰지 않고 새로 읽는다(설정이 다른 결과가 섞이지 않음).
  2) Tesseract 내부 스레드 끔(OMP_THREAD_LIMIT=1) — 프로세스 병렬과 충돌 방지
  3) 진행 로그에 그림·캐시·패스·OSD 통계
"""
import argparse, csv, hashlib, io, json, os, re, subprocess, sys, tempfile, shutil, time
os.environ.setdefault('OMP_THREAD_LIMIT', '1')
import pymupdf as fitz, numpy as np
from PIL import Image, ImageOps
from multiprocessing import Pool

ENV = dict(os.environ, OMP_THREAD_LIMIT='1')
LANG = 'kor+eng'
METHOD = 'full-v4'          # 처리 방식이 바뀌면 이 값을 올린다 → 예전 캐시 자동 무효
PASSES_DEFAULT = ['g11', 'm6', 'l11', 'l6', 'w11', 'r11', 'h11']   # 정밀(기본). w11은 진한 색 영역이 있는 그림에서만 돈다
PASSES_FAST = ['g11', 'l11', 'h11']           # 빠름(--fast)
PASS_ALIAS = {'11': 'g11', '6': 'g6', 'inv': 'i11'}   # 예전 이름
PASS_OK = {'g11', 'g6', 'i11', 'c11', 'c6', 'm11', 'm6', 'l11', 'l6', 'w11', 'w6', 'r11', 'r6', 'h11', 'h6'}
PASS_SCALE = {'h': 2}   # 줄여서 읽는 전처리: 결과 좌표에 곱할 배수
OPT = {}


def find_font():
    for f in ['/root/.fonts/NanumGothicPDF-Regular.ttf', '/usr/share/fonts/truetype/nanum/NanumGothic.ttf']:
        if os.path.exists(f): return f
    out = subprocess.run(['fc-list', ':lang=ko', 'file'], capture_output=True, text=True).stdout.split()
    tt = [x.rstrip(':') for x in out if x.rstrip(':').lower().endswith('.ttf')]
    if not tt: sys.exit('한글 TTF 글꼴이 없습니다. make_kr_ttf.py로 만든 뒤 --font 로 지정하세요.')
    return tt[0]


def tess_version():
    out = subprocess.run(['tesseract', '--version'], capture_output=True, text=True)
    return (out.stdout or out.stderr).split('\n')[0].strip()


def tess(img, psm, conf):
    fd, fn = tempfile.mkstemp(suffix='.png'); os.close(fd); img.save(fn)
    out = subprocess.run(['tesseract', fn, 'stdout', '-l', LANG, '--psm', str(psm), 'tsv'],
                         capture_output=True, text=True, env=ENV).stdout
    os.remove(fn)
    rows = []
    for r in csv.DictReader(io.StringIO(out), delimiter='\t', quoting=csv.QUOTE_NONE):
        if r['level'] == '5' and r['text'].strip() and float(r['conf']) >= conf:
            rows.append([int(r['left']), int(r['top']), int(r['width']), int(r['height']), r['text'].strip(),
                         (r['block_num'], r['par_num'], r['line_num']), float(r['conf'])])
    return rows


def osd_rot(img):
    sm = img.copy(); sm.thumbnail((1600, 1600))
    fd, fn = tempfile.mkstemp(suffix='.png'); os.close(fd); sm.save(fn)
    out = subprocess.run(['tesseract', fn, 'stdout', '--psm', '0'], capture_output=True, text=True, env=ENV).stdout
    os.remove(fn)
    m = re.search(r'Rotate: (\d+)', out); c = re.search(r'Orientation confidence: ([\d.]+)', out)
    if m and c and float(c.group(1)) >= 2: return int(m.group(1))
    return 0


def merge(ws):
    """OCR이 '절'+'탄'+'기'처럼 쪼갠 글자를 한 낱말로 붙인 후보를 추가."""
    out = []
    for a in sorted(ws, key=lambda a: a[0]):
        for m in out:
            H = max(m[3], a[3])
            if abs((a[1] + a[3] / 2) - (m[1] + m[3] / 2)) < 0.45 * H and -1.5 * H <= a[0] - (m[0] + m[2]) < 0.7 * H:
                m[4] += a[4]; b = max(m[1] + m[3], a[1] + a[3]); m[1] = min(m[1], a[1]); m[3] = b - m[1]
                m[2] = max(m[0] + m[2], a[0] + a[2]) - m[0]; m[6] += 1; break
        else: out.append(a[:5] + [None, 1])
    return [m[:5] for m in out if m[6] > 1]


def regions(page):
    out = []
    for i in page.get_image_info():
        R = fitz.Rect(i['bbox']) & page.rect
        if R.get_area() <= 2000: continue
        if any(abs(R.x0 - q.x0) < 1 and abs(R.y0 - q.y0) < 1 and abs(R.x1 - q.x1) < 1 and abs(R.y1 - q.y1) < 1 for q in out):
            continue
        out.append(R)
    return out


def edit_lines(ws, A, Z):
    lines = {}
    for x in ws: lines.setdefault(x[5], []).append(x)
    res = []
    for _, L in lines.items():
        L = [x for x in L if x[4]]; L.sort(key=lambda x: x[0])
        if not L: continue
        grp = []; brk = True   # 기호만 있는 조각(화살표·테두리 찌꺼기)은 버리고 그 자리에서 글줄을 끊는다
        for x in L:
            if not re.search(r'[가-힣A-Za-z0-9]', x[4]): brk = True; continue
            if brk or not grp or x[0] - (grp[-1][-1][0] + grp[-1][-1][2]) > 1.2 * x[3]: grp.append([x])
            else: grp[-1].append(x)
            brk = False
        for gg in grp:
            x0 = min(a[0] for a in gg); y0 = min(a[1] for a in gg); x1 = max(a[0] + a[2] for a in gg); y1 = max(a[1] + a[3] for a in gg)
            txt = gg[0][4]
            for p, q in zip(gg, gg[1:]): txt += ('' if q[0] - (p[0] + p[2]) < 0.35 * q[3] else ' ') + q[4]
            if (y1 - y0) / Z < 3 or (y1 - y0) / Z > 40: continue
            pad = 3
            ring = np.concatenate([A[max(y0 - pad, 0):y0, x0:x1].reshape(-1, 3), A[y1:y1 + pad, x0:x1].reshape(-1, 3),
                                   A[y0:y1, max(x0 - pad, 0):x0].reshape(-1, 3), A[y0:y1, x1:x1 + pad].reshape(-1, 3)])
            inner = A[y0:y1, x0:x1].reshape(-1, 3)
            if len(ring) == 0 or len(inner) == 0 or np.std(ring, 0).mean() > 40: continue
            bg = np.median(ring, 0); d = np.abs(inner - bg).sum(1); fg = inner[d >= np.percentile(d, 85)].mean(0)
            res.append(((x0, y0, x1, y1), txt, tuple(float(v) for v in bg / 255), tuple(float(v) for v in fg / 255)))
    return res


def local_bin(gray, win):
    """주변 밝기 기준 흑백: 둘레 win px 평균보다 12 이상 어두우면 글자. 옅은 색 상자·그러데이션 바탕에서 글자만 남긴다."""
    from PIL import ImageFilter
    a = np.asarray(gray, dtype=np.float32); m = np.asarray(gray.filter(ImageFilter.BoxBlur(win // 2)), dtype=np.float32)
    return Image.fromarray(np.where(a < m - 12, 0, 255).astype(np.uint8))


def _runs(b, n):
    """가로로 n px 이상 이어진 어두운 픽셀(True) 자리."""
    h, w = b.shape; idx = np.arange(w)[None, :].repeat(h, 0)
    left = np.maximum.accumulate(np.where(~b, idx, -1), 1)
    right = np.minimum.accumulate(np.where(~b, idx, w)[:, ::-1], 1)[:, ::-1]
    return b & ((right - left - 1) >= n)


def no_lines(g0, Z):
    """표 테두리·상자 테두리·화살표 몸통처럼 길게 이어진 선(18pt = 약 6.4mm 이상)을 지운 흑백 그림.
    Tesseract는 글자를 찾기 전에 연결된 덩어리로 영역을 나누는데, 글자를 둘러싼 테두리가 있으면
    상자 전체를 그림·표로 보고 안의 글자를 건너뛴다(psm 11에서 두드러짐). 선만 지우면 글자가 남는다."""
    from PIL import ImageFilter
    b = np.asarray(g0) < 140; n = max(20, int(round(Z * 18)))
    m = _runs(b, n) | _runs(b.T, n).T
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    return Image.fromarray(np.where(b & ~m, 0, 255).astype(np.uint8))


def light_text(rgb, Z):
    """진한 색·어두운 영역 안의 밝은 글자(색 막대 안 흰 글자, 어두운 띠 안 글자)만 검게 그린 그림. 해당 없으면 None.
    ① 진한 색 영역이 그림의 6% 미만이면 건너뜀(표·스캔·범례에서 헛글자를 만들지 않게)
    ② 흰색에 가까운 픽셀 중 그림 가장자리의 바탕과 이어진 것은 지움
    ③ 약 2.6pt보다 굵은 흰 덩어리(표의 흰 칸 등)는 열림 연산으로 뺌(1/3 크기에서 계산해 빠르게)"""
    from PIL import ImageDraw, ImageFilter
    A = np.asarray(rgb).astype(np.int16); mn = A.min(axis=2)
    if (mn < 150).mean() < 0.06: return None
    m = Image.fromarray(np.where(mn > 200, 255, 0).astype(np.uint8))
    pad = Image.new('L', (m.width + 2, m.height + 2), 255); pad.paste(m, (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128)
    cand = Image.fromarray(np.where(np.asarray(pad)[1:-1, 1:-1] == 255, 255, 0).astype(np.uint8))
    sm = cand.resize((max(1, cand.width // 3), max(1, cand.height // 3)), Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    k = max(3, int(round(Z * 2.6 / 3)) | 1)
    opened = sm.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k)).resize(cand.size, Image.NEAREST)
    keep = (np.asarray(cand) == 255) & (np.asarray(opened) == 0)
    if keep.mean() < 0.0005: return None
    return Image.fromarray(np.where(keep, 0, 255).astype(np.uint8))


def ocr_region(im, Z):
    """그림 한 장 OCR(전처리 여러 가지 × psm + OSD). 좌표는 그림 픽셀 기준.
    전처리: g 흑백·대비 / i 그 반전 / c 원래 색 / m 가장 어두운 색 채널(옅은 색 바탕과 글자를 떼어 놓음) / l 주변 밝기 기준 흑백
            w 진한 색 영역 안의 밝은 글자만(해당 그림에서만, 신뢰도 70 이상만 씀)"""
    rgb = im.convert('RGB'); L = rgb.convert('L')
    g0 = ImageOps.autocontrast(L); A = np.asarray(rgb).astype(int)
    win = max(15, int(round(Z * 72 * 41 / 300)) | 1)   # 300dpi에서 41px(약 3.5mm)
    st = {'passes': 0, 'osd': 0}
    W0, H0 = g0.size
    base = {'g': lambda: g0, 'i': lambda: ImageOps.invert(g0), 'c': lambda: rgb,
            'm': lambda: ImageOps.autocontrast(Image.fromarray(np.asarray(rgb).min(axis=2).astype(np.uint8))), 'l': lambda: local_bin(L, win), 'w': lambda: light_text(rgb, Z),
            'r': lambda: no_lines(g0, Z), 'h': lambda: g0.resize((max(1, W0 // 2), max(1, H0 // 2)), Image.LANCZOS)}
    made = {}

    def variant(k, rot):
        if k not in made: made[k] = base[k]()
        v = made[k]
        if v is None: return None
        return {90: v.rotate(-90, expand=True), 270: v.rotate(90, expand=True), 180: v.rotate(180, expand=True)}.get(rot, v)

    def run(rot):
        def back(l, t, w, h):
            if rot == 90: return t, H0 - (l + w), t + h, H0 - l
            if rot == 270: return W0 - (t + h), l, W0 - t, l + w
            if rot == 180: return W0 - (l + w), H0 - (t + h), W0 - l, H0 - t
            return l, t, l + w, t + h
        search = []; cands = []; passes = OPT.get('passes', PASSES_DEFAULT)
        for key in passes:
            img, psm = variant(key[0], rot), int(key[1:])
            if img is None: continue   # w: 진한 색 영역이 없는 그림
            ws = tess(img, psm, 70 if key[0] == 'w' else 50); st['passes'] += 1
            k = PASS_SCALE.get(key[0], 1)
            if k != 1:
                for x in ws: x[0] *= k; x[1] *= k; x[2] *= k; x[3] *= k
            for l, t, w_, h, tx in [x[:5] for x in ws] + merge(ws):
                tx = re.sub(r'[|_~`]', '', tx)
                if not re.search(r'[가-힣A-Za-z0-9]', tx): continue
                search.append((*back(l, t, w_, h), tx))
            if not rot:   # 편집 레이어 글줄 후보: g11이 먼저, 나머지 패스는 신뢰도 70 이상인 낱말만(배경색·글자색은 원래 색에서 뽑음)
                cands.append((0 if key == 'g11' else 1, edit_lines(ws if key == 'g11' else [x for x in ws if x[6] >= 70], A, Z)))
        if not rot and passes and 'g11' not in passes:
            cands.append((0, edit_lines(tess(g0, 11, 50), A, Z))); st['passes'] += 1
        # 여러 패스의 글줄을 합친다: 먼저 받은 글줄과 25% 넘게 겹치면 버린다(g11이 놓친 색 상자 라벨·표 머리칸을 다른 패스가 채움)
        edit = []
        for _, lines in sorted(cands, key=lambda c: c[0]):
            for ln in lines:
                (x0, y0, x1, y1) = ln[0]; a = (x1 - x0) * (y1 - y0)
                if not re.search(r'[가-힣A-Za-z0-9]', ln[1]): continue
                def ov(o):
                    (p0, q0, p1, q1) = o[0]; i = max(0, min(x1, p1) - max(x0, p0)) * max(0, min(y1, q1) - max(y0, q0))
                    return i > 0.25 * min(a, (p1 - p0) * (q1 - q0))
                if a <= 0: continue
                hits = [o for o in edit if ov(o)]; nt = re.sub(r'\s+', '', ln[1])
                if not hits: edit.append(ln)
                elif all(re.sub(r'\s+', '', o[1]) in nt and len(re.sub(r'\s+', '', o[1])) < len(nt) for o in hits):
                    # 먼저 받은 줄이 일부만 읽은 것이면(예: '건식 반' + '탑' → '반건식 반응탑') 온전한 줄로 바꾼다
                    edit = [o for o in edit if o not in hits]; edit.append(ln)
        return search, edit

    search, edit = run(0)
    if min(W0, H0) > 200:
        st['osd'] = 1
        rot = osd_rot(g0)
        if rot:
            s2, _ = run(rot); search += s2
    return search, edit, st


def cache_key(pix, dpi):
    meta = f'{pix.w}x{pix.h}|dpi={dpi}|{METHOD}|{OPT["tver"]}|{LANG}|passes={",".join(OPT.get("passes", PASSES_DEFAULT))}'.encode()
    return hashlib.sha1(pix.samples + meta).hexdigest()


def work(arg):
    src, pno = arg
    page = fitz.open(src)[pno]
    native = [fitz.Rect(w[:4]) for w in page.get_text('words')]
    search = []; edit = []; stats = {'imgs': 0, 'cache': 0, 'passes': 0, 'osd': 0}
    dpi = OPT['dpi']; Z = dpi / 72
    for R in regions(page):
        pix = page.get_pixmap(dpi=dpi, clip=R)
        cf = os.path.join(OPT['cache'], cache_key(pix, dpi) + '.json') if OPT.get('cache') else None
        stats['imgs'] += 1
        if cf and os.path.exists(cf):
            s, e = json.load(open(cf, encoding='utf-8')); stats['cache'] += 1
        else:
            im = Image.frombytes('RGB', (pix.w, pix.h), pix.samples)
            s, e, st = ocr_region(im, Z)
            stats['passes'] += st['passes']; stats['osd'] += st['osd']
            if cf:
                tmpf = cf + f'.{os.getpid()}'
                json.dump([s, e], open(tmpf, 'w', encoding='utf-8'), ensure_ascii=False); os.replace(tmpf, cf)
        for x0, y0, x1, y1, tx in s:
            search.append((R.x0 + x0 / Z, R.y0 + y0 / Z, R.x0 + x1 / Z, R.y0 + y1 / Z, tx))
        for (x0, y0, x1, y1), txt, bg, fg in e:
            Rr = fitz.Rect(R.x0 + x0 / Z, R.y0 + y0 / Z, R.x0 + x1 / Z, R.y0 + y1 / Z)
            if any(Rr.intersects(N) and (Rr & N).get_area() > 0.3 * Rr.get_area() for N in native): continue
            edit.append((tuple(Rr), txt, tuple(bg), tuple(fg)))
    return pno, search, edit, stats


def init(opt):
    OPT.update(opt)


def parse_pages(s, n):
    if not s: return list(range(n))
    out = []
    for p in s.split(','):
        a, _, b = p.partition('-'); out += list(range(int(a) - 1, int(b or a)))
    return [x for x in out if 0 <= x < n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input'); ap.add_argument('output')
    ap.add_argument('--pages'); ap.add_argument('--dpi', type=int, default=300)
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument('--cache', help='그림 OCR 캐시 폴더(문서별 하나, 재실행 시 재사용)')
    ap.add_argument('--no-base', action='store_true', help='ocrmypdf 기본 OCR 생략')
    ap.add_argument('--layers-on', action='store_true', help='편집 레이어를 켠 채로 저장')
    ap.add_argument('--font')
    ap.add_argument('--passes', help='그림 OCR 패스(쉼표 구분). 기본 g11,m6,l11,l6,w11,r11,h11. 전처리 g·i·c·m·l·w·r·h + 쪽 분할 11·6 (예: g11,l11,h11)')
    ap.add_argument('--fast', action='store_true', help='빠름: g11,l11,h11 세 패스 (큰 문서를 먼저 훑을 때)')
    a = ap.parse_args()
    passes = [PASS_ALIAS.get(x.strip(), x.strip()) for x in a.passes.split(',') if x.strip()] if a.passes else (PASSES_FAST if a.fast else PASSES_DEFAULT)
    if not passes or any(x not in PASS_OK for x in passes): sys.exit('--passes 는 ' + ', '.join(sorted(PASS_OK)) + ' 중에서 고릅니다 (예: g11,l11)')
    t0 = time.time()
    font = a.font or find_font(); F = fitz.Font(fontfile=font)
    tver = tess_version()
    if a.cache: os.makedirs(a.cache, exist_ok=True)
    print(f'pdf-ocr2 ({METHOD}) · {tver} · {LANG} · {a.dpi}dpi · 패스 {",".join(passes)} · 캐시 {a.cache or "안 씀"}', flush=True)
    tmp = tempfile.mkdtemp(); base = a.input
    if not a.no_base and shutil.which('ocrmypdf'):
        base = os.path.join(tmp, 'base.pdf')
        r = subprocess.run(['ocrmypdf', '--redo-ocr', '-l', LANG, '-O0', '-j', str(a.jobs), '--output-type', 'pdf', '-q',
                            a.input, base], env=ENV)
        if r.returncode != 0: print('ocrmypdf 실패 → 기본 OCR 없이 진행', file=sys.stderr); base = a.input
    t1 = time.time(); print(f'기본 OCR {t1 - t0:.0f}초', flush=True)
    opt = {'dpi': a.dpi, 'cache': a.cache, 'tver': tver, 'passes': passes}
    doc = fitz.open(base); pages = parse_pages(a.pages, doc.page_count)
    oc_cov = doc.add_ocg('그림 글자 덮개(편집 시 켬)', on=a.layers_on)
    oc_txt = doc.add_ocg('그림 글자 편집용(편집 시 켬)', on=a.layers_on)
    ns = ne = 0; tot = {'imgs': 0, 'cache': 0, 'passes': 0, 'osd': 0}
    with Pool(a.jobs, initializer=init, initargs=(opt,)) as pool:
        for k, (pno, search, edit, st) in enumerate(pool.imap(work, [(a.input, p) for p in pages]), 1):
            for x in tot: tot[x] += st[x]
            pg = doc[pno]
            have = [(fitz.Rect(w[:4]), w[4]) for w in pg.get_text('words')]; seen = set()
            for Rr, txt, bg, fg in edit:
                R = fitz.Rect(Rr)
                pg.draw_rect(R + (-0.6, -0.6, 0.6, 0.6), color=None, fill=bg, oc=oc_cov, overlay=True)
                fs = R.height * 0.86; tw = F.text_length(txt, fontsize=fs)
                if tw > R.width * 1.02: fs *= R.width / tw
                pg.insert_text((R.x0, R.y1 - R.height * 0.16), txt, fontsize=fs, fontname='ocr', fontfile=font, color=fg, oc=oc_txt, overlay=True); ne += 1
            for x0, y0, x1, y1, tx in search:
                R = fitz.Rect(x0, y0, x1, y1); key = (tx, round(x0 / 4), round(y0 / 4))
                if key in seen: continue
                seen.add(key)
                if any(tx in h and R.intersects(hr) and (R & hr).get_area() > 0.3 * R.get_area() for hr, h in have): continue
                fs = max(R.height * 0.9, 2); tw = F.text_length(tx, fontsize=fs)
                if tw > R.width: fs *= R.width / tw
                pg.insert_text((R.x0, R.y1 - R.height * 0.15), tx, fontsize=fs, fontname='ocr', fontfile=font, render_mode=3, overlay=True)
                have.append((R, tx)); ns += 1
            print(f'[{k}/{len(pages)}] p.{pno + 1}  검색 {ns} · 편집 {ne}줄 · 그림 {tot["imgs"]}(캐시 {tot["cache"]}) · 패스 {tot["passes"]} · OSD {tot["osd"]}', flush=True)
    doc.save(a.output, garbage=3, deflate=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f'완료: {a.output}  (검색용 {ns}개, 편집용 {ne}줄, 그림 OCR {time.time() - t1:.0f}초, 전체 {time.time() - t0:.0f}초)')
    print('통계', json.dumps(tot, ensure_ascii=False))


if __name__ == '__main__': main()
