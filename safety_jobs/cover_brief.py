# /// script
# requires-python = ">=3.10"
# ///
"""자기소개서 일일 브리핑 HTML 생성.

drafts/index.json 과 drafts/*.md 초안을 읽어 아티팩트용 index.html 을 만든다.
초안 md 형식은 아래와 같다(머리말 + 기업 개요 + 기업 분석 + 문항).

    ---
    company: 대한전선(주)
    title: 2027 신입사원 채용 (SHE)
    url: https://...
    deadline: 2026-10-11
    tags: 코스피
    starter: 신입 초봉 4,500만원 (2025)   (선택: 사용자가 확인한 초봉, 채용현황 브리핑 값보다 우선)
    written: 2026-10-01
    answer_set: r2   (선택: 문항을 새로 바꿔 다시 쓴 초안 — 저장 키가 초안id_r2문항순번이 되어 옛 문항의 저장 답변과 섞이지 않음)
    techniques: Q2 CPSBS, Q3 STAR   (경험 문항 STAR·직무역량 문항 CPSBS로 쓴 문항 — 페이지에서 질문 아래에 기법 표시)
    questions: 자소설닷컴 2026 하반기 문항        (문항 출처, 양식이 없으면 '홈페이지 채용 정보 기준 구성')
    ---
    ## 기업 개요
    - 회사: 설립 연도 · 본사 · 상장 시장 · 소속 그룹
    - 주요 사업: ...   (매출 규모·임직원 수·주요 사업장·시공능력평가 순위 등)
    ## 기업 분석
    - DART: ...
    - 최근 기사: [제목](URL) (YYYY-MM-DD)
    ## Q1 | 1000
    > 문항 원문
    **[소제목]**
    본문 문단...
    ## STAR Q3 | 800          (선택: 기법별 별도 버전 — 경험 문항은 STAR, 직무역량 문항은 CPSBS)
    > 문항 원문
    **[소제목]**
    [S·상황] 문단... [T·과제] … [A·행동] … [R·결과] …   (CPSBS: [C·핵심] [P·요점] [S·상황] [B·행동] [S·요약])

기법별 버전은 원 문항 아래 'STAR·CPSBS 버전'으로 따로 보여 준다. 문단 앞 [X·이름] 표시는 화면에만 붙고
글자수·복사에는 들어가지 않는다. 저장 키는 초안id_v순번(원 문항은 초안id_문항순번).

    python3 safety_jobs/cover_brief.py --drafts drafts --out index.html [--today YYYY-MM-DD]
        [--briefing briefings/latest.json ...] [--exclude excluded.json] [--answers answers/]

편집용 HTML 은 letters/<id>_YYYY.MM.DD.html(--stamp, 기본 오늘 KST)로 날짜를 붙여 새로 쓴다(보관 기간은 아래). --history 로 아티팩트의 기존 파일 목록을 주면
초안 카드에 '이전 버전' 링크를 단다.

브리핑 화면도 날짜를 붙인 사본 briefing_YYYY.MM.DD.html(--stamp)을 index.html 옆에 함께 쓴다(2026-10-17 사용자 요청:
최종본만 남기지 말고 이전 브리핑도 볼 수 있게). 머리말 아래 '지난 브리핑' 줄에 --history 의 briefing_*.html 과
오늘 사본을 최신순으로 링크한다. 사본은 최근 일주일(오늘 포함 7일)만 보관한다(2026-10-18 사용자 요청) — 그보다
오래된 briefing_*.html 은 --expired-out 파일에 줄마다 적으니, 게시할 때 그 경로만 files 에 null 로 넣어 지운다
편집용 HTML(letters/)은 최근 3일만 보관한다(2026-10-18 사용자 요청, 아티팩트 파일 512개 한도) — 3일 지난
letters/<id>_YYYY.MM.DD.html 과 날짜 없는 letters/<id>.html 도 --expired-out 에 적는다. 오늘 편집용 HTML 은 화면에
보이는 초안(제외 안 됨, 마감 전)만 만든다.

--answers 로 저장된 답변(페이지의 '답변 저장', 아티팩트 db answers 컬렉션)을 주면 그 문항은 저장본으로 보여 주고
당초 초안과 바뀐 곳을 '당초 초안과 비교'에 표시한다. 수정 경향 정리는 cover_edits.py.

표의 '구분' 아래에는 고용형태(머리말 employment), '공고' 아래에는 공고 기재 연봉 · 신입 초봉을 적는다.
초봉은 --briefing 으로 준 채용현황 브리핑의 extra.starter(잡코리아 기업 연봉정보 '신입 초봉 N만원 (연도)')로만
통일한다(같은 공고 → 같은 업체 순, 없으면 '신입 초봉 확인 못 함'). 초안 카드 기본 정보에도 같은 값을 적는다.
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
e = html.escape


LABEL = re.compile(r"\[([A-Z]·[가-힣]+)\]\s*")
METHODS = {"STAR": ["S·상황", "T·과제", "A·행동", "R·결과"], "CPSBS": ["C·핵심", "P·요점", "S·상황", "B·행동", "S·요약"]}


def strip_labels(answer):
    """기법 버전 문단 앞 [S·상황] 같은 표시를 뗀 제출용 본문."""
    return "\n\n".join(LABEL.sub("", p, count=1) if LABEL.match(p) else p for p in answer.split("\n\n"))


def parse_draft(text):
    meta, body = {}, text
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if v:
                meta[k.strip()] = v.strip()
        body = m.group(2)
    analysis, questions, cur = [], [], None
    for block in re.split(r"^## ", body, flags=re.M)[1:]:
        head, _, rest = block.partition("\n")
        qm = re.match(r"(?:(STAR|CPSBS)\s+)?(Q\d+)\s*\|\s*([\d,]+)", head)
        if qm:
            quote = "\n".join(l[1:].strip() for l in rest.splitlines() if l.startswith(">"))
            lines = [l for l in rest.splitlines() if not l.startswith(">")]
            sub = ""
            text_lines = []
            for l in lines:
                sm = re.fullmatch(r"\*\*\[(.+)\]\*\*", l.strip())
                if sm and not sub:
                    sub = sm.group(1)
                else:
                    text_lines.append(l)
            answer = re.sub(r"\n{3,}", "\n\n", "\n".join(text_lines)).strip()
            cur = {"id": qm.group(2), "limit": int(qm.group(3).replace(",", "")), "question": quote, "sub": sub, "answer": answer}
            if qm.group(1):
                # 기법별 버전은 반환 형태를 바꾸지 않도록 머리말에 담는다(검사·비교 대상 문항 목록과 분리)
                cur["method"] = qm.group(1)
                cur["labels"] = [lm.group(1) if lm else "" for lm in (LABEL.match(p) for p in answer.split("\n\n") if p.strip())]
                cur["answer"] = strip_labels(answer)
                meta.setdefault("variants", []).append(cur)
            else:
                questions.append(cur)
        elif head.strip().startswith("기업 분석"):
            analysis = [l[2:].strip() for l in rest.splitlines() if l.startswith("- ")]
        elif head.strip().startswith("기업 개요"):
            # 반환 형태를 바꾸지 않도록 머리말에 목록으로 담는다
            meta["overview"] = [l[2:].strip() for l in rest.splitlines() if l.startswith("- ")]
    return meta, analysis, questions


def inline(s):
    """**굵게**, [링크](URL) 만 지원."""
    out, pos = [], 0
    for m in re.finditer(r"\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)", s):
        out.append(e(s[pos:m.start()]))
        if m.group(1):
            out.append(f"<b>{e(m.group(1))}</b>")
        else:
            out.append(f'<a href="{e(m.group(3))}" target="_blank" rel="noopener">{e(m.group(2))}</a>')
        pos = m.end()
    out.append(e(s[pos:]))
    return "".join(out)


def count(s):
    return len(s.replace("\n", ""))


def d_left(deadline, today):
    try:
        return (dt.date.fromisoformat(deadline) - today).days
    except ValueError:
        return None


def dpill(n):
    if n is None:
        return '<span class="pill">마감 미정</span>'
    if n < 0:
        return '<span class="pill mute">마감</span>'
    cls = "err" if n <= 3 else "warn" if n <= 7 else "ok"
    return f'<span class="pill {cls}">D-{n}</span>' if n else '<span class="pill err">오늘 마감</span>'


def chips_of(m):
    return "".join(f'<span class="chip">{e(t.strip())}</span>' for t in m.get("tags", "").split(",") if t.strip())


TECH = {"STAR": "STAR 기법 · 상황(Situation) → 과제(Task) → 행동(Action) → 결과(Result)",
        "CPSBS": "CPSBS 기법 · 핵심(Core) → 요점(Point) → 상황(Situation) → 행동(Behavior) → 요약(Summary)"}


def tech_note(method):
    """머리말 techniques 에 적힌 작성 기법을 질문 아래에 표시(복사·글자수·인쇄에는 들어가지 않음)."""
    return f'<p class="tech">{e(TECH[method])}</p>' if method in TECH else ""


def draft_body(d, analysis_cls="facts"):
    """공고 정보 표 + 기업 개요 + 기업 분석 + 문항 카드(편집·글자수·복사)."""
    m = d["meta"]
    tech = {k: v for k, v in re.findall(r"(Q\d+)\s*(STAR|CPSBS)", m.get("techniques", ""))}

    aset = m.get("answer_set", "")

    def card(q, key=None, skey=None):
        n = count(q["answer"])
        labels = q.get("labels") or []
        ps = [p for p in q["answer"].split("\n\n") if p.strip()]
        paras = "".join((f'<p data-k="{e(labels[i])}">' if i < len(labels) and labels[i] else "<p>") + f"{inline(p)}</p>" for i, p in enumerate(ps))
        orig, osub = q.get("orig", q["answer"]), q.get("orig_sub", q["sub"])
        tag = f' · {q["method"]}' if q.get("method") else ""
        attrs = f' data-key="{key or skey}"' if key or skey else ""
        return f'''<div class="q{" v" if key else ""}"{attrs} data-orig="{e(orig)}" data-osub="{e(osub)}">
<div class="qhead"><span class="qid">{e(q["id"])}{tag}</span><p class="qtext">{e(q["question"]) or "문항 확인 필요"}</p></div>{tech_note(tech.get(q["id"])) if not key else ""}
<h4 contenteditable="true" spellcheck="false">[{e(q["sub"])}]</h4>
<div class="ans" contenteditable="true" spellcheck="false" data-limit="{q["limit"]}">{paras}</div>
<div class="qfoot"><div class="meter"><i style="width:{min(100, n * 100 // max(q["limit"], 1))}%"></i></div>
<span class="cnt"><b>{n:,}</b> / {q["limit"]:,}자</span><span class="state"></span>
<button type="button" class="save" hidden>답변 저장</button><button type="button" class="copy">답변 복사</button></div>
<details class="diff" hidden><summary>당초 초안과 비교 · <b>0</b>곳 변경</summary><div class="dsub"></div><div class="dbody"></div></details></div>'''
    qs = [card(q, skey=f"{aset}{i}" if aset else None) for i, q in enumerate(d["questions"])]
    vs = m.get("variants") or []
    if vs:
        qs.append('<div class="vhead"><h3>STAR·CPSBS 버전</h3><p class="hint">위 자기소개서와 별도로, 경험 문항은 STAR(상황-과제-행동-결과), '
                  '직무역량 문항은 CPSBS(핵심-요점-상황-행동-요약) 구조로 다시 쓴 버전입니다. 문단 앞 표시는 글자수·복사에 들어가지 않습니다.</p></div>')
        qs += [card(v, f"v{k}") for k, v in enumerate(vs)]
    def ana(a):
        # 신입 연봉 줄은 채용현황 브리핑 값으로 통일하고, 초안 조사 내용은 굵게 하지 않고 참고로만 남긴다
        if d.get("pay") and a.startswith("신입 연봉:"):
            rest = a[len("신입 연봉:"):].replace("**", "").strip()
            return (f'신입 연봉: <b>{e(d["pay"])}</b> (채용현황 브리핑 기준)'
                    + (f' / 초안 조사 참고(브리핑 값과 다를 수 있음): {inline(rest)}' if rest else ""))
        return inline(a)
    analysis = "".join(f"<li>{ana(a)}</li>" for a in d["analysis"]) or "<li>기업 분석 없음</li>"
    overview = "".join(f"<li>{inline(a)}</li>" for a in m.get("overview", []))
    overview = f'<h3>기업 개요</h3><ul class="{analysis_cls}">{overview}</ul>\n' if overview else ""
    return f'''<div class="ref"><table class="kv"><tbody>
<tr><th>공고</th><td><a href="{e(m.get("url", ""))}" target="_blank" rel="noopener">공고 원문 열기</a></td></tr>
<tr><th>마감 · 작성</th><td class="num">{e(m.get("deadline", ""))} 마감 · {e(m.get("written", ""))} 작성</td></tr>
<tr><th>문항 출처</th><td>{e(m.get("questions", "-"))}</td></tr>{f'<tr><th>연봉 · 초봉</th><td>{e(d["pay"])} <span class="hint">(채용현황 브리핑 기준)</span></td></tr>' if d.get("pay") else ""}
</tbody></table>
{overview}<h3>기업 분석</h3><ul class="{analysis_cls}">{analysis}</ul></div>
{"".join(qs)}{attach_html()}'''


ATTACH = []  # --attach 로 읽은 첨부 항목(교육이수내역 등) — 모든 초안 카드와 편집용 HTML 끝에 붙인다


def load_attach(path):
    """첨부 md(예: archive/10_education.md)를 읽는다. 형식:
    ### 항목 이름
    - 구분: 교육이수내역
    - 기관/장소명: ...
    - 시작년월: 2026.12
    - 종료년월: 2026.12
    활동내용 문단(빈 줄로 나눈 여러 문단 가능)
    2026-12-31 사용자 요청: 사람인 '경험/활동/교육' 입력용 교육이수내역을 모든 자소서에 첨부."""
    if not path:
        return []
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        print(f"[attach] {path} 없음", file=sys.stderr)
        return []
    items = []
    for block in re.split(r"^### ", text, flags=re.M)[1:]:
        head, _, rest = block.partition("\n")
        fields, body = [], []
        for l in rest.splitlines():
            fm = re.match(r"- ([^:]+):\s*(.*)", l)
            if fm and not body:
                fields.append((fm.group(1).strip(), fm.group(2).strip()))
            elif l.strip() and not l.startswith("<!--"):
                body.append(l.strip())
        items.append({"title": head.strip(), "fields": fields, "body": " ".join(body)})
    return items


def links_html(links):
    """--link '이름|경로' 목록을 브리핑 위쪽 링크 줄로 만든다(예: 공고 회사 비교 페이지)."""
    items = []
    for x in links or ():
        label, _, href = x.partition("|")
        if href:
            items.append(f'<a href="{e(href)}">{e(label)}</a>')
    return f'<section class="card"><h2>함께 보기</h2><p>{" · ".join(items)}</p></section>\n' if items else ""


def attach_html():
    if not ATTACH:
        return ""
    out = ['<div class="attach"><h3>교육이수내역 (첨부)</h3><p class="hint">사람인 이력서 \'경험/활동/교육\' 칸에 그대로 넣는 내용입니다. 모든 자기소개서에 함께 붙입니다.</p>']
    for it in ATTACH:
        rows = "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in it["fields"])
        n = count(it["body"])
        out.append(f'<div class="att"><h4>{e(it["title"])}</h4><table class="kv"><tbody>{rows}</tbody></table>'
                   f'<div class="ans" contenteditable="true" spellcheck="false"><p>{e(it["body"])}</p></div>'
                   f'<p class="hint">활동내용 {n:,}자(공백 포함)</p></div>')
    out.append("</div>")
    return "".join(out)


def render_letter(d, today):
    """공고 하나의 독립 HTML 문서(A4 세로, 편집·인쇄·저장 가능)."""
    m = d["meta"]
    title = f"{m.get('company', '')} 자기소개서"
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
{STYLE}
</head>
<body>
<div class="sheet">
<header><div><div class="eyebrow">{e(m.get("title", ""))}</div><h1 contenteditable="true" spellcheck="false">{e(title)}</h1>
<div class="chips">{chips_of(m)}{dpill(d["left"])}</div></div>
<div class="doc-actions"><button type="button" class="copy-all btn-ghost">전체 답변 복사</button><button type="button" class="print btn-ghost">인쇄 · PDF</button></div></header>
<p class="hint">제목·소제목·답변을 눌러 바로 고칠 수 있습니다. 고친 뒤 브라우저의 '다른 이름으로 저장'(Ctrl+S)으로 HTML 파일을 저장하면 수정 내용이 그대로 남습니다. 인쇄할 때는 공고 정보·기업 개요·기업 분석과 버튼이 빠지고 문항과 답변만 A4에 나옵니다.</p>
{draft_body(d)}
<footer>작성 {e(m.get("written", ""))} · 글자수는 줄바꿈 제외·공백 포함 기준입니다. 제출 전 공고 원문 문항·글자수와 대조하세요.</footer>
</div>
{SCRIPT}
<script>
document.querySelector("button.print").addEventListener("click",function(){{window.print()}});
document.querySelector("button.copy-all").addEventListener("click",function(){{
 var b=this,t=Array.from(document.querySelectorAll(".q:not(.v)")).map(function(q){{return q.querySelector(".qid").innerText+" "+q.querySelector(".qtext").innerText+"\\n"+q.querySelector("h4").innerText+"\\n"+q.querySelector(".ans").innerText.trim()}}).join("\\n\\n");
 try{{navigator.clipboard.writeText(t).then(function(){{b.textContent="복사됨"}},function(){{b.textContent="복사 실패"}})}}catch(x){{b.textContent="복사 실패"}}
}});
</script>
</body>
</html>
'''


EMP_RE = re.compile(r"정규직|계약직|인턴|파견직?|위촉직|프리랜서")


def employment_of(m, posting=None):
    """고용형태: 초안 머리말 employment → 브리핑 공고 employment → 태그 순."""
    for v in (m.get("employment", ""), (posting or {}).get("employment", "")):
        if v.strip() and v.strip() != "기타/미표기":
            return v.strip()
    hit = EMP_RE.search(m.get("tags", ""))
    return hit.group(0) if hit else "미표기"


def company_keys(name):
    """업체명 비교 키: (주)·㈜·주식회사·공백을 빼고, 괄호 속 별칭(예: S-OIL)도 키로 쓴다."""
    n = re.sub(r"\(주\)|㈜|주식회사|\s", "", name or "")
    keys = {re.sub(r"\(.*?\)", "", n)} | set(re.findall(r"\((.*?)\)", n))
    return {k.lower().replace("-", "") for k in keys if k}


def load_postings(paths):
    """채용 브리핑 latest.json 들 → {"url": url → 공고, "starter": 업체 키 → 신입 초봉}."""
    by_url, starter, csn = {}, {}, {}
    for p in paths or []:
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f"[skip] 브리핑 {p} 읽기 실패", file=sys.stderr)
            continue
        for x in data.get("postings", []) if isinstance(data, dict) else []:
            # 신입 채용 브리핑(newgrad/postings.json): starter 가 {pay, basis, url} → extra.starter 문자열로 맞춘다
            ns = x.get("starter")
            if "starter" in x or "employees" in x:
                ex = dict(x.get("extra") or {})
                if isinstance(ns, dict) and ns.get("pay") and not ex.get("starter"):
                    yr = re.match(r"\d{4}", ns.get("basis") or "")
                    ex["starter"] = f"신입 초봉 {ns['pay']}" + (f" ({yr.group()})" if yr else "")
                emp = x.get("employees")
                if isinstance(emp, dict) and emp.get("count"):
                    ex["employees"] = f"직원 {emp['count']}"
                bn = [b.get("label") for b in x.get("benefits") or [] if isinstance(b, dict) and b.get("label")]
                if bn:
                    ex["benefits"] = "복지 " + ", ".join(dict.fromkeys(bn))
                x = {**x, "extra": ex, "_newgrad": True}
            st = ((x.get("extra") or {}).get("starter") or "").strip()
            if x.get("url") and (x["url"] not in by_url or st):
                by_url[x["url"]] = x
            if st:
                for k in company_keys(x.get("company", "")):
                    starter.setdefault(k, st)
            c = ((x.get("extra") or {}).get("csn") or "").strip()
            if c:
                for k in company_keys(x.get("company", "")):
                    csn.setdefault(k, c)
    return {"url": by_url, "starter": starter, "csn": csn}


def pay_of(m, postings):
    """표시용 급여: 공고 기재 연봉 · 신입 초봉 · 직원 수 · 복지. 값은 --briefing 으로 받은 신입 채용 브리핑
    (newgrad/postings.json 의 starter·employees·benefits, 2026-10-25 사용자 요청) 값으로 통일한다 — 같은 공고(url)의 값,
    없으면 같은 업체의 다른 공고 값, 그래도 없으면 '확인 못 함'."""
    pst = postings["url"].get(m.get("url", ""))
    ex = (pst or {}).get("extra") or {}
    # 신입 채용 브리핑 공고는 연봉 칸이 없어 '연봉 미기재'를 붙이지 않고, 직원 수·복지를 함께 보인다(2026-10-25 사용자 요청)
    pay = (ex.get("salary") or ("연봉 미기재" if pst and not pst.get("_newgrad") else "")).strip()
    # 초안 머리말 starter: 는 사용자가 확인해 정한 값이라 브리핑보다 우선한다
    starter = (m.get("starter") or "").strip() or (ex.get("starter") or "").strip() or next(
        (postings["starter"][k] for k in company_keys(m.get("company", "")) if k in postings["starter"]), "")
    return " · ".join(x for x in (pay, starter or "신입 초봉 확인 못 함", ex.get("employees", ""), ex.get("benefits", "")) if x)


def foreign_section(foreign, excluded, postings):
    """외국계 공고 목록 — 자동 작성하지 않고 '작성 요청' 단추로 요청한 공고만 다음 루틴에서 쓴다."""
    rows = []
    for f in foreign or []:
        if f.get("id") in excluded:
            continue
        m = {"company": f.get("company", ""), "url": f.get("url", ""), "title": f.get("title", "")}
        pst = postings["url"].get(m["url"])
        emp = (pst or {}).get("employment") or "정규직"
        chips = "".join(f'<span class="chip">{e(x)}</span>' for x in f.get("tags", []))
        chips += f'<div class="emp"><span class="pill {"ok" if emp.startswith("정규직") else "mute"}">{e(emp)}</span></div>'
        pay = pay_of(m, postings)
        title = (f'<a class="jd" href="{e(m["url"])}" target="_blank" rel="noopener" title="공고 원문 열기">{e(m["title"])}</a>'
                 + (f'<div class="pay">{e(pay)}</div>' if pay else ""))
        rows.append(f'<tr data-id="{e(f["id"])}"><td class="pickcell"><input type="checkbox" class="pick" data-id="{e(f["id"])}" '
                    f'data-company="{e(m["company"])}" data-title="{e(m["title"])}" data-url="{e(m["url"])}" aria-label="{e(m["company"])} 선택"></td>'
                    f'<td>{e(m["company"])}</td><td>{chips}</td><td class="wrap">{title}</td>'
                    f'<td class="num">{e(f.get("deadline_date", ""))}</td><td>{dpill(f.get("days_left"))}</td>'
                    f'<td class="reqcell"><button type="button" class="req" data-id="{e(f["id"])}" data-company="{e(m["company"])}" '
                    f'data-title="{e(m["title"])}" data-url="{e(m["url"])}" disabled>작성 요청</button></td></tr>')
    if not rows:
        return ""
    return ('<section class="card" id="foreign"><h2>외국계 공고 · 요청 시 작성</h2>'
            '<p class="hint" id="reqmsg">외국계 공고는 자동으로 쓰지 않고 목록만 보여 줍니다. <b>작성 요청</b>을 누르면 다음 20:30 리포트에서 초안을 씁니다(마감 5일 전이 아니어도 씀).</p>'
            + FOREIGN_BAR +
            '<div class="scroll"><table><colgroup><col style="width:36px"><col style="width:16%"><col style="width:13%"><col><col style="width:12%"><col style="width:9%"><col style="width:15%"></colgroup>'
            '<thead><tr><th class="pickcell"><input type="checkbox" class="pickall" aria-label="외국계 공고 전체 선택"></th><th>업체</th><th>구분</th><th>공고</th><th>마감일</th><th>남은 기간</th><th>작성</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table></div></section>")


LETTER_DAYS = 3  # 편집용 HTML 보관 일수(오늘 포함)
SNAP_DAYS = 7  # 브리핑 사본 보관 일수(오늘 포함)


SARAMIN_INFO = "https://www.saramin.co.kr/zf_user/company-info/view?csn="


def saramin_info(d, postings=None):
    """사람인 기업정보 주소(2026-10-20 사용자 요청: 업체명을 누르면 그 업체의 사람인 기업정보로 이동,
    형식 https://www.saramin.co.kr/zf_user/company-info/view?csn=…). csn 찾는 순서:
    ① 초안 머리말 csn: ② 채용 브리핑의 같은 공고(url) extra.csn, 없으면 같은 업체의 다른 공고 extra.csn
    ③ 초안 기업 개요·분석에 적힌 사람인 기업정보 주소. 셋 다 없으면 사람인 기업 검색으로 연결한다."""
    m = d["meta"]
    postings = postings or {}
    c = (m.get("csn") or "").strip()
    if not c:
        pst = (postings.get("url") or {}).get(m.get("url", "")) or {}
        c = ((pst.get("extra") or {}).get("csn") or "").strip()
    if not c:
        c = next((postings.get("csn", {})[k] for k in company_keys(m.get("company", "")) if k in postings.get("csn", {})), "")
    if not c:
        blob = json.dumps(d.get("analysis") or "", ensure_ascii=False) + " " + json.dumps(d.get("overview") or "", ensure_ascii=False)
        hit = re.search(r"saramin\.co\.kr/zf_user/company-info/view[\w-]*(?:/csn/|\?csn=)([A-Za-z0-9%=+]+)", blob)
        c = hit.group(1) if hit else ""
    if c:
        return SARAMIN_INFO + c
    name = re.sub(r"\(주\)|㈜|주식회사|\(유\)|\s+", " ", m.get("company", "")).strip()
    return "https://www.saramin.co.kr/zf_user/search/company?searchword=" + urllib.parse.quote(name)


def older_links(d):
    """이전 날짜의 편집용 HTML(지우지 않고 남겨 둔 letters/<id>_YYYY.MM.DD.html) 링크."""
    olds = d.get("older") or []
    if not olds:
        return ""
    def label(p):
        m = re.search(r"_(\d{4}\.\d{2}\.\d{2})\.html$", p)
        return m.group(1) if m else "날짜 없는 이전본"
    links = " · ".join(f'<a href="{e(p)}" target="_blank" rel="noopener">{label(p)}</a>' for p in olds)
    return f'<span class="hint" style="align-self:center">이전 버전: {links}</span>'


def load_history(path):
    """아티팩트에 이미 게시된 파일 경로 목록(한 줄에 하나, 또는 JSON 목록)."""
    if not path:
        return []
    try:
        t = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    try:
        v = json.loads(t)
        return [x if isinstance(x, str) else x.get("path", "") for x in v]
    except ValueError:
        return [x.strip() for x in t.splitlines() if x.strip()]


def render(drafts, today, now, excluded=(), postings=None, foreign=None, links=()):
    postings = postings or {"url": {}, "starter": {}}
    live = [d for d in drafts if (d["left"] is None or d["left"] >= 0) and d["id"] not in excluded]
    new = [d for d in live if d["meta"].get("written") == today.isoformat()]
    live.sort(key=lambda d: (d["left"] if d["left"] is not None else 999, d["meta"].get("company", "")))
    near = min((d["left"] for d in live if d["left"] is not None), default=None)
    tiles = [("오늘 새 초안", len(new), "건"), ("마감 전 초안", len(live), "건"),
             ("가장 가까운 마감", "-" if near is None else ("오늘" if near == 0 else f"D-{near}"), ""),
             ("누적 초안", len(drafts), "건")]
    tiles_html = "".join(f'<div class="tile"><span class="lbl">{e(l)}</span><span class="num">{e(str(v))}<small>{u}</small></span></div>' for l, v, u in tiles)

    rows = []
    for d in live:
        m = d["meta"]
        pst = postings["url"].get(m.get("url", ""))
        emp = employment_of(m, pst)
        chips = "".join(f'<span class="chip">{e(t.strip())}</span>' for t in m.get("tags", "").split(",")
                        if t.strip() and not EMP_RE.fullmatch(t.strip()))
        ecls = "ok" if emp.startswith("정규직") else "warn" if "계약" in emp else "mute"
        chips += f'<div class="emp"><span class="pill {ecls}">{e(emp)}</span></div>'
        pay = d.get("pay") or pay_of(m, postings)
        url = m.get("url", "")
        title_html = ((f'<a class="jd" href="{e(url)}" target="_blank" rel="noopener" title="공고 원문 열기">{e(m.get("title", ""))}</a>'
                       if url.startswith("http") else e(m.get("title", ""))) + (f'<div class="pay">{e(pay)}</div>' if pay else ""))
        badge = '<span class="pill new">NEW</span> ' if d in new else ""
        rows.append(f'<tr data-id="{d["id"]}"><td class="pickcell"><input type="checkbox" class="pick" data-id="{d["id"]}" '
                    f'data-company="{e(m.get("company", ""))}" data-title="{e(m.get("title", ""))}" data-url="{e(m.get("url", ""))}" '
                    f'aria-label="{e(m.get("company", ""))} 선택"></td><td>{badge}<a class="coname" href="{e(d.get("coinfo") or saramin_info(d))}" target="_blank" rel="noopener" title="사람인 기업정보 열기">{e(m.get("company", ""))}</a><div class="coinfo"><a href="#{d["id"]}">초안 보기</a></div></td><td>{chips}</td>'
                    f'<td class="wrap">{title_html}</td><td class="num">{e(m.get("deadline", ""))}</td>'
                    f'<td>{dpill(d["left"])}</td><td class="num">{len(d["questions"])}문항</td></tr>')
    table = (EXCLUDE_BAR + '<div class="scroll"><table><colgroup><col style="width:36px"><col style="width:19%"><col style="width:15%"><col><col style="width:14%">'
             '<col style="width:10%"><col style="width:9%"></colgroup><thead><tr><th class="pickcell"><input type="checkbox" class="pickall" aria-label="전체 선택"></th><th>업체</th><th>구분</th><th>공고</th>'
             '<th>마감일</th><th>남은 기간</th><th>문항</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
             if rows else '<p class="empty">마감 전 초안이 없습니다. 관심 기업 정규직 공고가 마감 5일 전이 되면 여기에 초안이 추가됩니다.</p>')

    cards = []
    for d in live:
        m = d["meta"]
        open_attr = " open" if d in new or len(live) <= 3 else ""
        cards.append(f'''<details class="draft" id="{d["id"]}"{open_attr}>
<summary><span class="co">{e(m.get("company", ""))}</span>{chips_of(m)}{dpill(d["left"])}<span class="ttl">{e(m.get("title", ""))}</span></summary>
<div class="body">
<div class="doc-actions" style="margin-top:12px"><a class="btn-ghost" href="{d.get("letter") or f"letters/{d['id']}.html"}" target="_blank" rel="noopener">편집용 HTML 열기</a><a class="btn-ghost" href="{e(d.get("coinfo") or saramin_info(d))}" target="_blank" rel="noopener">기업정보(사람인)</a>{older_links(d)}</div>
{draft_body(d)}
</div></details>''')

    return PAGE.format(style=STYLE, script=SCRIPT + SAVE_SCRIPT + EXCLUDE_SCRIPT + REQUEST_SCRIPT, foreign=foreign_section(foreign, excluded, postings), date=f"{today:%Y-%m-%d}", weekday="월화수목금토일"[today.weekday()], gen=f"{now:%Y-%m-%d %H:%M}",
                       tiles=tiles_html, table=table, cards="".join(cards) or "", links=links_html(links))


STYLE = r"""<style>
/* 레이아웃: A4 세로 폭 한 장 — 요약 타일 → 마감순 표 → 공고별 초안(펼침, 문항 카드 편집) */
:root{
 --primary:#0F6FFF;--primary-hover:#0E65E8;--canvas:#EEF1F5;--surface:#FFFFFF;--alt1:#F2F3F6;--alt2:#E2E4E9;
 --strong:#000000;--text:#1C1C1C;--sub:#303030;--cap:#737373;--border:#E2E4E9;--border-strong:#CCD0D6;--divider:#E9EBEF;
 --ok:#15B874;--warn:#FFA833;--err:#E63B3B;--ok-bg:#E5F7EF;--warn-bg:#FFF3E0;--err-bg:#FDEBEB;--pri-bg:#E7F0FF;
 --font:"Pretendard Variable","Pretendard","Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic","Segoe UI",Roboto,sans-serif;
 --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
 --primary:#3F8CFF;--primary-hover:#0F6FFF;--canvas:#15171C;--surface:#1D1F24;--alt1:#282B33;--alt2:#333741;
 --strong:#FFFFFF;--text:#EBECED;--sub:#C4C4C4;--cap:#8A8A8A;--border:#333741;--border-strong:#4A505F;--divider:#282B33;
 --ok:#44C690;--warn:#FFB95C;--err:#EB5E5E;--ok-bg:#16332A;--warn-bg:#3A2E1A;--err-bg:#3A1F22;--pri-bg:#1A2B47;color-scheme:dark}}
:root[data-theme="dark"]{
 --primary:#3F8CFF;--primary-hover:#0F6FFF;--canvas:#15171C;--surface:#1D1F24;--alt1:#282B33;--alt2:#333741;
 --strong:#FFFFFF;--text:#EBECED;--sub:#C4C4C4;--cap:#8A8A8A;--border:#333741;--border-strong:#4A505F;--divider:#282B33;
 --ok:#44C690;--warn:#FFB95C;--err:#EB5E5E;--ok-bg:#16332A;--warn-bg:#3A2E1A;--err-bg:#3A1F22;--pri-bg:#1A2B47;color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--canvas);color:var(--text);font-family:var(--font);font-size:15px;line-height:1.65;padding-inline:16px;padding-block:24px 48px}
.sheet{max-width:210mm;margin:0 auto;display:flex;flex-direction:column;gap:20px}
a{color:var(--primary)} a:focus-visible,button:focus-visible,summary:focus-visible,[contenteditable]:focus-visible{outline:2px solid var(--primary);outline-offset:2px}
header{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px 16px;border-bottom:2px solid var(--strong);padding-bottom:12px}
.eyebrow{font-size:12px;font-weight:600;letter-spacing:.08em;color:var(--primary)}
h1{font-size:28px;font-weight:700;color:var(--strong);margin:2px 0 0;text-wrap:balance}
.gen{font-size:12px;color:var(--cap);font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.tile{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 14px;display:flex;flex-direction:column;gap:2px}
.tile .lbl{font-size:12px;font-weight:600;color:var(--cap)}
.tile .num{font-size:28px;font-weight:700;color:var(--strong);font-variant-numeric:tabular-nums;line-height:1.2}
.tile small{font-size:13px;font-weight:600;color:var(--sub);margin-left:2px}
section.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:16px}
h2{font-size:18px;font-weight:700;color:var(--strong);margin:0 0 10px}
h3{font-size:14px;font-weight:700;color:var(--strong);margin:14px 0 6px}
.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:13px}
th,td{text-align:left;padding:8px;border-bottom:1px solid var(--divider);vertical-align:top;overflow-wrap:anywhere}
thead th{font-size:12px;font-weight:600;color:var(--cap);background:var(--alt1)}
.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.scroll table{min-width:640px}
.pill,.chip{display:inline-block;font-size:11px;font-weight:600;border-radius:9999px;padding:1px 8px;margin:1px 4px 1px 0;white-space:nowrap}
.chip{background:var(--alt1);color:var(--sub);border:1px solid var(--border)}
.pill{background:var(--alt1);color:var(--sub)} .pill.ok{background:var(--ok-bg);color:var(--ok)} .pill.warn{background:var(--warn-bg);color:var(--warn)}
.pill.err{background:var(--err-bg);color:var(--err)} .pill.new{background:var(--primary);color:var(--surface)} .pill.mute{color:var(--cap)}
.empty{color:var(--cap);margin:0}
.rules{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:0;padding:0;list-style:none;font-size:13px}
.rules li{background:var(--alt1);border-radius:8px;padding:8px 10px;color:var(--sub)} .rules b{color:var(--strong)}
.draft{background:var(--surface);border:1px solid var(--border);border-radius:12px}
.draft summary{cursor:pointer;padding:14px 16px;display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;list-style:none}
.draft summary::-webkit-details-marker{display:none}
.draft summary::before{content:"";width:8px;height:8px;border-right:2px solid var(--cap);border-bottom:2px solid var(--cap);transform:rotate(-45deg);margin-right:6px;transition:transform .15s}
.draft[open] summary::before{transform:rotate(45deg)}
.co{font-size:18px;font-weight:700;color:var(--strong);margin-right:4px}
.ttl{flex-basis:100%;font-size:13px;color:var(--sub);padding-left:20px}
.draft .body{padding:0 16px 16px;border-top:1px solid var(--divider)}
.attach{margin-top:18px;border-top:1px solid var(--divider);padding-top:12px} .att{margin-top:10px}
.kv{margin-top:12px} .kv th{width:120px;font-size:12px;color:var(--cap);font-weight:600;background:var(--alt1)}
.facts{margin:0;padding-left:18px;font-size:13px;color:var(--sub);display:flex;flex-direction:column;gap:4px}
.q{margin-top:16px;border:1px solid var(--border);border-radius:12px;overflow:hidden}
.qhead{display:flex;gap:10px;align-items:flex-start;background:var(--alt1);padding:10px 12px}
.qid{font-size:12px;font-weight:700;color:var(--surface);background:var(--primary);border-radius:8px;padding:2px 8px;flex:none}
.qtext{margin:0;font-size:13px;font-weight:600;color:var(--sub);min-width:0}
.q h4{margin:12px 14px 4px;font-size:16px;font-weight:700;color:var(--strong)}
.ans{padding:4px 14px 8px;font-size:15px;color:var(--text);max-width:68ch}
.ans p{margin:0 0 10px}
.tech{margin:0;padding:6px 12px;font-size:12px;font-weight:600;color:var(--primary);background:var(--pri-bg);border-bottom:1px solid var(--divider)}
.vhead{margin-top:28px;padding-top:14px;border-top:2px solid var(--border)} .vhead h3{margin:0 0 4px}
.q.v .qid{background:var(--sub)}
.q.v .ans p[data-k]::before{content:attr(data-k);display:inline-block;margin-right:6px;padding:0 6px;border-radius:6px;font-size:11px;font-weight:700;line-height:18px;color:var(--primary);border:1px solid var(--border-strong);vertical-align:1px}
.qfoot{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:10px 14px;border-top:1px solid var(--divider)}
.meter{flex:1 1 120px;height:6px;background:var(--alt2);border-radius:9999px;overflow:hidden}
.meter i{display:block;height:100%;background:var(--primary)}
.q.over .meter i{background:var(--err)} .q.low .meter i{background:var(--warn)}
.cnt{font-size:13px;color:var(--cap);font-variant-numeric:tabular-nums} .cnt b{color:var(--strong)}
.state{font-size:12px;font-weight:600} .q.ok .state{color:var(--ok)} .q.over .state{color:var(--err)} .q.low .state{color:var(--warn)}
button.copy{font:600 13px var(--font);color:var(--surface);background:var(--primary);border:0;border-radius:8px;padding:7px 14px;cursor:pointer;min-height:36px}
button.copy:hover{background:var(--primary-hover)}
details.diff{border-top:1px solid var(--divider);padding:8px 14px 12px;font-size:14px} details.diff[hidden]{display:none}
details.diff summary{cursor:pointer;font-size:13px;font-weight:600;color:var(--primary)} details.diff .dsub{margin:8px 0 4px;font-size:13px;color:var(--cap)}
details.diff .dbody{line-height:1.8;color:var(--text);max-width:68ch} details.diff del{background:color-mix(in srgb,var(--err) 14%,transparent);color:var(--err);text-decoration:line-through}
details.diff ins{background:color-mix(in srgb,var(--ok) 16%,transparent);color:var(--strong);text-decoration:none;font-weight:600}
button.save{font:600 13px var(--font);color:var(--primary);background:var(--surface);border:1px solid var(--border-strong);border-radius:8px;padding:7px 14px;cursor:pointer;min-height:36px}
button.save:hover{border-color:var(--primary)} button.save.clean{color:var(--ok)} button.save:disabled{opacity:.6;cursor:wait} button.save[hidden]{display:none}
footer{font-size:12px;color:var(--cap)}
@media (max-width:640px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.rules{grid-template-columns:1fr}h1{font-size:24px}.kv th{width:88px}}
.doc-actions{display:flex;flex-wrap:wrap;gap:8px}
.doc-actions a,.doc-actions button{font:600 13px var(--font);border-radius:8px;padding:7px 14px;min-height:36px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center}
.btn-ghost{color:var(--primary);background:var(--surface);border:1px solid var(--border-strong)}
.hint{font-size:12px;color:var(--cap);margin:0}
.chips{margin-top:6px}
.coinfo{margin-top:2px;font-size:12px} .coinfo a{color:var(--cap);text-decoration:underline;text-underline-offset:2px} .coinfo a:hover{color:var(--primary)} a.coname{color:var(--text);text-decoration:underline;text-decoration-color:var(--border-strong);text-underline-offset:3px} a.coname:hover{color:var(--primary)} a.coname::after{content:" ↗";font-size:11px;color:var(--cap)}
a.jd{color:var(--text);text-decoration:underline;text-decoration-color:var(--border-strong);text-underline-offset:3px} a.jd:hover{color:var(--primary);text-decoration-color:var(--primary)} a.jd::after{content:" ↗";font-size:11px;color:var(--cap)}
.emp{margin-top:4px} td .chip,.emp .pill{white-space:normal;max-width:100%} .pay{margin-top:4px;font-size:12px;color:var(--cap);font-variant-numeric:tabular-nums}
@media print{@page{size:A4 portrait;margin:14mm}body{background:#fff;padding:0}.ref,.doc-actions,button.copy,button.save,details.diff,.state,.meter,.hint,.tech{display:none!important}
.q{break-inside:avoid;border-color:#ccc}.sheet{max-width:none}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
.xbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:0 0 10px}
.xbar[hidden]{display:none}
.xbar button{font:600 13px var(--font);border-radius:8px;padding:6px 12px;min-height:34px;cursor:pointer;border:1px solid var(--border-strong);background:var(--surface);color:var(--sub)}
.xbar button.danger{background:var(--err);border-color:var(--err);color:#fff}
.xbar button:disabled{opacity:.45;cursor:not-allowed}
.xbar .msg{font-size:12px;color:var(--cap)}
.pickcell{width:36px;text-align:center} .pickcell input{width:16px;height:16px;cursor:pointer;accent-color:var(--primary)}
.xlist{margin:8px 0 0;font-size:13px;color:var(--sub)} .xlist summary{cursor:pointer;color:var(--cap);font-size:12px}
.xlist ul{margin:6px 0 0;padding-left:18px} .xlist li{margin:2px 0} .xlist button{margin-left:6px;font:600 12px var(--font);border:1px solid var(--border-strong);background:var(--surface);color:var(--primary);border-radius:6px;padding:1px 8px;cursor:pointer}
tr.gone,.draft.gone{display:none}
button.req{font:600 12px var(--font);border-radius:8px;padding:6px 10px;min-height:32px;cursor:pointer;border:1px solid var(--primary);background:var(--surface);color:var(--primary);white-space:nowrap}
button.req.on{background:var(--primary);color:var(--surface)} button.req:disabled{opacity:.45;cursor:not-allowed}
@media print{#foreign{display:none!important}}
@media print{.xbar,.xlist,.pickcell{display:none!important}}
</style>"""

SCRIPT = r"""<script>
(function(){
 function len(t){return t.replace(/\n/g,"").length}
 // 당초 초안(data-orig)과 지금 답변을 어절 단위로 비교해 지운 말은 취소선, 새로 쓴 말은 굵게
 function toks(t){return t.split(/(\s+)/).filter(function(x){return x!==""})}
 function esc(t){return t.replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function diff(q,a){var box=q.querySelector("details.diff");if(!box)return;
  var o=(q.dataset.orig||"").trim(),n=text(a),h=q.querySelector("h4"),os=q.dataset.osub||"",ns=raw(h).trim().replace(/^\[|\]$/g,"");
  if(o===n&&os===ns){box.hidden=true;return}
  var A=toks(o),B=toks(n),la=A.length,lb=B.length,L=[];for(var i=0;i<=la;i++){L.push(new Uint16Array(lb+1))}
  for(i=la-1;i>=0;i--)for(var j=lb-1;j>=0;j--)L[i][j]=A[i]===B[j]?L[i+1][j+1]+1:Math.max(L[i+1][j],L[i][j+1]);
  var out=[],cnt=0,mode="",buf="",last="";function flush(){if(buf){out.push(mode?"<"+mode+">"+esc(buf)+"</"+mode+">":esc(buf));if(mode&&!(mode==="ins"&&last==="del"))cnt++;last=mode}buf=""}
  function put(m,t){if(m!==mode&&!(/^\s+$/.test(t)&&mode)){flush();mode=m}buf+=t}
  i=0;j=0;while(i<la||j<lb){if(i<la&&j<lb&&A[i]===B[j]){put("",A[i]);i++;j++}else if(j<lb&&(i>=la||L[i][j+1]>L[i+1][j])){put("ins",B[j]);j++}else{put("del",A[i]);i++}}
  flush();
  box.querySelector(".dbody").innerHTML=out.join("").replace(/\n\n/g,"<br><br>");
  box.querySelector(".dsub").textContent=os===ns?"":"소제목: ["+os+"] → ["+ns+"]";
  box.querySelector("summary b").textContent=cnt+(os===ns?0:1);box.hidden=false}
 function raw(e){return e.innerText||e.textContent||""}  // 접힌 <details> 안에서는 innerText 가 빈 문자열
 function text(el){return Array.from(el.querySelectorAll("p")).map(function(p){return raw(p).trim()}).filter(Boolean).join("\n\n")||raw(el).trim()}
 document.querySelectorAll(".q").forEach(function(q,i){
  var a=q.querySelector(".ans"),lim=+a.dataset.limit,key="cl:"+(q.closest(".draft")||{}).id+":"+i;
  try{var s=localStorage.getItem(key);if(s)a.innerHTML=s}catch(e){}
  function upd(){diff(q,a);var n=len(text(a)),r=n/lim;q.querySelector(".cnt b").textContent=n.toLocaleString();
   q.querySelector(".meter i").style.width=Math.min(100,r*100)+"%";q.classList.remove("ok","low","over");
   var st=q.querySelector(".state");if(r>1){q.classList.add("over");st.textContent="초과 "+(n-lim)+"자"}else if(r>=.8){q.classList.add("ok");st.textContent="적정"}else{q.classList.add("low");st.textContent="부족"}}
  a.addEventListener("input",function(){upd();try{localStorage.setItem(key,a.innerHTML)}catch(e){}});upd();q._upd=upd;
  var dd=q.closest("details");if(dd)dd.addEventListener("toggle",function(){if(dd.open)upd()});
  q.querySelector("h4").addEventListener("input",function(){diff(q,a)});
  var b=q.querySelector("button.copy");b.addEventListener("click",function(){var t=text(a);
   function done(){b.textContent="복사됨";setTimeout(function(){b.textContent="답변 복사"},1500)}
   function sel(){var r=document.createRange();r.selectNodeContents(a);var s=getSelection();s.removeAllRanges();s.addRange(r);b.textContent="선택됨 · Ctrl+C"}
   try{navigator.clipboard.writeText(t).then(done,sel)}catch(e){sel()}});
 });
})();
</script>"""

# 답변 저장은 아티팩트 db 의 answers 컬렉션(문서 id = 초안id_문항순번)에 둔다. 페이지를 열 때 저장본을
# 생성된 답변 위에 덮어 보여 주므로, 루틴이 페이지를 다시 만들어도 사용자가 고친 답변이 유지된다.
# 저장하지 않은 수정(localStorage)이 있으면 그것을 먼저 보여 주고 단추에 '저장 안 됨'을 표시한다.
SAVE_SCRIPT = r"""<script>
(async function(){
 if(!window.claude||!claude.use)return;
 var db=null;try{db=await claude.use("db")}catch(e){}
 if(!db)return;
 var col=db.collection("answers"),saved={};
 try{(await col.get()).docs.forEach(function(d){saved[d.id]=d.data()||{}})}catch(e){}
 function stamp(t){var d=new Date(t);if(isNaN(d))return"";function z(n){return(n<10?"0":"")+n}return(d.getMonth()+1)+"/"+d.getDate()+" "+z(d.getHours())+":"+z(d.getMinutes())}
 document.querySelectorAll("details.draft").forEach(function(dd){
  dd.querySelectorAll(".q").forEach(function(q,i){
   var a=q.querySelector(".ans"),h=q.querySelector("h4"),b=q.querySelector("button.save"),id=dd.id+"_"+(q.dataset.key||i),key="cl:"+dd.id+":"+i,v=saved[id];
   if(!b)return;
   var local=null;try{local=localStorage.getItem(key)}catch(e){}
   function clean(t){b.classList.add("clean");b.textContent="저장됨"+(t?" · "+stamp(t):"");b.title="다시 고치면 '답변 저장'으로 바뀝니다"}
   function dirty(){b.classList.remove("clean");b.textContent="답변 저장";b.title="고친 답변을 이 페이지에 저장"}
   if(v&&v.html&&local==null){a.innerHTML=v.html;if(v.sub)h.innerHTML=v.sub;if(q._upd)q._upd();clean(v.at)}
   else if(local!=null){dirty();b.textContent="답변 저장 · 저장 안 됨"}
   else dirty();
   b.hidden=false;
   a.addEventListener("input",dirty);h.addEventListener("input",dirty);
   b.addEventListener("click",async function(){
    b.disabled=true;b.textContent="저장 중…";var at=new Date().toISOString();
    try{await col.doc(id).set({draft:dd.id,q:q.dataset.key||i,sub:h.innerHTML,html:a.innerHTML,at:at});
     try{localStorage.removeItem(key)}catch(e){}
     clean(at);
    }catch(e){b.classList.remove("clean");b.textContent="저장 실패 · 다시 시도";b.title=String(e&&(e.code||e.message)||"오류")}
    b.disabled=false;
   });
  });
 });
})();
</script>"""

FOREIGN_BAR = ('<div class="xbar" id="fbar" hidden><button type="button" class="danger" id="fdel" disabled>선택 삭제</button>'
               '<span id="fask" hidden><button type="button" class="danger" id="fok">제외 확정</button> <button type="button" id="fno">취소</button></span>'
               '<span class="msg" id="fmsg">체크한 외국계 공고는 이 목록에서 빠지고 다음 리포트부터 나오지 않습니다(되돌리기는 위 \'제외한 공고\'에서).</span></div>')

EXCLUDE_BAR = ('<div class="xbar" id="xbar" hidden><button type="button" class="danger" id="xdel" disabled>선택 삭제</button>'
               '<span id="xask" hidden><button type="button" class="danger" id="xok">제외 확정</button> <button type="button" id="xno">취소</button></span>'
               '<span class="msg" id="xmsg">체크한 공고는 이 목록에서 빠지고 다음 리포트부터 제외됩니다.</span></div>'
               '<details class="xlist" id="xlist" hidden><summary>제외한 공고 <b id="xcnt">0</b>건 · 되돌리기</summary><ul id="xul"></ul></details>')

# 제외 목록은 아티팩트 db 의 excluded 컬렉션(문서 id = 초안 id)에 둔다. 매일 루틴이 이 컬렉션을 읽어
# drafts/excluded.json 으로 내려받고 cover_letters.py·cover_brief.py 에 --exclude 로 넘긴다.
EXCLUDE_SCRIPT = r"""<script>
(async function(){
 if(!window.claude||!claude.use)return;
 var db=null;try{db=await claude.use("db")}catch(e){}
 if(!db)return;
 var col=db.collection("excluded"),ul=document.getElementById("xul"),list=document.getElementById("xlist"),cnt=document.getElementById("xcnt");
 // 마감순 초안 표(x)와 외국계 공고 표(f)가 같은 제외 목록을 쓴다 — 표마다 체크박스·선택 삭제 단추가 따로 있다
 var groups=[];
 function group(p,scope,boxSel){
  var bar=document.getElementById(p+"bar");if(!bar)return null;
  var g={bar:bar,del:document.getElementById(p+"del"),msg:document.getElementById(p+"msg"),ask:document.getElementById(p+"ask"),
   ok:document.getElementById(p+"ok"),no:document.getElementById(p+"no"),all:scope.querySelector(".pickall"),pending:[]};
  g.hint=g.msg.textContent;g.picks=function(){return Array.from(scope.querySelectorAll(boxSel))};
  g.live=function(){return g.picks().filter(function(c){return c.checked&&!c.closest("tr").classList.contains("gone")})};
  g.sync=function(){var n=g.live().length;g.del.disabled=!n;g.del.textContent=n?"선택 삭제 ("+n+")":"선택 삭제"};
  bar.hidden=false;
  scope.addEventListener("change",function(ev){
   if(ev.target===g.all){g.picks().forEach(function(c){if(!c.closest("tr").classList.contains("gone"))c.checked=g.all.checked})}
   if(ev.target===g.all||ev.target.matches&&ev.target.matches(boxSel))g.sync()});
  g.del.addEventListener("click",function(){var sel=g.live();if(!sel.length)return;
   g.pending=sel;g.del.hidden=true;g.ask.hidden=false;g.msg.textContent=sel.length+"건을 다음 리포트부터 제외할까요?"});
  g.no.addEventListener("click",function(){g.pending=[];g.ask.hidden=true;g.del.hidden=false;g.msg.textContent=g.hint;g.sync()});
  g.ok.addEventListener("click",async function(){
   var sel=g.pending;g.pending=[];if(!sel.length)return;
   g.ok.disabled=g.no.disabled=true;g.msg.textContent="저장 중…";
   try{for(var i=0;i<sel.length;i++){var c=sel[i];
     await col.doc(c.dataset.id).set({company:c.dataset.company,title:c.dataset.title,url:c.dataset.url,at:new Date().toISOString()})}
    g.msg.textContent=sel.length+"건을 제외했습니다. 다음 리포트부터 나오지 않습니다.";
   }catch(e){g.msg.textContent="저장하지 못했습니다("+(e&&(e.code||e.message)||"오류")+"). 편집 권한이 있는 계정으로 열었는지 확인해 주세요."}
   g.ok.disabled=g.no.disabled=false;g.ask.hidden=true;g.del.hidden=false;g.sync()});
  groups.push(g);return g}
 var main=document.getElementById("xbar");
 if(main)group("x",main.closest("section"),"input.pick");
 var fs=document.getElementById("foreign");
 if(fs)group("f",fs,"input.pick");
 if(!groups.length)return;
 col.onSnapshot(function(snap){
  var ids={};ul.textContent="";
  snap.docs.forEach(function(d){var v=d.data()||{};ids[d.id]=1;
   var li=document.createElement("li");li.textContent=(v.company||d.id)+" — "+(v.title||"");
   var b=document.createElement("button");b.type="button";b.textContent="되돌리기";
   b.addEventListener("click",async function(){b.disabled=true;try{await col.doc(d.id).delete()}catch(e){b.disabled=false}});
   li.appendChild(b);ul.appendChild(li)});
  document.querySelectorAll("tr[data-id]").forEach(function(tr){tr.classList.toggle("gone",!!ids[tr.dataset.id]);
   if(ids[tr.dataset.id]){var c=tr.querySelector("input.pick");if(c)c.checked=false}});
  document.querySelectorAll("details.draft").forEach(function(dd){dd.classList.toggle("gone",!!ids[dd.id])});
  var n=snap.docs.length;cnt.textContent=n;list.hidden=!n;groups.forEach(function(g){g.sync()});
 },function(){groups.forEach(function(g){g.msg.textContent="제외 목록을 불러오지 못했습니다."})});
})();
</script>"""

# 외국계 작성 요청은 아티팩트 db 의 requested 컬렉션(문서 id = 초안 id)에 둔다. 매일 루틴이 읽어
# cover_letters.py --requested 로 넘기면 그 공고만 초안을 쓴다. 요청 취소는 문서 삭제.
REQUEST_SCRIPT = r"""<script>
(async function(){
 var btns=Array.from(document.querySelectorAll("button.req"));
 if(!btns.length||!window.claude||!claude.use)return;
 var db=null;try{db=await claude.use("db")}catch(e){}
 if(!db)return;
 var col=db.collection("requested"),msg=document.getElementById("reqmsg"),hint=msg?msg.innerHTML:"",req={};
 function paint(){btns.forEach(function(b){var on=!!req[b.dataset.id];b.disabled=false;
  b.classList.toggle("on",on);b.textContent=on?"요청됨 · 취소":"작성 요청";
  b.setAttribute("aria-pressed",on?"true":"false")})}
 btns.forEach(function(b){b.addEventListener("click",async function(){
  var id=b.dataset.id;b.disabled=true;
  try{if(req[id]){await col.doc(id).delete()}
   else{await col.doc(id).set({company:b.dataset.company,title:b.dataset.title,url:b.dataset.url,at:new Date().toISOString()})}
   if(msg)msg.innerHTML=hint}
  catch(e){if(msg)msg.textContent="저장하지 못했습니다("+(e&&(e.code||e.message)||"오류")+"). 편집 권한이 있는 계정으로 열었는지 확인해 주세요.";b.disabled=false}
 })});
 col.onSnapshot(function(snap){req={};snap.docs.forEach(function(d){req[d.id]=1});paint()},
  function(){if(msg)msg.textContent="작성 요청 목록을 불러오지 못했습니다."});
})();
</script>"""

PAGE = """<title>자기소개서 일일 브리핑</title>
{style}
<div class="sheet">
<header><div><div class="eyebrow">안전관리자 · 정규직 · 마감 5일 전 자동 작성</div><h1>자기소개서 일일 브리핑</h1></div>
<div class="gen">{date} ({weekday}) · 생성 {gen} KST</div></header>
<div class="tiles">{tiles}</div>
{links}<section class="card"><h2>마감순 초안</h2>{table}</section>
{foreign}
<section class="card"><h2>제출 전 확인</h2><ul class="rules">
<li><b>문항·글자수</b> 공고 원문과 대조 (추정 문항이면 교체)</li>
<li><b>수상 표현</b> 논문 수상은 확정 문안대로만</li>
<li><b>자격</b> 산업안전기사 2026년 12월 18일 취득 · ISO 45001 국제심사원 과정 수료증·합격증 2026년 12월 30일 받음 · NEBOSH는 '취득 준비 중'</li>
<li><b>필수 포함</b> AI 교육 5건 · 해외 안전 교육 15건</li>
<li><b>웹사이트</b> e-safety.vercel.app 표기</li>
<li><b>기업 개요·분석</b> DART 사업보고서 · 최근 1년 안전·AI 기사(없으면 주요 기사)</li>
</ul></section>
{cards}
<footer>답변은 바로 고칠 수 있고, 글자수(줄바꿈 제외·공백 포함)는 입력하면서 다시 셉니다. 고친 뒤 '답변 저장'을 누르면 이 페이지에 저장돼 다른 기기와 다음 리포트에서도 그대로 보입니다(누르기 전에는 이 브라우저에만 임시로 남음). 저장한 답변은 '당초 초안과 비교'로 바뀐 곳을 보여 주고, 다음 리포트부터 다른 회사 초안을 쓸 때 고친 경향을 반영합니다.</footer>
</div>
{script}
"""


def load_json_list(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")) if path else []
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def html_text(h):
    """저장된 답변 HTML → 문단 텍스트(문단 사이 빈 줄)."""
    h = re.sub(r"(?i)<br\s*/?>", "\n", h or "")
    h = re.sub(r"(?i)</(p|div)>", "\n\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", "", h)).replace("\xa0", " ")
    paras = [re.sub(r"[ \t]+", " ", p).strip() for p in re.split(r"\n\s*\n", t)]
    return "\n\n".join(p for p in paras if p)


def load_answers(path):
    """아티팩트 db answers 컬렉션 → {초안id_문항순번: {sub, text, at}}.
    JSON 파일(목록) 또는 ArtifactData list out_dir 로 받은 폴더(<문서id>.json)를 읽는다."""
    if not path:
        return {}
    p = Path(path)
    items = []
    try:
        if p.is_dir():
            for f in sorted(p.glob("*.json")):
                d = json.loads(f.read_text(encoding="utf-8"))
                items.append((d.get("id") or f.stem, d))
        else:
            data = json.loads(p.read_text(encoding="utf-8"))
            for d in data if isinstance(data, list) else []:
                items.append((d.get("id") or d.get("doc_id"), d))
    except (OSError, ValueError):
        return {}
    out = {}
    for k, d in items:
        v = d.get("data") if isinstance(d.get("data"), dict) else d
        if k and v.get("html"):
            out[k] = {"sub": html_text(v.get("sub", "")).strip("[] "), "text": html_text(v["html"]), "at": v.get("at", "")}
    return out


def apply_answers(drafts, answers):
    """저장된 답변으로 문항을 바꾸고 당초 초안은 orig/orig_sub 로 남긴다. 바꾼 문항 수를 돌려준다."""
    n = 0
    for d in drafts:
        for i, q in enumerate(d["questions"]):
            v = answers.get(f"{d['id']}_{d['meta'].get('answer_set', '')}{i}")
            if v and v["text"]:
                q["orig"], q["orig_sub"] = q["answer"], q["sub"]
                q["answer"], q["sub"] = v["text"], v["sub"] or q["sub"]
                n += 1
        for k, q in enumerate(d["meta"].get("variants") or []):
            v = answers.get(f"{d['id']}_v{k}")
            if v and v["text"]:
                # 저장본 HTML 에서 문단 표시(data-k)는 빠지므로 문단 순서대로 다시 붙인다
                q["orig"], q["orig_sub"] = q["answer"], q["sub"]
                q["answer"], q["sub"] = v["text"], v["sub"] or q["sub"]
                n += 1
    return n


def load_excluded(path):
    """제외 목록 JSON → 초안 id 집합. 파일이 없거나 깨졌으면 빈 집합."""
    if not path:
        return set()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if isinstance(data, dict):
        data = data.get("excluded") or data.get("docs") or list(data.values())
    out = set()
    for x in data or []:
        if isinstance(x, str):
            out.add(x)
        elif isinstance(x, dict) and (x.get("id") or x.get("doc_id")):
            out.add(x.get("id") or x.get("doc_id"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", default="drafts")
    ap.add_argument("--out", default="index.html")
    ap.add_argument("--today")
    ap.add_argument("--foreign", help="외국계 공고 목록 JSON(cover_letters.py --foreign-out) — 요청 시 작성 표")
    ap.add_argument("--briefing", action="append", help="채용 브리핑 latest.json(초봉·고용형태 조회용, 여러 번 가능)")
    ap.add_argument("--exclude", help="제외 목록 JSON(아티팩트 db excluded 컬렉션을 내려받은 것: id 목록 또는 {id,...} 목록)")
    ap.add_argument("--stamp", help="편집용 HTML 파일명 날짜(기본 오늘 KST, YYYY.MM.DD) — letters/<id>_<stamp>.html")
    ap.add_argument("--history", help="아티팩트에 이미 있는 파일 경로 목록(줄마다 하나 또는 JSON) — 이전 날짜 편집용 HTML 링크 표시")
    ap.add_argument("--expired-out", help="보관 기간(7일)이 지난 briefing_*.html 경로를 적을 파일 — 게시할 때 null 로 지움")
    ap.add_argument("--only-briefing", action="store_true", help="신입 채용 브리핑(--briefing)에 지금 있는 공고의 초안만 화면에 보인다(2027-01-02 사용자 지침)")
    ap.add_argument("--exclude-jobs", action="append", help="신입 채용 브리핑 db excluded 를 내려받은 JSON(문서마다 url) — --only-briefing 과 함께 그 공고 초안을 숨긴다")
    ap.add_argument("--link", action="append", help="브리핑 위쪽에 넣을 링크 '이름|경로'(여러 번 가능, 예: '공고 회사 비교|compare.html')")
    ap.add_argument("--attach", help="모든 자소서 끝에 붙일 첨부 md(교육이수내역 등, 예: archive/10_education.md)")
    ap.add_argument("--answers", help="저장된 답변(아티팩트 db answers 컬렉션: JSON 목록 또는 문서별 JSON 폴더) — 당초 초안과 비교해 표시")
    args = ap.parse_args()
    ATTACH[:] = load_attach(args.attach)
    now = dt.datetime.now(KST)
    today = dt.date.fromisoformat(args.today) if args.today else now.date()
    root = Path(args.drafts)
    try:
        index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = []
    drafts = []
    for item in index:
        f = root / Path(item["file"]).name
        if not f.exists():
            print(f"[skip] {f} 없음", file=sys.stderr)
            continue
        meta, analysis, questions = parse_draft(f.read_text(encoding="utf-8"))
        drafts.append({"id": Path(item["file"]).stem.split("_")[-1], "meta": meta, "analysis": analysis,
                       "questions": questions, "left": d_left(meta.get("deadline", ""), today)})
    stamp = args.stamp or f"{today:%Y.%m.%d}"
    history = load_history(args.history)
    excluded = load_excluded(args.exclude)
    # 2027-01-02 사용자 지침: 화면에는 신입 채용 브리핑(--briefing postings.json)에 지금 있는 업체 공고만 보인다.
    # 브리핑에서 빠진 공고와 그 브리핑에서 제외 확정된 공고(--exclude-jobs, 문서마다 url)의 초안은 숨긴다(지우지는 않음).
    if args.only_briefing:
        live_urls = set()
        for p in args.briefing or []:
            try:
                live_urls |= {x.get("url") for x in json.loads(Path(p).read_text(encoding="utf-8")).get("postings", [])}
            except (OSError, ValueError, AttributeError):
                pass
        gone = set()
        for path in args.exclude_jobs or []:
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            gone |= {x.get("url") if isinstance(x, dict) else x for x in (data or [])}
        if live_urls:
            excluded |= {d["id"] for d in drafts if d["meta"].get("url") not in live_urls or d["meta"].get("url") in gone}
    # 보관 기간(2026-10-18 사용자 요청): 편집용 HTML 은 최근 3일(오늘 포함), 브리핑 사본은 최근 7일.
    # 화면에 보이는 초안(제외 안 됨, 마감 전)만 오늘 편집용 HTML 을 만든다(아티팩트 파일 512개 한도).
    keep_letter = f"{today - dt.timedelta(days=LETTER_DAYS - 1):%Y.%m.%d}"
    def letter_date(p):
        m = re.search(r"_(\d{4}\.\d{2}\.\d{2})\.html$", p)
        return m.group(1) if m else ""
    shown_ids = {d["id"] for d in drafts if (d["left"] is None or d["left"] >= 0) and d["id"] not in excluded}
    for d in drafts:
        d["letter"] = f"letters/{d['id']}_{stamp}.html"
        olds = [p for p in history if p != d["letter"] and letter_date(p) >= keep_letter
                and re.fullmatch(rf"letters/{d['id']}_\d{{4}}\.\d{{2}}\.\d{{2}}\.html", p)]
        d["older"] = sorted(olds, reverse=True)
    written = {d["letter"] for d in drafts if d["id"] in shown_ids}
    expired = sorted(p for p in history if p.startswith("letters/") and p.endswith(".html")
                     and p not in written and letter_date(p) < keep_letter)
    edited = apply_answers(drafts, load_answers(args.answers))
    postings = load_postings(args.briefing)
    for d in drafts:
        d["pay"] = pay_of(d["meta"], postings)
        d["coinfo"] = saramin_info(d, postings)
    page = render(drafts, today, now, excluded, postings, load_json_list(args.foreign), args.link)
    snap = f"briefing_{today:%Y.%m.%d}.html"
    keep_snap = f"briefing_{today - dt.timedelta(days=SNAP_DAYS - 1):%Y.%m.%d}.html"
    allsnaps = {p for p in history if re.fullmatch(r"briefing_\d{4}\.\d{2}\.\d{2}\.html", p)} | {snap}
    pasts = sorted((p for p in allsnaps if p >= keep_snap), reverse=True)
    expired += sorted(p for p in allsnaps if p < keep_snap)
    if args.expired_out:
        Path(args.expired_out).write_text("".join(p + "\n" for p in expired), encoding="utf-8")
    nav = ('<div class="gen">지난 브리핑: ' + " · ".join(
        f'<a href="{p}" target="_blank" rel="noopener">{p[9:19]}</a>' for p in pasts) + "</div>")
    page = re.sub(r'(<div class="gen">[^<]*</div>)</header>', lambda m: "<div>" + m.group(1) + nav + "</div></header>", page, count=1)
    Path(args.out).write_text(page, encoding="utf-8")
    # 사본은 별도 파일로 그대로 서빙되므로 문서 골격을 직접 붙인다(없으면 quirks 모드).
    (Path(args.out).parent / snap).write_text(
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"></head><body>'
        + page + "</body></html>", encoding="utf-8")
    letters = Path(args.out).parent / "letters"
    letters.mkdir(exist_ok=True)
    for d in drafts:
        if d["id"] in shown_ids:
            (letters / Path(d["letter"]).name).write_text(render_letter(d, today), encoding="utf-8")
    print(f"{args.out}(+ {snap}, 지난 사본 {len(pasts) - 1}개): 초안 {len(drafts)}건(화면 {len(shown_ids)}건), "
          f"letters/*_{stamp}.html {len(written)}개, 저장 답변 반영 {edited}문항, 보관 기간 지난 파일 {len(expired)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
