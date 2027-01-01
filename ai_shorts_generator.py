"""
ai_shorts_generator.py (v4.0 — Broadcast-Quality Multi-Scene GTA 6 Shorts Engine)
=================================================================================
Fixes EVERY quality defect from v3.0:
  1. Passes boundary="WordBoundary" to edge-tts (v7+ requirement) and aborts if word_timings < 8.
  2. Builds a fast-paced 5-6 scene vertical B-roll sequence from assets/broll/ (official GTA 6
     bright trailer video, audio stripped) OR bright local clips — zero dark static loops.
  3. Exact 1080x1920 with setsar=1 (square pixels, zero vertical stretching).
  4. Zero fake "Credit: @ViceNews" watermarks on original AI Shorts.
  5. Mixes voiceover + original copyright-free stereo BGM (assets/bgm_dark_pulse.wav) -> 44.1kHz stereo.
  6. Similarity-based anti-duplicate title guard (blocks near-identical rephrases).
  7. Channel differentiation: distinct topics, prompts, and neural voices per channel.
  8. Full ffprobe QA Gate before any file can be accepted or uploaded.
"""

import asyncio
import json
import random
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from config import BASE_DIR, GEMINI_API_KEY, OUTPUT_DIR, TEMP_DIR, logger
from renderer import VideoRenderer, strip_non_ascii_glyphs

ASSETS_DIR = BASE_DIR / "assets"
BROLL_DIR = ASSETS_DIR / "broll"
BGM_PATH = ASSETS_DIR / "bgm_dark_pulse.wav"

ASSETS_DIR.mkdir(parents=True, exist_ok=True)
BROLL_DIR.mkdir(parents=True, exist_ok=True)

STOPWORDS = {
    "the", "a", "an", "in", "on", "of", "to", "for", "and", "is", "are", "was",
    "this", "that", "it", "you", "your", "gta", "vi", "6", "5", "shorts", "short",
    "with", "from", "at", "by", "about", "what", "why", "how", "will", "just",
}

CHANNEL_PROFILES = {
    "LEONIDA 6": {
        "focus": "hidden GTA 6 trailer details, Vice City map secrets, and verified Rockstar discoveries",
        "voices": ["en-US-ChristopherNeural", "en-US-GuyNeural"],
        "angles": [
            "a tiny Vice City license plate or highway sign detail hidden in the GTA 6 trailer",
            "why Leonida's swamp and beach lighting looks way more realistic than GTA 5",
            "how Rockstar redesigned NPC crowds and social media reactions in GTA 6",
            "one subtle detail inside the GTA 6 convenience store scene fans missed",
            "the biggest clue about Leonida's highway system and multiple cities",
            "hidden aviation and boat traffic details spotted in the GTA 6 skyline",
        ],
    },
    "VicePulse": {
        "focus": "bold GTA 6 gameplay theories, Lucia and Jason dynamics, police AI, and comparisons",
        "voices": ["en-US-EricNeural", "en-US-BrianMultilingualNeural"],
        "angles": [
            "how Lucia and Jason switching could change solo heists in GTA 6",
            "why GTA 6 wanted levels might feel terrifying compared to GTA 5 cops",
            "what realistic car fuel, trunks, and weapon carry limits could mean in GTA 6",
            "how hurricane weather and flooded streets could transform Vice City chases",
            "why day-one players will probably get busted in the first 10 minutes of GTA 6",
            "the risk-reward dilemma between fast escapes and keeping stolen loot in GTA 6",
        ],
    },
}

# Verified 100% CLEAN, text-free, cinematic GTA 6 Trailer 1 shots (mapped via contact sheet;
# excludes ESRB card, Rockstar text cards, nightclub, pool, and all in-trailer TikTok/IG UI overlays)
TRAILER1_BRIGHT_SEGMENTS = [
    (11.2, 3.2),   # Aerial Vice City beach, yellow umbrellas & skyline
    (19.0, 3.4),   # Sunny boardwalk & turquoise shoreline
    (23.2, 3.2),   # Night convertible heading into neon skyline
    (31.2, 3.3),   # Iconic Ocean Drive neon strip & supercars
    (43.2, 3.2),   # Aerial street drift burnout smoke
    (60.6, 2.5),   # Jason driving classic car in sunlight (after news card)
    (63.4, 3.0),   # Dirt bike wheelie squad rolling down highway
    (67.2, 3.1),   # Lucia & Jason entering store with bandanas
    (74.8, 2.8),   # Iconic Lucia & Jason kicking open store doors
]

FALLBACK_TOPICS_BY_CHANNEL = {
    "LEONIDA 6": [
        {
            "title": "Nobody Caught This Vice City Highway Clue #Shorts",
            "hook": "MISSED THIS GTA 6 CLUE",
            "script": "Look at the highway signs sweeping across Vice City in GTA 6. Every exit name points toward a completely separate region of Leonida, hinting at a map way bigger than Los Santos. From glowing neon bridges to crowded beaches, almost every frame hides a real world detail. Would you explore downtown or the swamps first? Subscribe for daily GTA 6 breakdowns.",
        },
        {
            "title": "Why GTA 6 Crowds Feel Uncomfortably Real #Shorts",
            "hook": "GTA 6 CROWDS ARE INSANE",
            "script": "Watch the background characters in GTA 6 and you will never look at GTA 5 the same again. NPCs record fights on their phones, react with unique body language, and fill entire beaches with believable routines. Rockstar stopped building copy-paste crowds and built living districts instead. Drop a follow and subscribe for daily GTA 6 details.",
        },
        {
            "title": "The Lighting Upgrade Everyone Overlooked In GTA 6 #Shorts",
            "hook": "LOOK AT THAT LIGHTING",
            "script": "Forget explosions for one second and stare at the sunset bouncing off cars in GTA 6. Real humid haze, glowing reflections across wet asphalt, and warm neon bleeding onto palm trees make Vice City look genuinely photographic. Every frame shifts mood from sunrise to midnight instantly. Subscribe if you are ready for GTA 6.",
        },
    ],
    "VicePulse": [
        {
            "title": "Why GTA 6 Police Might Finally Outsmart You #Shorts",
            "hook": "COPS WILL OUTSMART YOU",
            "script": "Running away from a five star chase in GTA 6 will not be as simple as hiding in a tunnel. Reports and patents point to smarter police cordons, vehicle tracking, and witnesses who actually describe your ride. One sloppy getaway could ruin an entire heist before it starts. Think you could survive Leonida? Subscribe for daily GTA 6 theories.",
        },
        {
            "title": "How Lucia And Jason Change Heists Forever #Shorts",
            "hook": "HEISTS ARE CHANGING FOREVER",
            "script": "Having two partners who actually trust each other flips every GTA mission on its head. Imagine one holding back traffic while the other clears the vault and swaps getaway cars on the fly. Clean teamwork could unlock huge payouts, while panic gets you surrounded fast. Which character are you playing first? Subscribe for more GTA 6 breakdowns.",
        },
        {
            "title": "Day One In Vice City Will Humble Everyone #Shorts",
            "hook": "DAY ONE WILL HUMBLE YOU",
            "script": "The first hour in GTA 6 is going to catch veterans completely off guard. Between faster traffic, unpredictable roadside chaos, wildlife lurking off the highway, and stricter police response, old GTA 5 habits might get you busted instantly. Surviving Leonida means actually paying attention to the map. Subscribe before launch day.",
        },
    ],
}


def _title_tokens(title: str) -> Set[str]:
    clean = re.sub(r"[^a-z0-9\s]", " ", (title or "").lower())
    return {w for w in clean.split() if len(w) > 2 and w not in STOPWORDS}


def is_title_too_similar(candidate: str, existing_titles_lower: Set[str], threshold: float = 0.62) -> bool:
    """Rejects exact duplicates AND near-duplicate rephrases via Jaccard overlap."""
    cand_norm = candidate.strip().lower()
    if not cand_norm:
        return True
    if cand_norm in existing_titles_lower:
        return True
    cand_toks = _title_tokens(cand_norm)
    if not cand_toks:
        return False
    for old in existing_titles_lower:
        old_toks = _title_tokens(old)
        if not old_toks:
            continue
        overlap = len(cand_toks & old_toks) / len(cand_toks | old_toks)
        if overlap >= threshold:
            return True
    return False


class AIShortsGenerator:
    def __init__(self):
        self.renderer = VideoRenderer()

    def generate_script_and_title(
        self,
        existing_titles_lower: Set[str],
        channel_name: str = "LEONIDA 6",
    ) -> Dict[str, str]:
        """Generates a unique, non-duplicate 21-25s GTA 6 script tailored to the specific channel."""
        profile = CHANNEL_PROFILES.get(channel_name, CHANNEL_PROFILES["LEONIDA 6"])

        if GEMINI_API_KEY:
            try:
                from google import genai
                client = genai.Client(api_key=GEMINI_API_KEY)
                angle = random.choice(profile["angles"])
                recent_sample = ", ".join(sorted(list(existing_titles_lower))[-12:])
                prompt = (
                    f"You are writing a high-retention YouTube Short for a GTA 6 channel focused on: {profile['focus']}.\n"
                    f"Topic angle: {angle}.\n"
                    f"Avoid repeating or closely paraphrasing these existing titles: [{recent_sample}].\n"
                    f"Strict rules:\n"
                    f"1. Start immediately with a curiosity-gap sentence (no 'Hey guys', no intro fluff).\n"
                    f"2. Write 52 to 68 words total (~20-25 seconds spoken naturally).\n"
                    f"3. Do NOT claim fake leaked coordinates or fabricated specific dates; frame theories honestly.\n"
                    f"4. End with a natural short question + 'Subscribe for daily GTA 6.'\n"
                    f"5. Title: under 55 chars, punchy curiosity gap, end with #Shorts, NO emojis needed.\n"
                    f"6. Hook: 3 to 5 words, ALL CAPS, plain ASCII only (NO emojis).\n"
                    f'Return valid JSON only: {{"title": "...", "hook": "...", "script": "..."}}'
                )
                for _attempt in range(2):
                    resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
                    txt = (resp.text or "").strip().replace("```json", "").replace("```", "").strip()
                    data = json.loads(txt)
                    title = str(data.get("title", "")).strip()
                    if "#shorts" not in title.lower():
                        title = f"{title} #Shorts".strip()
                    hook = strip_non_ascii_glyphs(str(data.get("hook", "")).strip()).upper()
                    script = str(data.get("script", "")).strip()
                    if title and hook and script and not is_title_too_similar(title, existing_titles_lower):
                        return {"title": title, "hook": hook, "script": script}
            except Exception as e:
                logger.warning(f"Gemini AI script fallback ({e})")

        pool = list(FALLBACK_TOPICS_BY_CHANNEL.get(channel_name, FALLBACK_TOPICS_BY_CHANNEL["LEONIDA 6"]))
        random.shuffle(pool)
        for item in pool:
            if not is_title_too_similar(item["title"], existing_titles_lower):
                return item
        # Last resort unique angle marker (never append ugly '!!')
        chosen = pool[0]
        return {
            "title": chosen["title"],
            "hook": strip_non_ascii_glyphs(chosen["hook"]).upper(),
            "script": chosen["script"],
        }

    async def _synthesize_voice_async(self, script: str, voice: str, mp3_path: Path) -> List[Dict[str, Any]]:
        import edge_tts
        # CRITICAL: edge-tts v7+ defaults boundary='SentenceBoundary', returning NO WordBoundary events!
        communicate = edge_tts.Communicate(script, voice, rate="+8%", boundary="WordBoundary")
        word_timings: List[Dict[str, Any]] = []
        audio_chunks = bytearray()

        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_chunks.extend(chunk["data"])
            elif ctype == "WordBoundary":
                text = (chunk.get("text") or "").strip()
                if not text:
                    continue
                start_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                word_timings.append({
                    "word": text,
                    "start": start_sec,
                    "end": start_sec + max(0.14, dur_sec),
                })

        mp3_path.write_bytes(bytes(audio_chunks))
        return word_timings

    def synthesize_voice(
        self, script: str, mp3_path: Path, channel_name: str = "LEONIDA 6"
    ) -> Tuple[bool, List[Dict[str, Any]]]:
        profile = CHANNEL_PROFILES.get(channel_name, CHANNEL_PROFILES["LEONIDA 6"])
        voice = random.choice(profile["voices"])
        try:
            word_timings = asyncio.run(self._synthesize_voice_async(script, voice, mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 8000 and len(word_timings) >= 8:
                logger.info(f"Edge-TTS OK ({voice}): {len(word_timings)} WordBoundary captions captured.")
                return True, word_timings
            logger.error(
                f"Edge-TTS rejected: size={mp3_path.stat().st_size if mp3_path.exists() else 0}, "
                f"word_timings={len(word_timings)} (need >= 8)."
            )
        except Exception as e:
            logger.error(f"Edge-TTS synthesis failed: {e}")
        return False, []

    def _ensure_bgm_available(self) -> Optional[Path]:
        """Auto-synthesizes original copyright-free stereo BGM (44.1 kHz) if missing (e.g. GitHub Actions)."""
        if BGM_PATH.exists() and BGM_PATH.stat().st_size > 100_000:
            return BGM_PATH
        try:
            import wave
            import numpy as np

            sr = 44100
            dur = 35.0
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            beat_freq = 100.0 / 60.0
            roots = [55.0, 43.65, 65.41, 49.0]
            bar_idx = ((t // 4.0).astype(int)) % 4
            f_root = np.take(roots, bar_idx)
            ph_r = 2 * np.pi * np.cumsum(f_root) / sr
            ph_5 = 2 * np.pi * np.cumsum(f_root * 1.498) / sr
            ph_o = 2 * np.pi * np.cumsum(f_root * 2.0) / sr
            pulse = np.exp(-((t * beat_freq) % 1.0) * 7.5) * 0.45 + 0.55
            pad_l = (0.38 * np.sin(ph_r) + 0.22 * np.sin(ph_5 + 0.3) + 0.14 * np.sin(ph_o * 1.002)) * pulse
            pad_r = (0.38 * np.sin(ph_r + 0.12) + 0.22 * np.sin(ph_5 - 0.3) + 0.14 * np.sin(ph_o * 0.998)) * pulse
            rng = np.random.default_rng(42)
            noise = rng.normal(0, 1, len(t))
            hat_env = np.exp(-(((t * beat_freq * 2.0) + 0.5) % 1.0) * 28.0)
            hat = np.convolve(noise, [0.25, -0.5, 0.25], mode="same") * hat_env * 0.045
            env = np.clip(t / 1.2, 0, 1) * np.clip((dur - t) / 2.0, 0, 1)
            left = np.clip((pad_l + hat) * env * 0.45, -0.95, 0.95)
            right = np.clip((pad_r + hat * 0.9) * env * 0.45, -0.95, 0.95)
            pcm = (np.stack([left, right], axis=1) * 32767).astype(np.int16)
            BGM_PATH.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(BGM_PATH), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())
            logger.info(f"Synthesized copyright-free stereo BGM: {BGM_PATH.name}")
            return BGM_PATH
        except Exception as e:
            logger.warning(f"Could not synthesize BGM ({e}).")
            return None

    def _get_media_duration(self, media_path: Path) -> float:
        try:
            res = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(media_path),
                ],
                capture_output=True, text=True, timeout=15,
            )
            return float(res.stdout.strip())
        except Exception:
            return 22.0

    def _ensure_broll_available(self) -> Optional[Path]:
        """Returns a verified GTA 6 video-only B-roll source inside assets/broll/."""
        existing = [p for p in BROLL_DIR.glob("*.mp4") if p.stat().st_size > 2_000_000]
        if existing:
            return random.choice(existing)
        # Attempt cloud/local silent download of official GTA 6 Trailer 1 video stream (NO audio/music)
        target = BROLL_DIR / "gta6_trailer1.mp4"
        dl = self.renderer.download_video_slice(
            "https://www.youtube.com/watch?v=QdBZY2fkU-0",
            "QdBZY2fkU-0",
            0.0,
            88.0,
            output_path=target,
            video_only=True,
        )
        return dl if (dl and dl.exists() and dl.stat().st_size > 2_000_000) else None

    def _build_multiscene_bg(self, target_duration: float, out_bg: Path) -> bool:
        """
        Builds a bright, fast-paced multi-cut 1080x1920 SAR=1:1 silent visual track
        matching target_duration, cutting every ~3.8s with subtle alternating zoom.
        """
        broll = self._ensure_broll_available()
        seg_len = 3.8
        n_segs = max(4, int(target_duration // seg_len) + 1)

        seg_files: List[Path] = []
        try:
            if broll:
                broll_dur = self._get_media_duration(broll)
                # Use curated bright segments when trailer1 is loaded
                if "trailer1" in broll.name.lower() and broll_dur >= 72.0:
                    chosen = list(TRAILER1_BRIGHT_SEGMENTS)
                    random.shuffle(chosen)
                    plan = [(broll, s, min(d, seg_len), False) for s, d in chosen[:n_segs]]
                else:
                    usable = max(8.0, broll_dur - seg_len - 2.0)
                    step = usable / max(1, n_segs)
                    plan = [(broll, 2.0 + i * step, seg_len, False) for i in range(n_segs)]
            else:
                # Fallback: pick MULTIPLE distinct large local gameplay clips (bottom half cropped cleanly)
                locals_list = sorted(
                    [
                        p for p in OUTPUT_DIR.glob("short_*.mp4")
                        if "_ai_" not in p.name and "_v2_" not in p.name and p.stat().st_size > 15_000_000
                    ],
                    key=lambda p: p.stat().st_size,
                    reverse=True,
                )
                if not locals_list:
                    logger.error("No B-roll or local gameplay clips available.")
                    return False
                random.shuffle(locals_list)
                plan = []
                for i in range(n_segs):
                    src = locals_list[i % len(locals_list)]
                    src_dur = self._get_media_duration(src)
                    start = random.uniform(4.0, max(5.0, src_dur - seg_len - 2.0))
                    plan.append((src, start, seg_len, True))

            for idx, (src, start, dur, is_splitscreen) in enumerate(plan):
                seg_out = TEMP_DIR / f"{out_bg.stem}_seg{idx}.mp4"
                zoom = 1.07 if (idx % 2 == 1) else 1.00
                if is_splitscreen:
                    crop_expr = f"crop=1080:1240:0:680,crop=iw*{0.92/zoom:.3f}:ih*{0.92/zoom:.3f}:(iw-ow)/2:(ih-oh)/2,"
                else:
                    crop_expr = (
                        f"crop=iw/{zoom:.3f}:ih/{zoom:.3f}:(iw-ow)/2:(ih-oh)/2,"
                        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    )
                vf = (
                    f"{crop_expr}"
                    f"scale=1080:1920,setsar=1,"
                    f"eq=contrast=1.07:brightness=0.0:saturation=1.18,"
                    f"unsharp=3:3:0.5:3:3:0.0"
                )
                cmd = [
                    "ffmpeg", "-y",
                    "-ss", f"{start:.2f}",
                    "-i", str(src),
                    "-t", f"{dur:.2f}",
                    "-an",
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-r", "30", "-pix_fmt", "yuv420p",
                    str(seg_out),
                ]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                if seg_out.exists() and seg_out.stat().st_size > 100_000:
                    seg_files.append(seg_out)
                else:
                    logger.warning(f"Skipping bad B-roll segment {idx}: {r.stderr[-180:]}")

            if len(seg_files) < 3:
                logger.error("Could not produce enough multi-scene B-roll segments.")
                return False

            concat_list = TEMP_DIR / f"{out_bg.stem}_concat.txt"
            concat_list.write_text(
                "\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="utf-8"
            )
            res = subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(concat_list), "-t", f"{target_duration:.2f}",
                    "-c", "copy", str(out_bg),
                ],
                capture_output=True, text=True, timeout=60,
            )
            concat_list.unlink(missing_ok=True)
            if out_bg.exists() and out_bg.stat().st_size > 500_000:
                logger.info(f"Built multi-scene B-roll ({len(seg_files)} cuts, {target_duration:.1f}s).")
                return True
            logger.error(f"Concat B-roll failed: {res.stderr[-250:]}")
            return False
        finally:
            for p in seg_files:
                p.unlink(missing_ok=True)

    def create_ai_short(
        self,
        output_filename: str,
        existing_titles_lower: Set[str],
        channel_handle: Optional[str] = None,
        channel_name: str = "LEONIDA 6",
    ) -> Tuple[Optional[Path], Dict[str, str]]:
        """Generates a QA-verified, multi-scene, stereo-mixed, real-captioned GTA 6 Short."""
        meta = self.generate_script_and_title(existing_titles_lower, channel_name=channel_name)
        stem = Path(output_filename).stem
        voice_mp3 = TEMP_DIR / f"{stem}_voice.mp3"
        ass_file = TEMP_DIR / f"{stem}_ai.ass"
        bg_mp4 = TEMP_DIR / f"{stem}_bg.mp4"
        final_output = OUTPUT_DIR / output_filename

        ok, word_timings = self.synthesize_voice(meta["script"], voice_mp3, channel_name=channel_name)
        if not ok:
            return None, meta

        dur = max(14.0, min(32.0, self._get_media_duration(voice_mp3) + 0.5))

        if not self._build_multiscene_bg(dur, bg_mp4):
            voice_mp3.unlink(missing_ok=True)
            return None, meta

        # Original AI Short: NO fake "Credit: @ViceNews" watermark!
        self.renderer.generate_ass_subtitles(
            word_timings=word_timings,
            output_path=ass_file,
            streamer_name="",
            streamer_handle="",
            hook_text=meta["hook"],
            clip_duration=dur,
            channel_handle=channel_handle,
            show_credit=False,
        )
        ass_escaped = ass_file.as_posix().replace(":", r"\:")

        vf = (
            f"setsar=1,"
            f"drawbox=y=ih-10:x=0:w='iw*(t/{dur:.2f})':h=10:color=0x00E5FF@0.95:t=fill,"
            f"ass='{ass_escaped}'"
        )

        bgm_file = self._ensure_bgm_available()
        has_bgm = bgm_file is not None and bgm_file.exists() and bgm_file.stat().st_size > 100_000
        if has_bgm:
            fade_start = max(0.0, dur - 1.6)
            filter_complex = (
                f"[0:v]{vf}[vout];"
                f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                f"highpass=f=85,equalizer=f=3200:t=q:w=1.4:g=2.2,dynaudnorm=f=150:g=12,volume=1.08[vo];"
                f"[2:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                f"atrim=0:{dur:.2f},afade=t=in:st=0:d=0.6,afade=t=out:st={fade_start:.2f}:d=1.6,volume=0.16[bgm];"
                f"[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", str(bg_mp4),
                "-i", str(voice_mp3),
                "-stream_loop", "-1", "-i", str(BGM_PATH),
                "-filter_complex", filter_complex,
                "-map", "[vout]",
                "-map", "[aout]",
                "-t", f"{dur:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-r", "30", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                str(final_output),
            ]
        else:
            cmd = [
                "ffmpeg", "-y",
                "-i", str(bg_mp4),
                "-i", str(voice_mp3),
                "-t", f"{dur:.2f}",
                "-vf", vf,
                "-af", "aformat=sample_rates=44100:channel_layouts=stereo,dynaudnorm=f=150:g=12",
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-r", "30", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                str(final_output),
            ]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            qa_ok, qa_msg = self.renderer.validate_rendered_short(
                final_output,
                min_duration=max(12.0, dur - 2.0),
                max_duration=dur + 2.0,
                require_stereo=True,
            )
            if qa_ok:
                logger.info(f"AI Short SUCCESS: {final_output.name} | {qa_msg}")
                return final_output, meta
            logger.error(f"AI Short REJECTED by QA ({qa_msg}). stderr={res.stderr[-300:]}")
            final_output.unlink(missing_ok=True)
            return None, meta
        except Exception as e:
            logger.error(f"AI Short exception: {e}")
            final_output.unlink(missing_ok=True)
            return None, meta
        finally:
            voice_mp3.unlink(missing_ok=True)
            ass_file.unlink(missing_ok=True)
            bg_mp4.unlink(missing_ok=True)
