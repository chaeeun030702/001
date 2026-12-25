"""안전관리자 신입 채용 브리핑 HTML 생성.

postings.json(공고) · excluded.json(조건 밖 공고)을 읽어 한 파일 HTML을 만든다.
  python3 safety_jobs/newgrad/build.py [YYYY-MM-DD]   # 기본: 오늘(KST)
출력: docs/안전관리자_신입_채용_브리핑_YYYY-MM-DD.html
마감일이 지난 공고, 사용자가 '제외 확정'한 공고(user_excluded.json, 아티팩트 db의 excluded 컬렉션 사본), 매칭에서 경력 필수로 판정된 공고(exp_required)는 빼고, first_seen이 오늘인 공고는 '신규'(파란 글씨)로 표시한다.
"""
import datetime, html, json, os, re, sys
import certtext
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
E = html.escape
KST = datetime.timezone(datetime.timedelta(hours=9))

GROUPS = [('big', '대기업·그룹 계열사'), ('foreign', '외국계 (한국 근무)'), ('con', '종합건설'),
          ('pub', '공공기관·협회'), ('etc', '상장사·중견')]
BNF_KEYS = ['기숙사', '사택', '자녀학자금', '주택대출', '주거지원']


def exp_required(postings):
    """매칭에서 '경력 필수'(gate exp, 신중 검토)로 판정된 공고 URL. 11/19 사용자 요청으로 브리핑·메일에서 뺀다.
    본문에 신입 지원 가능이 함께 적힌 공고는 postings.json에 keep_exp: true로 남긴다."""
    mp = os.path.join(HERE, 'private', 'match.json')
    if not os.path.exists(mp):
        return {}
    M = json.load(open(mp))
    return {p['url']: p for p in postings if (M.get(p['url']) or {}).get('gate') == 'exp' and not p.get('keep_exp')}


def dleft(dl, today):
    try:
        return (datetime.date.fromisoformat(dl) - today).days
    except ValueError:
        return None


def match_html(m):
    """매칭도 배지 + 근거(직접·자동 채점). m = private/match.json의 한 항목."""
    if not m:
        return ''
    if 'now' not in m:
        return f'<span class="mi mt thin"><span class="ml">매칭</span>{E(m["kind"])}<small>{E(m.get("reason", ""))}</small></span>'
    g = 'g' if m['now'] >= 80 else 'y' if m['now'] >= 60 else 'r'
    aft = f'<small>산업안전기사 취득 후 <b class="aft">{m["aft"]}%</b></small>' if m['aft'] > m['now'] and not certtext.CERT else ''
    return (f'<span class="mi mt"><span class="ml">매칭</span><b class="ms {g}">{m["now"]}%</b>'
            f'<span class="jd {m["bucket"]}">{E(m["judgment"])}</span>{aft}<small>{E(m["kind"])}</small></span>')


def match_detail(m):
    if not m or 'now' not in m:
        return ''
    def items(xs):
        out = []
        for lab, now, aft in xs:
            st = '판단 불가' if now is None else '충족' if now >= 1 else '부분' if now > 0 else '미충족'
            if aft is not None and aft > (now or 0):
                if certtext.CERT:
                    now = aft
                    st = ('충족' if aft >= 1 else '부분') + f' ({certtext.CERT} {certtext.CDATE} 취득)'
                else:
                    st += ' → 기사 취득 시 충족' if aft >= 1 else ' → 기사 취득 시 부분'
            out.append(f'<li><span class="st {"ok" if now and now >= 1 else "no"}">{st}</span> {E(lab)}</li>')
        return ''.join(out)
    rows = ''.join(f'<p><b>{k}</b> {E(v)}</p>' for k, v in (('맞는 점', m.get('up')), ('부족한 점', m.get('gap')), ('할 일', m.get('todo'))) if v)
    return (f'<details class="md"><summary>매칭 근거</summary><div class="mdb">{rows}'
            f'<div class="mcols"><div><h4>필수 요건</h4><ul>{items(m.get("req", []))}</ul></div>'
            f'<div><h4>우대 사항</h4><ul>{items(m.get("pref", [])) or "<li>없음</li>"}</ul></div></div></div></details>')


def meta(p, m=None):
    if p.get('search_firm'):
        return ('<div class="meta">' + match_html(m) + '<span class="mi"><span class="ml">초봉</span>고객사 비공개</span>'
                '<span class="mi"><span class="ml">직원 수</span>고객사 비공개</span></div>' + match_detail(m))

    def item(lab, v, b, u):
        if not v:
            return f'<span class="mi none2"><span class="ml">{lab}</span>확인 못 함</span>'
        old = ' old' if re.search(r'20(1\d|2[0-2])', b or '') else ''
        vv = f'<a href="{E(u)}" target="_blank" rel="noopener">{E(v)}</a>' if u else E(v)
        return f'<span class="mi{old}"><span class="ml">{lab}</span><b>{vv}</b><small>{E(b or "")}</small></span>'
    mt = m
    s, m = p.get('starter') or {}, p.get('employees') or {}
    return ('<div class="meta">' + match_html(mt) + item('신입 초봉', s.get('pay'), s.get('basis'), s.get('url'))
            + item('직원 수', m.get('count'), m.get('basis'), m.get('url')) + '</div>' + match_detail(mt))


def empfmt(p):
    e = p['employment']
    if '계약' in e or '인턴' in e:
        return f'<b class=ow>{E(e)}</b>' + (' <span class=conv>(정규직 전환 가능)</span>' if p.get('conv') else '')
    return f'<b>{E(e)}</b>'


def row(p, rid, today, M=None):
    n = dleft(p['deadline'], today)
    urgent = n is not None and 0 <= n <= 3
    tag = ('D-day' if n == 0 else f'D-{n}') if n is not None else '상시'
    pills = ''.join(f'<a class="bp {E(b["kind"])}" href="{E(b["url"])}" target="_blank" rel="noopener" title="{E(b["title"])}">{E(b["label"])}</a>'
                    for b in p.get('benefits', [])) or '<span class="none">복지 정보 없음</span>'
    new = p.get('first_seen') == today.isoformat() and not p.get('baseline')
    note = f'<small>{E(p["note"])}</small>' if p.get('note') else ''
    return (f'<tr id="{rid}" class="{"new" if new else ""}" data-url="{E(p["url"])}" data-co="{E(p["company"])}" data-title="{E(p["title"])}">'
            f'<td class="pick"><input type="checkbox" class="sel" aria-label="{E(p["company"])} 선택"></td>'
            f'<td class="corp"><a class="co" href="{E(p["company_url"])}" target="_blank" rel="noopener" title="기업정보 보기">{E(p["company"])}</a>{"<span class=newtag>신규</span>" if new else ""}<small>{E(p.get("who", ""))}</small></td>'
            f'<td class="ttl"><a href="{E(p["url"])}" target="_blank" rel="noopener">{E(p["title"])}</a>{note}{meta(p, (M or {}).get(p['url']))}</td>'
            f'<td class="emp">{empfmt(p)}<small>{E(p.get("level", ""))}</small><div class="bnf" aria-label="복지">{pills}</div></td>'
            f'<td class="q">{E(p.get("qualification") or "원문 확인")}</td>'
            f'<td class="dl{" urgent" if urgent else ""}" data-dl="{E(p["deadline"])}"><span class="d">{E(p["deadline"])}</span><span class="tag">{tag}</span></td>'
            f'<td class="src"><a href="{E(p["url"])}" target="_blank" rel="noopener">{E(p["source"])}</a></td></tr>')


def bars(items, cls):
    mx = max([v for _, v, _ in items] + [1])
    return ''.join(f'<div class="br"><span class="bl">{E(l)}</span><span class="track"><i class="{c or cls}" style="width:{v / mx * 100:.0f}%"></i></span><span class="bv">{v}</span></div>'
                   for l, v, c in items)


def quick(rows, today, empty):
    if not rows:
        return f'<p class="foot">{empty}</p>'
    return '<table class="quick">' + ''.join(
        f'<tr class="{"new" if p.get("first_seen") == today.isoformat() and not p.get("baseline") else ""}"><td><a href="#{rid}">{E(p["company"])}</a></td><td><a href="#{rid}">{E(p["title"])}</a></td>'
        f'<td class="d">{E(p["deadline"])}</td></tr>' for p, rid in rows) + '</table>'


def safe_html(t):
    """기업분석 카드 문구: 모두 이스케이프한 뒤 외부 링크(<a href=http..>)만 되살린다."""
    t = E(t)
    return re.sub(r'&lt;a href=&quot;(https?://[^&\s]+(?:&amp;[^&\s]+)*)&quot;[^&]*?&gt;(.*?)&lt;/a&gt;',
                  lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener">{m.group(2)}</a>', t)


def cr_cards(CR, live, rid):
    if not CR:
        return ''
    nm = lambda x: re.sub(r'\(주\)|㈜|\(유\)|주식회사|\s', '', x)
    out = []
    for c in CR['cards']:
        if c['id'] in set(CR.get('skip', [])):
            continue
        f = c.get('find', [])
        hit = next((p for p in live if f and nm(f[0]) in nm(p['company'] + p['title']) and (len(f) < 2 or nm(f[1]) in nm(p['title']))), None)
        if not hit:
            continue
        li = lambda xs: ''.join(f'<li>{safe_html(x)}</li>' for x in xs)
        out.append(f'<article class="crc"><h3><a href="#{rid[hit["url"]]}">{E(c["name"])}</a> <span class="cnt">{E(c["title"])}</span></h3>'
                   f'<p class="crv"><b>{E(c["verdict"])}</b> · {E(c["score"])}</p><p>{E(c["lead"])}</p>'
                   f'<details><summary>근거 {len(c.get("facts", []))} · 위험 {len(c.get("risks", []))} · 예상 질문 {len(c.get("qs", []))}</summary>'
                   f'<h4>근거</h4><ul>{li(c.get("facts", []))}</ul><h4>위험·미확인</h4><ul>{li(c.get("risks", []))}</ul>'
                   f'<h4>할 일</h4><p>{E(c.get("todo", ""))}</p><h4>예상 질문</h4><ul>{li(c.get("qs", []))}</ul></details></article>')
    return ''.join(out)


def mquick(rows, M, rid, key, empty):
    if not rows:
        return f'<p class="foot">{empty}</p>'
    return '<table class="quick">' + ''.join(
        f'<tr><td class="sc"><b class="ms {"g" if M[p["url"]][key] >= 80 else "y" if M[p["url"]][key] >= 60 else "r"}">{M[p["url"]][key]}%</b></td>'
        f'<td><a href="#{rid[p["url"]]}">{E(p["company"])}</a></td><td><a href="#{rid[p["url"]]}">{E(p["title"])}</a></td><td class="d">{E(p["deadline"])}</td></tr>'
        for p in rows) + '</table>'


def calendar(live, today, rid, M=None):
    """채용 달력: 이번 주 일요일부터 마지막 접수 마감일이 있는 주까지(최대 10주). 칸마다 그날 마감 공고."""
    ev = {}
    for p in live:
        try:
            d = datetime.date.fromisoformat(p['deadline'])
        except ValueError:
            continue
        ev.setdefault(d, []).append(p)
    if not ev:
        return '<p class="foot">접수 마감일이 있는 공고가 없습니다.</p>'
    start = today - datetime.timedelta(days=(today.weekday() + 1) % 7)
    end = min(max(ev), start + datetime.timedelta(weeks=10) - datetime.timedelta(days=1))
    end = end + datetime.timedelta(days=(5 - end.weekday()) % 7)
    wd = ''.join(f'<div class="cwd{" sun" if i == 0 else " sat" if i == 6 else ""}">{n}</div>' for i, n in enumerate('일월화수목금토'))
    cells, d, gap = [], start, []
    while d <= end:
        wk = [d + datetime.timedelta(days=i) for i in range(7)]
        if not any(ev.get(x) for x in wk) and not (wk[0] <= today <= wk[-1]):
            gap.append(wk)
            d += datetime.timedelta(days=7)
            continue
        if gap:
            cells.append(f'<div class="cgap">{gap[0][0].month}/{gap[0][0].day} ~ {gap[-1][-1].month}/{gap[-1][-1].day} · 마감 공고 없음 ({len(gap)}주)</div>')
            gap = []
        for x in wk:
            es = sorted(ev.get(x, []), key=lambda p: p['company'])
            n = (x - today).days
            cls = 'cday' + (' past' if n < 0 else '') + (' today' if n == 0 else '') + (' soon' if 0 <= n <= 3 else '') + (' sun' if x.weekday() == 6 else '')
            lab = f'{x.month}/{x.day}' if (x.day == 1 or x == start) else f'{x.day}'
            chips = ''
            for p in es:
                m = (M or {}).get(p['url']) or {}
                dot = f'<i class="cb {m["bucket"]}" title="매칭 {m.get("now", "")}%"></i>' if m.get('bucket') in ('now', 'cert') else ''
                new = ' new' if p.get('first_seen') == today.isoformat() and not p.get('baseline') else ''
                name = re.sub(r'\(주\)|㈜|\(유\)|주식회사|\(사\)', '', p['company']).strip()
                chips += f'<a class="cev{new}{" ct" if "계약" in p["employment"] else ""}" href="#{rid[p["url"]]}" title="{E(p["company"])} · {E(p["title"])} · {E(p["deadline"])}">{dot}{E(name)}</a>'
            cnt = f'<span class="cc">{len(es)}건</span>' if es else ''
            cells.append(f'<div class="{cls}"><div class="cdn"><span>{lab}</span>{cnt}</div>{chips}</div>')
        d += datetime.timedelta(days=7)
    leg = ('<div class="clg"><span class="l-soon">3일 이내 마감</span><span class="l-new">신규(파란 글씨)</span><span class="l-ct">계약직(주황 테두리)</span>'
           + ('<span><i class="cb now"></i>매칭 지금 지원 가능</span>' + ('' if certtext.CERT else '<span><i class="cb cert"></i>기사 취득 후</span>') if M else '') + '<span>칸의 회사를 누르면 공고로 이동</span></div>')
    nd = sum(1 for p in live if not p['deadline'][:4].isdigit())
    if gap:
        cells.append(f'<div class="cgap">{gap[0][0].month}/{gap[0][0].day} ~ {gap[-1][-1].month}/{gap[-1][-1].day} · 마감 공고 없음 ({len(gap)}주)</div>')
    return (leg + f'<div class="calw"><div class="calg">{wd}{"".join(cells)}</div></div>'
            + f'<p class="foot">{start.isoformat()} ~ {end.isoformat()} · 채용 시 마감(마감일 없음) {nd}건은 달력에 없고 조기 마감될 수 있습니다.</p>')


def past_links(today, folder, prefix, href, n=7):
    """같은 폴더의 지난 브리핑(오늘 이전, 최근 n개) 링크 줄"""
    ds = []
    for f in os.listdir(folder):
        if f.startswith(prefix) and f.endswith('.html'):
            try:
                d = datetime.date.fromisoformat(f[len(prefix):-5])
            except ValueError:
                continue
            if d < today:
                ds.append(d)
    ds = sorted(ds, reverse=True)[:n]
    if not ds:
        return ''
    return ('<nav class="past" aria-label="지난 브리핑">지난 브리핑: '
            + ' · '.join(f'<a href="{href(d)}">{d.strftime("%Y.%m.%d")}</a>' for d in ds) + '</nav>')


def build(today, M=None, CR=None, out=None):
    data = json.load(open(os.path.join(HERE, 'postings.json')))
    exc = json.load(open(os.path.join(HERE, 'excluded.json')))['items']
    uxp = os.path.join(HERE, 'user_excluded.json')
    ux = json.load(open(uxp))['items'] if os.path.exists(uxp) else []
    uxu = {x['url'] for x in ux}
    if ux:
        exc = exc + [{'reason': '직접 제외(제외 확정)', 'items': [f"{x.get('company', '')} · {x.get('title', '')}" for x in ux]}]
    xr = exp_required(data['postings'])
    xl = [p for p in xr.values() if dleft(p['deadline'], today) is None or dleft(p['deadline'], today) >= 0]
    if xl:
        exc = exc + [{'reason': '경력 필수(신중 검토) 자동 제외', 'items': [f"{p.get('company', '')} · {p.get('title', '')}" for p in xl]}]
    uxu = uxu | set(xr)
    css = open(os.path.join(HERE, 'style.css')).read()
    js = open(os.path.join(HERE, 'app.js')).read()
    live = [p for p in data['postings'] if p['url'] not in uxu and (dleft(p['deadline'], today) is None or dleft(p['deadline'], today) >= 0)]
    key = lambda p: (0 if p['deadline'][:4].isdigit() else 1, p['deadline'])
    rid = {p['url']: f'row-{i}' for i, p in enumerate(live)}
    by = {g: sorted([p for p in live if p['group'] == g], key=key) for g, _ in GROUPS}
    urgent = sorted([p for p in live if (lambda n: n is not None and 0 <= n <= 3)(dleft(p['deadline'], today))], key=key)
    new = [p for p in live if p.get('first_seen') == today.isoformat() and not p.get('baseline')]
    nb = sum(1 for p in live if p.get('benefits'))
    exn = sum(len(x['items']) for x in exc)

    secs = ''.join(
        f'<section class="card grp" id="{g}"><div class="sh"><h2>{name}</h2><span class="cnt" data-cnt>{len(by[g])}건</span></div>'
        f'<div class="scroll"><table><thead><tr><th class="pick"><input type="checkbox" class="all" aria-label="{name} 전체 선택"></th>'
        f'<th>업체명</th><th>공고명 · 신입 초봉 · 직원 수</th><th>고용형태 · 복지</th><th>지원 자격</th><th>접수기한</th><th>출처</th></tr></thead>'
        f'<tbody>{"".join(row(p, rid[p["url"]], today, M) for p in by[g])}</tbody></table></div></section>'
        for g, name in GROUPS)
    tiles = [('전체 공고', len(live), '', '#big'), ('신규', len(new), 'k-new', '#new'), ('3일 이내 마감', len(urgent), 'k-err', '#urgent'),
             ('대기업 계열', len(by['big']), '', '#big'), ('외국계', len(by['foreign']), '', '#foreign'), ('종합건설', len(by['con']), '', '#con'),
             ('공공기관·협회', len(by['pub']), '', '#pub'), ('복지 확인', nb, '', '#bnfchart'), ('조건 밖 제외', exn, 'k-cap', '#exc')]
    msec = ''
    if M:
        mb = lambda b: [p for p in live if (M.get(p['url']) or {}).get('bucket') == b]
        mnow = sorted(mb('now'), key=lambda p: -M[p['url']]['now'])
        mcert = sorted(mb('cert'), key=lambda p: -M[p['url']]['aft'])
        ncare, nthin = len(mb('careful')), len(mb('thin'))
        cards = cr_cards(CR, live, rid)
        tiles[3:3] = [('지금 지원 가능', len(mnow), 'k-ok', '#mnow')] + ([('기사 취득 후', len(mcert), '', '#mcert')] if mcert else [])
        msec = (f'<div class="viz"><section class="card" id="mnow"><div class="sh"><h2>매칭 · 지금 지원 가능</h2><span class="cnt">{len(mnow)}건 · 지금 자격으로 지원 가능, 매칭도 순</span></div>'
                f'{mquick(mnow, M, rid, "now", "해당 공고가 없습니다.")}</section>'
                + (f'<section class="card" id="mcert"><div class="sh"><h2>매칭 · 산업안전기사 취득 후</h2><span class="cnt">{len(mcert)}건 · 취득 후 매칭도 순</span></div>'
                   f'{mquick(mcert, M, rid, "aft", "해당 공고가 없습니다.")}</section>' if mcert else '') + '</div>'
                f'<p class="foot" style="margin:-6px 4px 0">매칭도는 매칭 브리핑 채점 방식(필수 40 · 우대 20 · 경력 20 · 기업 10, 지역 제외)입니다. 신중 검토 {ncare}건 · 근거 부족 {nthin}건은 각 행의 "매칭" 칸에 이유가 있습니다. 행의 <b>매칭 근거</b>를 열면 요건별 충족 여부·맞는 점·부족한 점이 보입니다.</p>'
                + (f'<section class="card" id="research"><div class="sh"><h2>기업분석</h2><span class="cnt">매칭 브리핑 기업분석 카드 중 이 목록에 있는 공고</span></div><div class="crs">{cards}</div></section>' if cards else ''))
    kp = ''.join(f'<a class="kpi {c}" href="{h}"><span class="kl">{l}</span><span class="kv"{" id=kv-total" if l == "전체 공고" else ""}>{v}</span><span class="go">목록으로 ↓</span></a>'
                 for l, v, c, h in tiles)
    cnt = [0] * 5
    for p in live:
        n = dleft(p['deadline'], today)
        cnt[4 if n is None else 0 if n <= 3 else 1 if n <= 7 else 2 if n <= 14 else 3] += 1
    dl = bars(list(zip(['3일 이내', '4~7일', '8~14일', '15일 이후', '채용 시 마감'], cnt, ['err', 'warn', 'pri', 'pri2', 'cap'])), '')
    gb = bars([(n.split(' (')[0], len(by[g]), 'pri') for g, n in GROUPS], 'pri')
    bc = Counter(b['label'] for p in live for b in p.get('benefits', []))
    bb = bars([(k, bc.get(k, 0), 'pri2') for k in BNF_KEYS], 'pri2')
    exrows = ''.join(f'<tr><td class="er">{E(x["reason"])}</td><td class="num">{len(x["items"])}</td><td>{E(" · ".join(x["items"]))}</td></tr>' for x in exc)
    rules = ('<table class="rules"><tr><th class="ok">포함</th><td>신입 · 경력무관 · 신입/경력 | 100대 그룹 계열사 | 외국계(한국 근무) | 공공기관·협회 | 종합건설 시평 50위 이내 정규직 · 10위 이내 계약직 | 설계사 10위 이내</td></tr>'
             '<tr><th class="no">제외</th><td>경력직 전용(경력 N년 이상) | 감시단·감시원 | 전기안전관리자 | 전문건설업체 | 안전이 주업무가 아닌 직종</td></tr>'
             '<tr><th>표시</th><td><b style="color:var(--primary)">파란 글씨 = 오늘 새로 찾은 공고</b> · <b class="no">빨간 접수기한 = 3일 이내 마감</b> · <b style="color:var(--orange)">주황 = 계약직</b> · 숫자 타일을 누르면 해당 목록으로 이동</td></tr></table>')
    now = datetime.datetime.now(KST).strftime('%H:%M')
    if out:  # 비공개본: 아티팩트 안의 archive/날짜.html
        past = past_links(today, os.path.dirname(out), '브리핑_', lambda d: f'archive/{d.isoformat()}.html')
    else:  # 공개본: docs/ 날짜별 파일
        past = past_links(today, os.path.join(ROOT, 'docs'), '안전관리자_신입_채용_브리핑_', lambda d: f'안전관리자_신입_채용_브리핑_{d.isoformat()}.html')
    doc = f'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>안전관리자 신입 채용 브리핑 ChatGPT</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;600;700&display=swap">
<style>{css}</style></head><body data-date="{today.isoformat()}">
<header class="top"><h1>안전관리자 신입 채용 브리핑 ChatGPT</h1><span class="when">{today.isoformat()} {now} KST · ChatGPT 웹 검색 + 수집분 대조</span>
<div class="tools"><span class="selmsg" id="selmsg" role="status"></span><button type="button" id="del" class="danger" disabled>선택 삭제</button><span id="cfm" role="group" aria-label="제외 확인" hidden><button type="button" id="yes" class="danger">제외 확정</button> <button type="button" id="no">취소</button></span><button type="button" id="undo" class="undo" hidden>↶ 되돌리기</button><button type="button" id="xopen" class="xopen" hidden>제외 <b id="xcnt2">0</b>건</button><span class="ebar" role="group" aria-label="편집"><button type="button" id="ed-toggle" aria-pressed="false">편집</button><button type="button" id="ed-save" hidden>저장</button><button type="button" id="ed-reset" hidden>원래대로</button><button type="button" id="ed-file">파일로 저장</button></span><span id="ed-msg" class="selmsg" role="status"></span><button type="button" id="print">A4 인쇄</button>
<button type="button" class="icon" id="theme" aria-label="라이트/다크 테마 전환" title="테마 전환"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg></button></div></header>
<main>
{past}
<div class="kpis">{kp}</div>
<div class="viz">
<section class="card"><h2>접수 마감 분포</h2>{dl}</section>
<section class="card"><h2>구분별 공고</h2>{gb}</section>
<section class="card" id="bnfchart"><h2>주요 복지 확인 건수</h2>{bb}<div class="legend" style="margin-top:8px"><a class="bp post">공고 명시</a><a class="bp web">인터넷 조사</a><span>배지를 누르면 근거가 열립니다</span></div></section>
</div>
<section class="card" id="cal"><div class="sh"><h2>채용 달력</h2><span class="cnt">접수 마감일 기준</span></div>{calendar(live, today, rid, M)}</section>
<div class="viz">
<section class="card" id="new"><div class="sh"><h2>신규 공고</h2><span class="cnt">{len(new)}건 · 오늘 ChatGPT로 새로 찾음</span></div>{quick([(p, rid[p['url']]) for p in new], today, '오늘 새로 찾은 공고가 없습니다.')}</section>
<section class="card" id="urgent"><div class="sh"><h2>3일 이내 마감</h2><span class="cnt">{len(urgent)}건</span></div>{quick([(p, rid[p['url']]) for p in urgent], today, '3일 이내 마감 공고가 없습니다.')}</section>
</div>
{msec}
<section class="card"><h2 style="font-size:18px;margin:0 0 8px">선별 조건</h2>{rules}</section>
{secs}
<section class="card" id="xsec"><details class="xl" id="xl"><summary>제외한 공고 (직접 선택) <b id="xcnt" style="margin-left:6px">0</b>건 · 되돌리기</summary><ul id="xitems"></ul><button type="button" id="xall" class="xall" hidden>모두 되돌리기</button></details></section>
<section class="card" id="exc"><div class="sh"><h2>조건 밖이라 뺀 공고</h2><span class="cnt">{exn}건</span></div><div class="scroll"><table class="rules ex"><thead><tr><th>사유</th><th class="num">건수</th><th>공고</th></tr></thead><tbody>{exrows}</tbody></table></div>
<p class="foot">신입 초봉·직원 수는 공시·알리오·잡코리아·캐치·자소설닷컴 등에서 기준 시점과 함께 확인(값을 누르면 근거). 신규 공고는 ChatGPT(gpt-5-search-api) 웹 검색으로 찾아 내용을 채웠습니다. 지원 전 원문 확인.</p></section>
</main>
<script>{js}</script></body></html>'''
    out = out or os.path.join(ROOT, 'docs', f'안전관리자_신입_채용_브리핑_{today.isoformat()}.html')
    open(out, 'w').write(certtext.fix(doc))
    print(out, len(live), 'new', len(new), 'urgent', len(urgent))
    return out


if __name__ == '__main__':
    d = datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.datetime.now(KST).date()
    build(d)  # 공개본(docs/, 매칭 없음 — 저장소에 커밋)
    priv = os.path.join(HERE, 'private')
    if os.path.exists(os.path.join(priv, 'match.json')):  # 비공개본(매칭 포함 — 아티팩트·메일용, 커밋하지 않음)
        M = json.load(open(os.path.join(priv, 'match.json')))
        crp = os.path.join(priv, 'cr_cards.json')
        build(d, M, json.load(open(crp)) if os.path.exists(crp) else None, os.path.join(priv, f'브리핑_{d.isoformat()}.html'))
