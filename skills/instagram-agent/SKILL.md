---
name: instagram-agent
description: >-
  인스타그램 계정 운영 스킬 13종 모음(MIT, Jake Schincariol 원작). 릴스 대본·훅 점수·비트시트,
  니치 바이럴 분석, 캡션, 캐러셀, 스토리, 프로필 점수, 주간 계획, 댓글·답글·DM, 재가공, 성과 감사,
  AI 티 제거(휴머나이저). "인스타", "instagram", "릴스", "reel", "캡션", "캐러셀", "스토리",
  "해시태그", "프로필 최적화", "콘텐츠 캘린더", "DM", "바이럴", "repurpose" 요청에 사용한다.
  아래 표에서 맞는 하위 스킬을 골라 skills/ig-*/ig-*.md 를 읽고 그대로 따른다.
---

# Instagram agent (13개 스킬 묶음)

원본: https://github.com/Jakeschincariol/instagram-agent-skill (MIT, 커밋 `d03c56b`).
하위 스킬 원문은 손대지 않고, 업로드 규칙(SKILL.md 1개)에 맞춰 각 파일 이름만 `<스킬>.md` 로 바꿨다. 이 파일은 여러 스킬을 한 번에 업로드하려고 만든 안내 파일이다.

**원칙: 글만 쓰고 게시는 하지 않는다. 사용자가 확인하고 직접 올린다.**

## 사용 방법

1. 요청에 맞는 하위 스킬을 아래 표에서 고른다.
2. `skills/<스킬>/<스킬>.md` 를 읽고 그 절차를 따른다.
3. 하위 스킬이 `python3 xxx.py` 를 실행하라고 하면 **그 스킬 폴더 안에서** 실행한다
   (예: `cd skills/ig-reel && python3 hookscore.py hooks.txt`). 표준 라이브러리만 쓰며 네트워크를 쓰지 않는다.
4. 글을 내보내기 전에는 `ig-human` 으로 AI 티(엠대시, 상투어, 보이지 않는 문자)를 걷어낸다.
5. 사용자의 말투 파일: `~/.claude/instagram/voice.md` (없으면 `templates/voice.md` 를 복사해 채우도록 안내).

## 하위 스킬

| 스킬 | 언제 쓰나 | 파일 |
|---|---|---|
| ig-reel | 아이디어 → 릴스 (훅 26종·점수, 대본, 화면 자막, 비트시트) | `skills/ig-reel/ig-reel.md` (+ hookscore.py, beats.py, hooks.json) |
| ig-viral | 내 분야에서 잘되는 릴스 찾기·순위·스와이프 파일 | `skills/ig-viral/ig-viral.md` (+ swipe.py) |
| ig-caption | 캡션 작성·"더 보기" 앞 문장·해시태그 3개·검사 | `skills/ig-caption/ig-caption.md` (+ caption.py) |
| ig-carousel | 캐러셀 표지·슬라이드별 문구·1080×1350 | `skills/ig-carousel/ig-carousel.md` |
| ig-story | 스토리 프레임 순서·스티커 배치 | `skills/ig-story/ig-story.md` |
| ig-profile | 프로필 100점 채점·바이오 고쳐 쓰기 | `skills/ig-profile/ig-profile.md` (+ rubric.json) |
| ig-plan | 주간 게시 계획·참여 목록 | `skills/ig-plan/ig-plan.md` |
| ig-comment | 다른 사람 게시물에 남길 댓글 | `skills/ig-comment/ig-comment.md` |
| ig-reply | 내 게시물 댓글 답글 | `skills/ig-reply/ig-reply.md` |
| ig-dm | DM·협업 제안·후속 메시지 | `skills/ig-dm/ig-dm.md` |
| ig-repurpose | 긴 영상·팟캐스트·글 → 한 주 분량 릴스·캐러셀 | `skills/ig-repurpose/ig-repurpose.md` |
| ig-audit | 지난 게시물·인사이트 성과 분석 | `skills/ig-audit/ig-audit.md` |
| ig-human | AI 티 제거·탐지 점수 | `skills/ig-human/ig-human.md` (+ humanize.py, detect.py, slop.json) |

원본 설명서: `README_original.md`. 한국어 글에 쓸 때 `ig-human` 의 상투어 목록(slop.json)은 영어 기준이므로,
한국어 문장은 `humanize-korean` 스킬로 다듬는 편이 낫다.
