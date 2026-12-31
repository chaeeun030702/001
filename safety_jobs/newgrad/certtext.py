"""산업안전기사 보유(private/profile.json) 반영 문구. 미취득 기준으로 적힌 매칭 근거·카드 문구를 보유 기준으로 바꾼다."""
import json, os, re
_pp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'private', 'profile.json')
PROFILE = json.load(open(_pp)) if os.path.exists(_pp) else {}
CERT, CDATE = PROFILE.get('cert'), PROFILE.get('cert_date', '')
HELD = f'{CERT} 보유({CDATE} 취득)' if CERT else ''
SUBS = [
    (r'(\d+)%\(취득 후 (\d+)%\)', r'\2%'),
    (r'산업안전기사와 ISO 45001은 미보유라 취득 일정[^.。<"]*', f'{CERT}는 {CDATE} 취득, ISO 45001은 심사원 과정 이수(' + PROFILE['iso45001'].get('issue_date', '') + ')' if PROFILE.get('iso45001') else f'{CERT}는 {CDATE} 취득, ISO 45001은 미보유'),
    (r'산업안전기사\s*미보유', HELD),
    (r'산업기사 이상 자격\(미보유\)', f'산업기사 이상 자격({HELD})'),
    (r'산업안전기사 (?:시험|취득) 일정', f'{CERT} 취득({CDATE})'),
    (r'산업안전기사 취득 (?:준비 중|계획)', f'{CERT} 취득({CDATE})'),
    (r'산업안전기사 취득 후(?:에도)? 지원(?:이 현실적)?', f'{CERT} 보유로 바로 지원'),
    (r'기사 합격 후 지원', f'{CERT} 보유로 바로 지원'),
    (r'→ 기사 취득 시 충족', f'({CERT} {CDATE} 취득)'),
]


def fix(s):
    if not CERT:
        return s
    for a, b in SUBS:
        s = re.sub(a, b, s)
    return s
