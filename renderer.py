"""
9:16 Vertical Video Compositor (renderer.py).
Broadcast-standard 1080x1920 vertical Shorts renderer with:
  - Exact 1:1 square pixels (setsar=1) — zero stretching or warping.
  - Clean full-frame 9:16 or blurred-backdrop action framing (no fake wall facecams).
  - Verified split-screen facecam mode ONLY when explicitly enabled with a real webcam box.
  - Real word-by-word animated ASS karaoke subtitles (auto-transcribed via faster-whisper
    when word_timings are not supplied). NO hardcoded placeholder text ever.
  - Automated ffprobe QA Gate (resolution, SAR=1:1, stereo 44.1kHz, duration, size).
"""

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from config import (
    OUTPUT_DIR,
    TEMP_DIR,
    get_yt_dlp_cmd,
    logger,
)


def strip_non_ascii_glyphs(text: str) -> str:
    """Removes emoji / symbols that render as missing tofu boxes in Arial ASS subtitles."""
    cleaned = re.sub(r"[^\x20-\x7E]", "", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


@dataclass
class RenderConfig:
    """Settings for rendering a 9:16 short."""
    width: int = 1080
    height: int = 1920
    fps: int = 30
    top_cam_height: int = 672      # 35% of 1920 (verified split-screen mode only)
    bottom_game_height: int = 1248 # 65% of 1920 (verified split-screen mode only)
    divider_color: str = "0x00E5FF"
    font_name: str = "Arial"
    subtitles_margin_bottom: int = 480


class VideoRenderer:
    """Engine that downloads highlight slices, transcribes captions, renders 9:16 Shorts, and validates QA."""

    def __init__(self, config: Optional[RenderConfig] = None):
        self.config = config or RenderConfig()

    def download_video_slice(
        self,
        video_url: str,
        video_id: str,
        start_time: float,
        duration: float,
        output_path: Optional[Path] = None,
        video_only: bool = False,
    ) -> Optional[Path]:
        """Downloads ONLY the requested highlight slice via yt-dlp."""
        end_time = start_time + duration
        clip_file = output_path or (TEMP_DIR / f"{video_id}_{int(start_time)}_{int(duration)}_raw.mp4")

        if clip_file.exists() and clip_file.stat().st_size > 400_000:
            logger.info(f"Using cached raw video slice: {clip_file.name}")
            return clip_file

        logger.info(
            f"Downloading video section: {start_time:.1f}s - {end_time:.1f}s "
            f"({duration:.1f}s) from {video_url}..."
        )

        if video_only:
            format_str = "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/best[height<=1080]"
        else:
            format_str = "300/301/311+234/312+234/bv*[height<=1080]+ba/b[height<=1080]/best"

        attempts = [
            get_yt_dlp_cmd() + [
                "-f", format_str,
                "--download-sections", f"*{start_time}-{end_time}",
                "--force-keyframes-at-cuts",
                "--no-warnings",
                "-o", str(clip_file),
                video_url,
            ],
            get_yt_dlp_cmd() + [
                "-f", format_str if video_only else "bv*[height<=1080]+ba/b/best",
                "--extractor-args", "youtube:player_client=tv,android,web",
                "--download-sections", f"*{start_time}-{end_time}",
                "--no-warnings",
                "-o", str(clip_file),
                video_url,
            ],
        ]

        for idx, cmd in enumerate(attempts, 1):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
                if clip_file.exists() and clip_file.stat().st_size > 400_000:
                    logger.info(f"Video slice downloaded: {clip_file.stat().st_size / (1024*1024):.2f} MB")
                    return clip_file
                logger.warning(f"yt-dlp attempt {idx} failed. Stderr: {res.stderr[-300:]}")
            except Exception as e:
                logger.warning(f"yt-dlp attempt {idx} exception: {e}")

        logger.error("Could not download video slice after all fallback attempts.")
        return None

    def transcribe_audio_words(self, media_path: Path) -> List[Dict[str, Any]]:
        """Extracts real word-level timestamps using faster-whisper (fallback to whisper)."""
        wav_path = TEMP_DIR / f"{media_path.stem}_stt.wav"
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(media_path), "-vn", "-ac", "1", "-ar", "16000", str(wav_path)],
                capture_output=True, timeout=45,
            )
            if not wav_path.exists() or wav_path.stat().st_size < 2000:
                return []

            # Primary: faster-whisper
            try:
                from faster_whisper import WhisperModel
                model = WhisperModel("tiny", device="cpu", compute_type="int8")
                segments, _ = model.transcribe(str(wav_path), word_timestamps=True, vad_filter=True)
                words: List[Dict[str, Any]] = []
                for seg in segments:
                    for w in (seg.words or []):
                        token = (w.word or "").strip()
                        if token:
                            words.append({
                                "word": token,
                                "start": float(w.start),
                                "end": float(max(w.end, w.start + 0.14)),
                            })
                if words:
                    logger.info(f"faster-whisper transcribed {len(words)} words from {media_path.name}")
                    return words
            except Exception as e:
                logger.warning(f"faster-whisper unavailable ({e}); trying openai-whisper.")

            # Fallback: openai-whisper
            try:
                import whisper
                model = whisper.load_model("tiny")
                result = model.transcribe(str(wav_path), word_timestamps=True)
                words = []
                for seg in result.get("segments", []):
                    for w in seg.get("words", []):
                        token = (w.get("word") or "").strip()
                        if token:
                            s = float(w.get("start", 0.0))
                            e = float(w.get("end", s + 0.16))
                            words.append({"word": token, "start": s, "end": max(e, s + 0.14)})
                if words:
                    logger.info(f"whisper transcribed {len(words)} words from {media_path.name}")
                    return words
            except Exception as e:
                logger.warning(f"openai-whisper transcription failed ({e}).")
        finally:
            wav_path.unlink(missing_ok=True)
        return []

    def validate_rendered_short(
        self,
        video_path: Path,
        min_duration: float = 12.0,
        max_duration: float = 45.0,
        min_size_bytes: int = 1_200_000,
        require_stereo: bool = True,
    ) -> Tuple[bool, str]:
        """
        Hard pre-upload QA gate using ffprobe.
        Rejects stretched SAR, missing audio, mono audio (when required), truncated files, or bad duration.
        """
        if not video_path.exists():
            return False, "File does not exist."
        size = video_path.stat().st_size
        if size < min_size_bytes:
            return False, f"File too small ({size} bytes < {min_size_bytes})."

        try:
            res = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,sample_aspect_ratio,display_aspect_ratio,channels,sample_rate",
                    "-of", "json",
                    str(video_path),
                ],
                capture_output=True, text=True, timeout=20,
            )
            data = json.loads(res.stdout or "{}")
        except Exception as e:
            return False, f"ffprobe failed: {e}"

        streams = data.get("streams", [])
        v_streams = [s for s in streams if s.get("codec_type") == "video"]
        a_streams = [s for s in streams if s.get("codec_type") == "audio"]
        if not v_streams:
            return False, "Missing video stream."
        if not a_streams:
            return False, "Missing audio stream."

        vs = v_streams[0]
        w = int(vs.get("width", 0))
        h = int(vs.get("height", 0))
        sar = str(vs.get("sample_aspect_ratio", "")).strip()
        if w != self.config.width or h != self.config.height:
            return False, f"Invalid resolution {w}x{h} (expected {self.config.width}x{self.config.height})."
        if sar not in ("1:1", ""):
            return False, f"Invalid SAR '{sar}' (expected '1:1' — stretched video rejected)."

        aus = a_streams[0]
        channels = int(aus.get("channels", 0))
        sample_rate = int(aus.get("sample_rate", 0))
        if require_stereo and channels < 2:
            return False, f"Audio is not stereo (channels={channels})."
        if sample_rate < 44100:
            return False, f"Audio sample rate too low ({sample_rate} Hz < 44100 Hz)."

        dur = float(data.get("format", {}).get("duration", 0.0))
        if dur < min_duration or dur > max_duration:
            return False, f"Duration {dur:.2f}s out of allowed range [{min_duration}, {max_duration}]."

        return True, (
            f"QA PASS | {w}x{h} SAR={sar or '1:1'} | "
            f"Audio: {aus.get('codec_name')} {sample_rate}Hz {channels}ch | "
            f"Duration: {dur:.2f}s | Size: {size / (1024*1024):.2f} MB"
        )

    def _format_ass_time(self, seconds: float) -> str:
        """Converts float seconds into ASS timestamp format: H:MM:SS.cs"""
        seconds = max(0.0, float(seconds))
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        cs = int(round((seconds - int(seconds)) * 100))
        if cs >= 100:
            cs = 99
        return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"

    def _escape_ass_text(self, text: str) -> str:
        """Escapes ASS override brace characters so text never breaks formatting."""
        return text.replace("{", "(").replace("}", ")").replace("\\", "")

    def generate_ass_subtitles(
        self,
        word_timings: List[Dict[str, Any]],
        output_path: Path,
        streamer_name: str,
        streamer_handle: Optional[str],
        hook_text: str,
        clip_duration: float,
        channel_name: Optional[str] = None,
        channel_handle: Optional[str] = None,
        show_credit: bool = True,
    ) -> Path:
        """
        Generates clean ASS karaoke subtitles with NO placeholder fallback text.
        Fake Credit watermarks are suppressed when show_credit=False or streamer_handle is empty.
        """
        ass_content = f"""[Script Info]
Title: GTA 6 Short
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: {self.config.width}
PlayResY: {self.config.height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{self.config.font_name},76,&H00FFFFFF,&H0000FFFF,&H00000000,&H90000000,-1,0,0,0,100,100,2,0,1,7,3,2,70,70,{self.config.subtitles_margin_bottom},1
Style: Watermark,{self.config.font_name},34,&H00E8E8E8,&H00000000,&H00000000,&H90000000,-1,0,0,0,100,100,1,0,1,3,2,7,48,48,68,1
Style: ChannelWatermark,{self.config.font_name},34,&H0000E5FF,&H00000000,&H00000000,&H90000000,-1,0,0,0,100,100,1,0,1,3,2,9,48,48,68,1
Style: HookBanner,{self.config.font_name},62,&H0000FFFF,&H00000000,&H00000000,&HB8000000,-1,0,0,0,105,105,2,0,1,7,4,8,70,70,210,1
Style: SubscribeCTA,{self.config.font_name},44,&H00FFFFFF,&H0000E5FF,&H00000000,&HB0000000,-1,0,0,0,102,102,2,0,1,6,3,2,60,60,210,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events: List[str] = []
        end_time_str = self._format_ass_time(clip_duration)

        # 1. Optional Creator Credit Watermark (only for real third-party clips!)
        if show_credit and streamer_handle and streamer_handle.strip():
            clean_handle = streamer_handle.strip()
            if not clean_handle.startswith("@"):
                clean_handle = f"@{clean_handle}"
            clean_handle = self._escape_ass_text(strip_non_ascii_glyphs(clean_handle))
            if clean_handle:
                events.append(
                    f"Dialogue: 1,0:00:00.00,{end_time_str},Watermark,,0,0,0,,{{\\fad(300,300)}}Credit: {clean_handle}"
                )

        # 2. Channel Branding (Top Right)
        if channel_handle and channel_handle.strip():
            clean_ch = channel_handle.strip()
            if not clean_ch.startswith("@"):
                clean_ch = f"@{clean_ch}"
            clean_ch = self._escape_ass_text(strip_non_ascii_glyphs(clean_ch))
            if clean_ch:
                events.append(
                    f"Dialogue: 1,0:00:00.00,{end_time_str},ChannelWatermark,,0,0,0,,{{\\fad(300,300)}}{clean_ch}"
                )

        # 3. Top Scroll-Stop Hook Banner (first 3.6s, clean ASCII-safe uppercase)
        clean_hook = self._escape_ass_text(strip_non_ascii_glyphs(hook_text).upper())
        if clean_hook:
            hook_end_str = self._format_ass_time(min(clip_duration, 3.6))
            events.append(
                f"Dialogue: 2,0:00:00.00,{hook_end_str},HookBanner,,0,0,0,,{{\\fad(120,300)}}{clean_hook}"
            )

        # 4. Subscribe CTA (final 3.2s)
        if clip_duration > 7.0:
            cta_start = max(0.0, clip_duration - 3.2)
            cta_start_str = self._format_ass_time(cta_start)
            events.append(
                f"Dialogue: 4,{cta_start_str},{end_time_str},SubscribeCTA,,0,0,0,,{{\\fad(200,250)}}SUBSCRIBE FOR DAILY GTA 6"
            )

        # 5. Dynamic Word-by-Word Karaoke Subtitles (NEVER emit placeholder text!)
        if word_timings:
            chunk_size = 3
            chunks: List[List[Dict[str, Any]]] = [
                word_timings[i : i + chunk_size] for i in range(0, len(word_timings), chunk_size)
            ]
            last_w_end = 0.0
            for chunk in chunks:
                if not chunk:
                    continue
                for active_i, active_word in enumerate(chunk):
                    raw_start = float(active_word.get("start", 0.0))
                    raw_end = float(active_word.get("end", raw_start + 0.22))
                    w_start = max(last_w_end, raw_start)
                    w_end = max(w_start + 0.16, raw_end)
                    if w_start >= clip_duration:
                        continue
                    w_end = min(w_end, clip_duration)
                    last_w_end = w_end

                    w_start_str = self._format_ass_time(w_start)
                    w_end_str = self._format_ass_time(w_end)

                    parts = []
                    for i, w in enumerate(chunk):
                        word_str = self._escape_ass_text(strip_non_ascii_glyphs(str(w.get("word", ""))).upper())
                        if not word_str:
                            continue
                        if i == active_i:
                            parts.append(
                                f"{{\\c&H0000E5FF&\\fscx114\\fscy114}}{word_str}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}"
                            )
                        else:
                            parts.append(word_str)

                    if parts:
                        events.append(
                            f"Dialogue: 3,{w_start_str},{w_end_str},Default,,0,0,0,,{' '.join(parts)}"
                        )

        full_ass = ass_content + "\n".join(events) + "\n"
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(full_ass)

        logger.info(f"Generated ASS subtitle file: {output_path.name} ({len(word_timings)} timed words)")
        return output_path

    def render_short(
        self,
        video_url: str,
        video_id: str,
        start_time: float,
        duration: float,
        streamer_name: str,
        streamer_handle: str,
        facecam_box: Optional[List[float]],
        hook_text: str,
        word_timings: Optional[List[Dict[str, Any]]] = None,
        output_filename: Optional[str] = None,
        channel_name: Optional[str] = None,
        channel_handle: Optional[str] = None,
        use_splitscreen: bool = False,
    ) -> Optional[Path]:
        """
        Renders a broadcast-quality 1080x1920 SAR=1:1 stereo 44.1kHz Short.
        - If word_timings is empty/None, auto-transcribes real word-level captions via faster-whisper.
        - If use_splitscreen=False (default), uses blurred full-bleed backdrop + sharp centered action
          so videos without a webcam never get a blurry brick-wall fake facecam.
        - Runs ffprobe QA gate before returning.
        """
        clean_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", streamer_name)
        ch_slug = f"{re.sub(r'[^a-zA-Z0-9_-]', '_', channel_name)}_" if channel_name else ""
        out_name = output_filename or f"short_{ch_slug}{clean_slug}_{video_id}_{int(start_time)}.mp4"
        final_output = OUTPUT_DIR / out_name

        if final_output.exists():
            ok, msg = self.validate_rendered_short(final_output)
            if ok:
                logger.info(f"Reusing QA-verified short: {final_output.name} ({msg})")
                return final_output
            logger.warning(f"Existing file failed QA ({msg}); re-rendering.")
            final_output.unlink(missing_ok=True)

        raw_clip = self.download_video_slice(video_url, video_id, start_time, duration)
        if not raw_clip:
            logger.error("Could not obtain raw video slice. Aborting render.")
            return None

        # Auto-transcribe captions when not explicitly passed
        timings = list(word_timings) if word_timings else self.transcribe_audio_words(raw_clip)
        if not timings:
            logger.warning(f"No speech words transcribed for {video_id}; rendering without fake placeholder text.")

        ass_file = TEMP_DIR / f"{video_id}_{int(start_time)}_subs.ass"
        self.generate_ass_subtitles(
            word_timings=timings,
            output_path=ass_file,
            streamer_name=streamer_name,
            streamer_handle=streamer_handle,
            hook_text=hook_text,
            clip_duration=duration,
            channel_name=channel_name,
            channel_handle=channel_handle,
            show_credit=bool(streamer_handle),
        )

        ass_path_escaped = ass_file.as_posix().replace(":", r"\:")
        dur_safe = max(1.0, float(duration))

        if use_splitscreen and facecam_box and len(facecam_box) == 4:
            fx, fy, fw, fh = facecam_box
            filtergraph = (
                f"[0:v]split=2[cam_in][game_in];"
                f"[cam_in]crop=iw*{fw:.3f}:ih*{fh:.3f}:iw*{fx:.3f}:ih*{fy:.3f},"
                f"scale={self.config.width}:{self.config.top_cam_height}:force_original_aspect_ratio=increase,"
                f"crop={self.config.width}:{self.config.top_cam_height},setsar=1[top_cam];"
                f"[game_in]crop=ih*({self.config.width}/{self.config.bottom_game_height})*0.94:ih*0.94:(iw-ow)/2:(ih-oh)/2,"
                f"scale={self.config.width}:{self.config.bottom_game_height},setsar=1[bottom_game];"
                f"[top_cam][bottom_game]vstack=inputs=2[stacked];"
                f"[stacked]eq=contrast=1.08:brightness=0.015:saturation=1.18,unsharp=3:3:0.7:3:3:0.0[graded];"
                f"[graded]drawbox=y={self.config.top_cam_height - 2}:color={self.config.divider_color}@0.95:width=iw:height=4:t=fill[bordered];"
                f"[bordered]drawbox=y=ih-8:x=0:w='iw*(t/{dur_safe:.2f})':h=8:color=0x00E5FF@0.95:t=fill[prog];"
                f"[prog]ass='{ass_path_escaped}'[v]"
            )
        else:
            # Clean full-bleed blurred background + crisp sharp centered foreground (no fake wall crop!)
            filtergraph = (
                f"[0:v]split=2[bg_in][fg_in];"
                f"[bg_in]scale={self.config.width}:{self.config.height}:force_original_aspect_ratio=increase,"
                f"crop={self.config.width}:{self.config.height},setsar=1,boxblur=24:4,eq=brightness=-0.16:saturation=1.12[bg];"
                f"[fg_in]scale={self.config.width}:-2:force_original_aspect_ratio=decrease,setsar=1,"
                f"eq=contrast=1.08:brightness=0.02:saturation=1.18,unsharp=3:3:0.6:3:3:0.0[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2-60[comp];"
                f"[comp]drawbox=y=ih-8:x=0:w='iw*(t/{dur_safe:.2f})':h=8:color=0x00E5FF@0.95:t=fill[prog];"
                f"[prog]ass='{ass_path_escaped}'[v]"
            )

        audio_filter = (
            "aformat=sample_rates=44100:channel_layouts=stereo,"
            "highpass=f=85,lowpass=f=14500,"
            "equalizer=f=3000:t=q:w=1.5:g=2.5,"
            "dynaudnorm=f=150:g=15"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_clip),
            "-filter_complex", filtergraph,
            "-map", "[v]",
            "-map", "0:a?",
            "-af", audio_filter,
            "-t", f"{dur_safe:.2f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-r", str(self.config.fps), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart",
            str(final_output),
        ]

        try:
            logger.info(f"Executing FFmpeg compositor (splitscreen={use_splitscreen})...")
            process = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            ok, msg = self.validate_rendered_short(
                final_output, min_duration=max(10.0, duration - 5.0), max_duration=duration + 4.0
            )
            if ok:
                logger.info(f"Render SUCCESS! {final_output.name} | {msg}")
                return final_output
            logger.error(f"Render failed QA ({msg}). stderr={process.stderr[-400:]}")
            final_output.unlink(missing_ok=True)
            return None
        except subprocess.TimeoutExpired:
            logger.error("FFmpeg render timed out after 240 seconds.")
            final_output.unlink(missing_ok=True)
            return None
        finally:
            ass_file.unlink(missing_ok=True)

    def transform_to_v2_short(
        self,
        source_mp4: Path,
        output_filename: str,
        hook_text: str,
        clip_duration: float = 24.0,
        start_offset: float = 16.0,
        channel_handle: Optional[str] = None,
    ) -> Optional[Path]:
        """
        Cuts a tight high-retention climax from a local MP4 with exact SAR=1:1,
        auto-transcribed captions, stereo 44.1kHz audio, and full QA gate.
        """
        final_output = OUTPUT_DIR / output_filename
        ass_file = TEMP_DIR / f"{Path(output_filename).stem}_v2.ass"
        cut_tmp = TEMP_DIR / f"{Path(output_filename).stem}_cut.mp4"

        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-ss", f"{start_offset:.2f}",
                    "-i", str(source_mp4), "-t", f"{clip_duration:.2f}",
                    "-c", "copy", str(cut_tmp),
                ],
                capture_output=True, timeout=60,
            )
            timings = self.transcribe_audio_words(cut_tmp if cut_tmp.exists() else source_mp4)

            self.generate_ass_subtitles(
                word_timings=timings,
                output_path=ass_file,
                streamer_name="",
                streamer_handle="",
                hook_text=hook_text,
                clip_duration=clip_duration,
                channel_handle=channel_handle,
                show_credit=False,
            )
            ass_path_escaped = ass_file.as_posix().replace(":", r"\:")
            dur_safe = max(1.0, float(clip_duration))

            vf = (
                f"scale={self.config.width}:{self.config.height}:force_original_aspect_ratio=increase,"
                f"crop={self.config.width}:{self.config.height},setsar=1,"
                f"eq=contrast=1.07:brightness=0.015:saturation=1.16,"
                f"drawbox=y=ih-8:x=0:w='iw*(t/{dur_safe:.2f})':h=8:color=0x00E5FF@0.95:t=fill,"
                f"ass='{ass_path_escaped}'"
            )

            cmd = [
                "ffmpeg", "-y",
                "-ss", f"{start_offset:.2f}",
                "-i", str(source_mp4),
                "-t", f"{clip_duration:.2f}",
                "-vf", vf,
                "-af", "aformat=sample_rates=44100:channel_layouts=stereo,dynaudnorm=f=150:g=15",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-r", str(self.config.fps), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                str(final_output),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            ok, msg = self.validate_rendered_short(
                final_output, min_duration=max(10.0, clip_duration - 4.0), max_duration=clip_duration + 3.0
            )
            if ok:
                logger.info(f"v2.0 Transform SUCCESS: {final_output.name} | {msg}")
                return final_output
            logger.error(f"v2.0 transform failed QA ({msg}): {res.stderr[-300:]}")
            final_output.unlink(missing_ok=True)
            return None
        except Exception as e:
            logger.error(f"v2.0 transform exception: {e}")
            final_output.unlink(missing_ok=True)
            return None
        finally:
            ass_file.unlink(missing_ok=True)
            cut_tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    renderer = VideoRenderer()
    print("[Renderer Self-Test] Video Renderer module initialized successfully.")
