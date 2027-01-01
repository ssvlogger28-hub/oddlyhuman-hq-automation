"""Evening Long-Form renderer (16:9, 1280x720, 8-10m, 1400-1650 words, CRF 23, 128k AAC)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import List, Tuple

import requests

from storyline_engine import (
    build_description,
    build_make_payload,
    count_words,
    fallback_long_beats,
    generate_long_script_gemini,
    mark_topic_used,
    pick_topic,
    pick_unused_topic,
    run_qa_gate,
    select_voice_ab,
    strip_cliches,
)
from visual_engine import encode_frames_to_mp4, generate_thumbnail_v3, mix_voice_with_sfx


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def synth_beats_edge_tts(beats: List[dict], voice: str, tmp_dir: Path) -> Tuple[List[Path], List[float]]:
    import edge_tts

    paths: List[Path] = []
    durations: List[float] = []
    for idx, beat in enumerate(beats):
        mp3 = tmp_dir / f"long_beat_{idx:02d}.mp3"
        for _att in range(3):
            try:
                comm = edge_tts.Communicate(strip_cliches(beat["text"]), voice=voice, rate="+2%")
                await comm.save(str(mp3))
                if mp3.exists() and mp3.stat().st_size > 0:
                    break
            except Exception as _exc:
                if _att == 2:
                    raise
                await asyncio.sleep(1.5 * (_att + 1))
        paths.append(mp3)
        durations.append(probe_duration(mp3))
    return paths, durations


def synth_beats_silent_smoke(beats: List[dict], tmp_dir: Path) -> Tuple[List[Path], List[float]]:
    """Offline smoke-test audio (no network needed)."""
    paths: List[Path] = []
    durations: List[float] = []
    for idx in range(len(beats)):
        wav = tmp_dir / f"long_smoke_{idx:02d}.wav"
        dur = 2.5
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", f"sine=frequency={180 + idx * 18}:duration={dur}",
                "-af", "volume=0.04",
                str(wav),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        paths.append(wav)
        durations.append(dur)
    return paths, durations


def concat_audio(parts: List[Path], out_audio: Path) -> None:
    list_file = out_audio.parent / "long_concat.txt"
    with open(list_file, "w", encoding="utf-8") as fh:
        for p in parts:
            esc = str(p.resolve()).replace("'", "'\\''")
            fh.write(f"file '{esc}'\n")
    subprocess.check_call(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(list_file),
            "-c:a", "aac", "-b:a", "128k",
            str(out_audio),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def build_chapters(beats: List[dict], beat_durations: List[float]) -> List[str]:
    chapters: List[str] = []
    elapsed = 0.0
    for beat, dur in zip(beats, beat_durations):
        mm = int(elapsed // 60)
        ss = int(elapsed % 60)
        label = beat.get("caption", "Chapter").replace("\n", " ").title()
        chapters.append(f"{mm}:{ss:02d} {label}")
        elapsed += dur
    return chapters


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="build_long")
    parser.add_argument("--day-offset", type=int, default=0)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--notify-webhook", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "tmp"
    tmp_dir.mkdir(exist_ok=True)

    topic = pick_topic("long", path="topics_bank.json", day_offset=args.day_offset) if args.smoke_test else pick_unused_topic("long", path="topics_bank.json", used_path="used_topics.json", day_offset=args.day_offset)
    beats = None if args.smoke_test else generate_long_script_gemini(topic)
    if not beats:
        beats = fallback_long_beats(topic)

    voice, voice_round = select_voice_ab()
    if args.smoke_test:
        audio_parts, beat_durations = synth_beats_silent_smoke(beats, tmp_dir)
    else:
        audio_parts, beat_durations = asyncio.run(synth_beats_edge_tts(beats, voice, tmp_dir))

    raw_audio = out_dir / "long_voice_raw.m4a"
    concat_audio(audio_parts, raw_audio)
    full_audio = mix_voice_with_sfx(raw_audio, beat_durations, out_dir / "long_audio.m4a")
    total_dur = probe_duration(full_audio)

    out_mp4 = out_dir / "long.mp4"
    out_thumb = out_dir / "long_thumb.png"
    fps = 12 if args.smoke_test else 15

    frames_written, overflow = encode_frames_to_mp4(
        beats=beats,
        beat_durations=beat_durations,
        audio_path=full_audio,
        out_mp4=out_mp4,
        width=1280,
        height=720,
        fps=fps,
        is_vertical=False,
    )

    generate_thumbnail_v3(
        out_thumb,
        words=topic["thumb_words"],
        visual_focus=topic.get("visual_focus", "brain_question"),
        size=(1280, 720),
    )

    full_text = " ".join(b["text"] for b in beats)
    words = count_words(full_text)
    chapters = build_chapters(beats, beat_durations)
    description = build_description(
        summary=f"{topic['title']} — a minimalist documentary breakdown backed by real science and history.",
        sources=topic["sources"],
        chapters=chapters,
    )

    qa = run_qa_gate(
        kind="long",
        title=topic["title"],
        thumb_words=topic["thumb_words"],
        spoiler_words=topic.get("spoiler_words", []),
        sources=topic["sources"],
        tags=topic["tags"][:8],
        description=description,
        word_count=words,
        duration_sec=total_dur,
        text_overflow_detected=overflow,
        animated_frames=frames_written,
        thumb_path=out_thumb,
    )

    meta = build_make_payload(
        kind="long",
        title=topic["title"],
        description=description,
        tags=topic["tags"][:8],
        video_url=os.getenv("VIDEO_URL", ""),
        thumbnail_url=os.getenv("THUMBNAIL_URL", ""),
        voice_used=voice,
        voice_round=voice_round,
        duration_sec=total_dur,
        qa_result=qa,
    )
    meta["word_count"] = words
    meta["qa_details"] = qa

    meta_path = out_dir / "long_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if qa["passed"] and not args.smoke_test:
        mark_topic_used("long", topic["title"], path="used_topics.json", concept=topic.get("concept", ""))
    print(json.dumps({"mp4": str(out_mp4), "thumb": str(out_thumb), "words": words, "qa": qa, "voice": voice_round}, indent=2))

    if args.notify_webhook and os.getenv("MAKE_WEBHOOK_URL"):
        if not qa["passed"] and not args.smoke_test:
            raise SystemExit(f"QA Gate failed — blocking upload: {qa}")
        resp = requests.post(os.environ["MAKE_WEBHOOK_URL"], json=meta, timeout=60)
        resp.raise_for_status()
        print(f"[OK] Webhook fired: {resp.status_code}")


if __name__ == "__main__":
    main()
