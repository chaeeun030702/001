#!/usr/bin/env python3
"""라디오 음악 에세이 스타일 낭독 만들기.

원고(txt) -> 문장별 TTS -> 문장/문단 쉼 삽입 -> 톤·속도 보정
-> 직접 합성한 잔잔한 배경음(저작권 없음) + 목소리 때 자동으로 줄이기
-> 인스타용 mp3(-16 LUFS) + 9:16 mp4(자막)

사용: python3 make_voice.py 원고.txt 출력폴더 [--title 제목] [--no-video]
필요: pip install gtts, ffmpeg (한국어 글꼴: 나눔명조)
"""
import argparse, os, re, subprocess, sys, tempfile

# ── 스타일 값 (라디오 에세이 기본값) ──
STYLE = {
    "tempo": 0.92,          # 말 속도 (1.0 = 원래 속도)
    "pitch": 0.96,          # 톤 (1.0 = 원래 높이, 낮을수록 차분)
    "pause_comma": 0.35,    # 쉼표 쉼(초)
    "pause_sentence": 0.7,  # 문장 사이 쉼(초)
    "pause_paragraph": 1.4, # 문단 사이 쉼(초)
    "lead_in": 3.0,         # 음악만 먼저 나오는 시간(초)
    "tail": 3.0,            # 낭독 뒤 음악 여운(초)
    "bgm_db": -5,           # 배경음 크기
    "lufs": -16,            # 최종 음량 (인스타 권장)
}
FONT = "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf"


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return float(out.strip())


def split_script(text):
    """문단 -> 문장 목록. [(문장, 뒤에 올 쉼)]"""
    items = []
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    for pi, para in enumerate(paras):
        sents = [s.strip() for s in re.split(r"(?<=[.?!。…])\s+", para.replace("\n", " ")) if s.strip()]
        for si, s in enumerate(sents):
            last_in_para = si == len(sents) - 1
            gap = STYLE["pause_paragraph"] if last_in_para else STYLE["pause_sentence"]
            if pi == len(paras) - 1 and last_in_para:
                gap = 0.0
            items.append((s, gap))
    return items


def tts_sentence(text, out_wav, work):
    from gtts import gTTS
    parts = [p.strip() for p in re.split(r"(?<=,)\s*", text) if p.strip()]
    wavs = []
    for i, p in enumerate(parts):
        mp3 = os.path.join(work, f"_p{i}.mp3"); w = os.path.join(work, f"_p{i}.wav")
        gTTS(p, lang="ko").save(mp3)
        # 앞뒤 무음 다듬기 + 톤·속도 보정
        sr = 24000
        af = (f"silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
              f"silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
              f"asetrate={sr}*{STYLE['pitch']},aresample={sr},atempo={STYLE['tempo']/STYLE['pitch']:.4f}")
        run(["ffmpeg", "-y", "-i", mp3, "-af", af, "-ar", "44100", "-ac", "1", w])
        wavs.append(w)
    sil = os.path.join(work, "_comma.wav")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(STYLE["pause_comma"]), sil])
    seq = []
    for i, w in enumerate(wavs):
        seq.append(w)
        if i < len(wavs) - 1:
            seq.append(sil)
    concat(seq, out_wav, work)


def concat(files, out, work):
    lst = os.path.join(work, "_list.txt")
    with open(lst, "w") as f:
        for p in files:
            f.write(f"file '{p}'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "pcm_s16le", out])


def make_bgm(seconds, out):
    """잔잔한 패드 화음 (Cmaj7 - Am7 - Fmaj7 - G6) 직접 합성. 저작권 없음."""
    chords = [[261.63, 329.63, 392.0, 493.88], [220.0, 261.63, 329.63, 392.0],
              [174.61, 220.0, 261.63, 329.63], [196.0, 246.94, 293.66, 329.63]]
    seg = 6.0
    n = int(seconds // (seg * 4)) + 1
    expr_parts = []
    for k in range(n * 4):
        c = chords[k % 4]; t0 = k * seg
        env = f"(between(t,{t0},{t0+seg+1.5})*sin(PI*(t-{t0})/{seg+1.5}))"
        tones = "+".join(f"sin(2*PI*{f}*t)+0.3*sin(2*PI*{f*2}*t)" for f in c)
        expr_parts.append(f"{env}*({tones})")
    expr = "0.05*(" + "+".join(expr_parts) + ")"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={seconds}",
         "-af", "lowpass=f=1800,aecho=0.8:0.7:60|120:0.3|0.2,"
                f"afade=t=in:d=2,afade=t=out:st={max(seconds-4,0)}:d=4,volume=1.0",
         "-ac", "2", out])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script"); ap.add_argument("outdir")
    ap.add_argument("--title", default="노래가 있는 풍경")
    ap.add_argument("--no-video", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    text = open(a.script, encoding="utf-8").read()
    items = split_script(text)
    work = tempfile.mkdtemp(prefix="essay_")

    # 1) 문장별 낭독 + 쉼, 자막 시간 기록
    seq, subs, t = [], [], STYLE["lead_in"]
    lead = os.path.join(work, "lead.wav")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(STYLE["lead_in"]), lead])
    seq.append(lead)
    for i, (s, gap) in enumerate(items):
        w = os.path.join(work, f"s{i:03d}.wav"); tts_sentence(s, w, work)
        d = dur(w); subs.append((t, t + d, s)); seq.append(w); t += d
        if gap:
            g = os.path.join(work, f"g{i:03d}.wav")
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(gap), g])
            seq.append(g); t += gap
    voice = os.path.join(work, "voice.wav"); concat(seq, voice, work)
    total = dur(voice) + STYLE["tail"]

    # 2) 배경음 + 목소리 때 줄이기 + 라디오 톤 + 음량 맞춤
    bgm = os.path.join(work, "bgm.wav"); make_bgm(total, bgm)
    mp3 = os.path.join(a.outdir, "narration.mp3")
    fc = (f"[0:a]highpass=f=90,equalizer=f=200:t=q:w=1:g=2,equalizer=f=3500:t=q:w=1:g=2,"
          f"acompressor=threshold=-20dB:ratio=3:attack=10:release=200,apad=whole_dur={total},"
          f"aformat=channel_layouts=stereo,asplit=2[v][sc];"
          f"[1:a]volume={STYLE['bgm_db']}dB[m];"
          f"[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=50:release=800[md];"
          f"[v][md]amix=inputs=2:duration=longest:normalize=0,"
          f"loudnorm=I={STYLE['lufs']}:TP=-1.5:LRA=11")
    run(["ffmpeg", "-y", "-i", voice, "-i", bgm, "-filter_complex", fc,
         "-ar", "44100", "-b:a", "192k", mp3])

    # 3) 자막(SRT) + 9:16 영상
    srt = os.path.join(a.outdir, "narration.srt")
    def ts(x):
        h, r = divmod(x, 3600); m, s = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s%1)*1000):03d}"
    with open(srt, "w", encoding="utf-8") as f:
        for i, (s0, s1, s) in enumerate(subs, 1):
            f.write(f"{i}\n{ts(s0)} --> {ts(s1)}\n{s}\n\n")
    if not a.no_video:
        mp4 = os.path.join(a.outdir, "reel_9x16.mp4")
        style = ("FontName=NanumMyeongjo,FontSize=9,PrimaryColour=&H00F0F4F7,OutlineColour=&H80000000,"
                 "BorderStyle=1,Outline=0.6,Shadow=0,Alignment=2,MarginV=60,MarginL=25,MarginR=25")
        vf = (f"drawtext=fontfile={FONT}:text='{a.title}':fontcolor=0xE9DCC6:fontsize=58:"
              f"x=(w-tw)/2:y=h*0.30,"
              f"drawtext=fontfile={FONT}:text='음악 에세이':fontcolor=0xA89A86:fontsize=34:"
              f"x=(w-tw)/2:y=h*0.30-70,"
              f"subtitles={srt}:force_style='{style}',fade=t=in:d=1.5,fade=t=out:st={total-2}:d=2")
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x1F2430:s=1080x1920:r=30:d={total}",
             "-i", mp3, "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
             "-c:a", "aac", "-b:a", "192k", "-shortest", mp4])
    print(f"완료: {mp3}  ({total:.1f}초)")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.stderr.write(e.stderr.decode(errors="ignore")[-1500:]); sys.exit(1)
