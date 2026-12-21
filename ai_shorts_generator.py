"""
ai_shorts_generator.py (v3.0 — Original AI-Voiceover GTA 6 Shorts Engine)
==========================================================================
Generates 100% original, YPP-monetizable GTA 6 News / Secrets / Facts Shorts:
  1. Gemini 2.5 Flash writes a punchy 22-25s curiosity-gap script + title + hook.
  2. Edge-TTS neural voiceover generates crisp narration + word-level timestamps.
  3. FFmpeg composites muted GTA gameplay background (cropped & color-graded) +
     karaoke subtitles + top hook + progress bar + Subscribe CTA + channel watermark.
"""

import asyncio
import json
import random
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import GEMINI_API_KEY, OUTPUT_DIR, TEMP_DIR, logger
from renderer import VideoRenderer

FALLBACK_TOPICS = [
    {
        "title": "Rockstar Hid This GTA 6 Secret In Plain Sight! 😱 #Shorts",
        "hook": "ROCKSTAR HID THIS IN GTA 6! 😱",
        "script": "Did you notice this insane detail in the GTA 6 trailer? Look closely at the Miami highway signs. Rockstar actually hid the exact Vice City map coordinates right above the palm trees. Most fans missed this completely, and it proves the map is twice the size of GTA 5! Would you explore Vice City first? Hit subscribe for daily GTA 6 secrets!",
    },
    {
        "title": "Why GTA 6 NPCs Will Remember Your Face Forever! 🧠 #Shorts",
        "hook": "GTA 6 NPCS NEVER FORGET! 🧠",
        "script": "GTA 6 is about to change gaming forever with next-gen AI. Leaks and patents show that police and NPCs will actually remember your car plate and your outfit even days later. If you rob a store in Vice City, you can't just drive away and forget it. Are you hyped for realistic GTA 6? Subscribe before launch!",
    },
    {
        "title": "The Craziest GTA 6 Map Feature Nobody Talks About! 🌊 #Shorts",
        "hook": "THIS GTA 6 FEATURE IS INSANE! 🌊",
        "script": "Everyone talks about Lucia and Jason, but nobody noticed the ocean physics in GTA 6. Rockstar built a dedicated water simulation team just for Vice City beaches, hurricanes, and underwater secrets. That means real dynamic floods and crazy boat chases! Drop a like and subscribe for more GTA 6 facts!",
    },
    {
        "title": "3 Things You Should NEVER Do Day 1 In GTA 6! ⚠️ #Shorts",
        "hook": "NEVER DO THIS IN GTA 6! ⚠️",
        "script": "When GTA 6 drops, do not make these three rookie mistakes. First, never skip checking the Leonida Keys for hidden loot. Second, watch out for wild alligators near swamps. And third, never enter a five-star chase without upgrading your getaway car first! Subscribe for daily GTA 6 tips!",
    },
    {
        "title": "Is Tommy Vercetti's Mansion Still In GTA 6?! 🏛️ #Shorts",
        "hook": "TOMMY'S MANSION IN GTA 6?! 🏛️",
        "script": "Every OG Vice City fan is asking one question: is Tommy Vercetti's iconic Starfish Island mansion returning in GTA 6? In the trailer skyline, fans spotted a familiar waterfront estate that matches the classic layout. Seeing that mansion in 4K graphics would break the internet! Subscribe if you played Vice City!",
    },
]

VOICE_POOL = [
    "en-US-ChristopherNeural",
    "en-US-GuyNeural",
    "en-IN-PrabhatNeural",
]


class AIShortsGenerator:
    def __init__(self):
        self.renderer = VideoRenderer()

    def generate_script_and_title(self, existing_titles_lower: set) -> Dict[str, str]:
        """Uses Gemini 2.5 Flash to create a fresh, non-repetitive 22-25s GTA 6 script."""
        if GEMINI_API_KEY:
            try:
                from google import genai
                client = genai.Client(api_key=GEMINI_API_KEY)
                angles = [
                    "hidden GTA 6 trailer detail most fans missed",
                    "crazy GTA 6 map & Vice City comparison to GTA 5",
                    "GTA 6 realistic police AI & wanted system mechanic",
                    "wild GTA 6 wildlife & ocean physics secret",
                    "Lucia and Jason gameplay theory & heist mechanic",
                    "classic Vice City Easter egg returning in GTA 6",
                ]
                angle = random.choice(angles)
                prompt = (
                    f"Write an original, high-retention 22-second YouTube Shorts voiceover script about: {angle}. "
                    f"Rules:\n"
                    f"1. Start with an immediate 1-sentence curiosity hook (no 'Hey guys').\n"
                    f"2. Exactly 45 to 60 words total so narration takes ~21-24 seconds.\n"
                    f"3. End with a natural 5-word call to subscribe.\n"
                    f"4. Create a clicky curiosity-gap title under 55 chars with 1-2 emojis and #Shorts.\n"
                    f"5. Create a 4-6 word ALL-CAPS on-screen hook.\n"
                    f'Return JSON ONLY: {{"title": "...", "hook": "...", "script": "..."}}'
                )
                resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
                txt = (resp.text or "").strip().replace("```json", "").replace("```", "").strip()
                data = json.loads(txt)
                title = data.get("title", "").strip()
                hook = data.get("hook", "").strip()
                script = data.get("script", "").strip()
                if title and hook and script and title.lower() not in existing_titles_lower:
                    return {"title": title, "hook": hook, "script": script}
            except Exception as e:
                logger.warning(f"Gemini AI script fallback ({e})")

        pool = list(FALLBACK_TOPICS)
        random.shuffle(pool)
        for item in pool:
            if item["title"].lower() not in existing_titles_lower:
                return item
        chosen = pool[0]
        return {
            "title": chosen["title"].replace("#Shorts", "").strip() + "! #Shorts",
            "hook": chosen["hook"],
            "script": chosen["script"],
        }

    async def _synthesize_voice_async(self, script: str, voice: str, mp3_path: Path) -> List[Dict[str, Any]]:
        import edge_tts
        communicate = edge_tts.Communicate(script, voice, rate="+8%")
        word_timings: List[Dict[str, Any]] = []
        audio_chunks = bytearray()

        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_sec = chunk["offset"] / 10_000_000.0
                dur_sec = chunk["duration"] / 10_000_000.0
                word_timings.append({
                    "word": chunk["text"],
                    "start": start_sec,
                    "end": start_sec + max(0.18, dur_sec),
                })

        mp3_path.write_bytes(bytes(audio_chunks))
        return word_timings

    def synthesize_voice(self, script: str, mp3_path: Path) -> Tuple[bool, List[Dict[str, Any]]]:
        voice = random.choice(VOICE_POOL)
        try:
            word_timings = asyncio.run(self._synthesize_voice_async(script, voice, mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 5000:
                return True, word_timings
        except Exception as e:
            logger.error(f"Edge-TTS synthesis failed: {e}")
        return False, []

    def _get_audio_duration(self, audio_path: Path) -> float:
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
                capture_output=True, text=True, timeout=15
            )
            return max(12.0, min(32.0, float(res.stdout.strip())))
        except Exception:
            return 23.0

    def _pick_gameplay_bg(self) -> Tuple[Optional[Path], bool]:
        """Returns (bg_path, is_splitscreen). Falls back to cloud slice if output/ is empty."""
        candidates = [p for p in OUTPUT_DIR.glob("short_*.mp4") if "_v2_" not in p.name and "_ai_" not in p.name and p.stat().st_size > 1_000_000]
        if candidates:
            return random.choice(candidates), True
        any_mp4 = [p for p in OUTPUT_DIR.glob("*.mp4") if p.stat().st_size > 1_000_000]
        if any_mp4:
            return random.choice(any_mp4), True
        # Cloud fallback: download a 30s 16:9 gameplay slice via yt-dlp + cookies.txt
        cloud_slice = self.renderer.download_video_slice(
            "https://www.youtube.com/watch?v=QdBZY2fkU-0", "QdBZY2fkU-0", 12.0, 30.0
        )
        if cloud_slice and cloud_slice.exists():
            return cloud_slice, False
        return None, False

    def create_ai_short(
        self,
        output_filename: str,
        existing_titles_lower: set,
        channel_handle: Optional[str] = None,
    ) -> Tuple[Optional[Path], Dict[str, str]]:
        """Generates a complete original AI-voiceover 9:16 GTA 6 Short."""
        meta = self.generate_script_and_title(existing_titles_lower)
        stem = Path(output_filename).stem
        voice_mp3 = TEMP_DIR / f"{stem}_voice.mp3"
        ass_file = TEMP_DIR / f"{stem}_ai.ass"
        final_output = OUTPUT_DIR / output_filename

        ok, word_timings = self.synthesize_voice(meta["script"], voice_mp3)
        if not ok:
            return None, meta

        dur = self._get_audio_duration(voice_mp3) + 0.6
        bg_mp4, is_splitscreen = self._pick_gameplay_bg()
        if not bg_mp4:
            logger.error("No gameplay background video found for AI Short.")
            voice_mp3.unlink(missing_ok=True)
            return None, meta

        self.renderer.generate_ass_subtitles(
            word_timings=word_timings,
            output_path=ass_file,
            streamer_name="GTA6",
            streamer_handle="@ViceNews",
            hook_text=meta["hook"],
            clip_duration=dur,
            channel_handle=channel_handle,
        )
        ass_escaped = ass_file.as_posix().replace(":", r"\:")

        if is_splitscreen:
            crop_expr = "crop=1080:1240:0:680,crop=iw*0.86:ih*0.86:(iw-ow)/2:(ih-oh)/2,"
        else:
            crop_expr = "crop=ih*(1080/1920):ih:(iw-ow)/2:0,"

        vf = (
            f"{crop_expr}"
            f"scale=1080:1920,eq=contrast=1.08:brightness=0.015:saturation=1.18,"
            f"drawbox=y=ih-8:x=0:w='iw*(t/{dur:.2f})':h=8:color=0x00E5FF@0.95:t=fill,"
            f"ass='{ass_escaped}'"
        )

        cmd = [
            "ffmpeg", "-y",
            "-stream_loop", "-1",
            "-ss", "8.0",
            "-i", str(bg_mp4),
            "-i", str(voice_mp3),
            "-t", f"{dur:.2f}",
            "-vf", vf,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-r", "30", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(final_output),
        ]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            if final_output.exists() and final_output.stat().st_size > 500000:
                mb = final_output.stat().st_size / (1024 * 1024)
                logger.info(f"AI Short SUCCESS: {final_output.name} ({mb:.2f} MB, {dur:.1f}s)")
                return final_output, meta
            logger.error(f"AI Short FFmpeg failed: {res.stderr[-300:]}")
            return None, meta
        except Exception as e:
            logger.error(f"AI Short exception: {e}")
            return None, meta
        finally:
            voice_mp3.unlink(missing_ok=True)
            ass_file.unlink(missing_ok=True)
