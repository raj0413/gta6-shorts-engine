"""
ai_shorts_generator.py (v4.1 — Scene-Matched Multi-Trailer GTA 6 Shorts Engine)
===============================================================================
Upgrades over v4.0:
  1. Expands verified clean B-roll pool from 9 shots (Trailer 1 only) to 29 TAGGED,
     text-free, cinematic shots across ALL 3 official Rockstar trailers:
       - Trailer 1 (QdBZY2fkU-0)
       - Trailer 2 (VQRLujxTm3c)
       - Launch Trailer (rz1B4B2yBZY)
     (Video-only downloads — zero licensed music, zero Content ID risk.)
  2. Script-to-Visual Scene Matching: scores all 29 shots against the script/hook/title
     so Frame 1 ALWAYS matches the hook and cuts diversify across all 3 trailers.
  3. Post-Launch 2027 Content Framing: drops outdated "before launch / leaks" scripts in
     favor of real GTA 6 gameplay details, secrets, mechanics, and player tips.
  4. Keeps every v4.0 quality guarantee: boundary="WordBoundary" (edge-tts v7+),
     exact 1080x1920 SAR=1:1, auto-synthesized copyright-free stereo 44.1kHz BGM,
     zero fake @ViceNews credits, cross-channel similarity duplicate blocking, QA gate.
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
        "focus": "hidden GTA 6 details, Vice City map secrets, NPC realism, and visual discoveries (GTA 6 is OUT NOW)",
        "voices": ["en-US-ChristopherNeural", "en-US-GuyNeural"],
        "angles": [
            "a hidden detail on Vice City's beaches or boardwalk most GTA 6 players walk right past",
            "why Leonida's neon skyline and ocean lighting look shockingly real in GTA 6",
            "an unbelievable NPC routine or beach crowd reaction players discovered in GTA 6",
            "a wild stunt spot involving dirt bikes, planes, or marinas inside GTA 6",
            "a subtle convenience store or city street detail Rockstar sneaked into GTA 6",
            "why the Vice City night skyline hits differently from every other open-world game",
        ],
    },
    "VicePulse": {
        "focus": "high-stakes GTA 6 gameplay mechanics, police AI, Lucia & Jason heist tips, and player mistakes (GTA 6 is OUT NOW)",
        "voices": ["en-US-EricNeural", "en-US-BrianMultilingualNeural"],
        "angles": [
            "why GTA 6 police chases punish sloppy getaway drivers way faster than GTA 5",
            "the smartest way to pull off Lucia and Jason store heists without getting cornered",
            "a realistic car trunk, fuel, or vehicle mechanic that ruins reckless players in GTA 6",
            "the #1 mistake players make during high-speed night escapes in Vice City",
            "how rooftop, helicopter, and motorcycle escapes completely change wanted chases in GTA 6",
            "why GTA 6 combat, jail, and wanted consequences make players rethink every crime",
        ],
    },
}

# Official Rockstar video-only B-roll sources (audio stripped completely; zero Content ID risk)
# Tuple: (youtube_id, local_path, exact_letterbox_crop_filter_from_cropdetect)
BROLL_SOURCES = {
    "trailer1": ("QdBZY2fkU-0", BROLL_DIR / "gta6_trailer1.mp4", ""),
    "trailer2": ("VQRLujxTm3c", BROLL_DIR / "gta6_trailer2.mp4", "crop=1920:864:0:108,"),
    "launch": ("rz1B4B2yBZY", BROLL_DIR / "gta6_launch.mp4", "crop=1920:960:0:60,"),
}

# 29 visually verified, 100% CLEAN, text-free cinematic shots mapped from contact sheets.
# Format: (source_key, start_sec, duration_sec, tags_list)
TAGGED_BROLL_SHOTS: List[Tuple[str, float, float, List[str]]] = [
    # Trailer 1 (QdBZY2fkU-0)
    ("trailer1", 11.2, 3.2, ["beach", "city", "skyline", "map", "ocean", "crowd", "vice", "leonida", "day", "detail"]),
    ("trailer1", 19.0, 3.3, ["beach", "crowd", "npc", "detail", "ocean", "water", "people", "realistic", "leonida", "walk"]),
    ("trailer1", 23.2, 3.1, ["car", "drive", "night", "neon", "city", "skyline", "highway", "road", "vice"]),
    ("trailer1", 31.2, 3.2, ["neon", "car", "cars", "night", "city", "street", "npc", "crowd", "lighting", "vice"]),
    ("trailer1", 43.2, 3.1, ["car", "drift", "chaos", "street", "action", "chase", "reckless", "escape", "smoke"]),
    ("trailer1", 60.6, 2.5, ["jason", "car", "drive", "highway", "road", "fuel", "trunk", "vehicle", "day"]),
    ("trailer1", 63.4, 3.0, ["bike", "dirt", "highway", "stunt", "crowd", "wheelie", "road", "chase", "escape"]),
    ("trailer1", 67.2, 3.0, ["lucia", "jason", "heist", "rob", "store", "crime", "action", "duo", "partner"]),
    ("trailer1", 74.8, 2.8, ["lucia", "jason", "heist", "rob", "store", "action", "police", "wanted", "escape", "cornered"]),

    # Trailer 2 (VQRLujxTm3c)
    ("trailer2", 7.0, 3.1, ["truck", "car", "drive", "map", "street", "neighborhood", "day", "leonida", "vehicle"]),
    ("trailer2", 14.0, 3.0, ["npc", "character", "crowd", "realistic", "detail", "routine", "leonida", "day"]),
    ("trailer2", 27.5, 3.1, ["jason", "car", "drive", "highway", "road", "getaway", "driver", "sunset", "vehicle"]),
    ("trailer2", 34.5, 3.1, ["beach", "gym", "muscle", "workout", "npc", "crowd", "realism", "realistic", "detail", "day"]),
    ("trailer2", 42.0, 3.0, ["city", "street", "car", "drive", "highway", "traffic", "lighting", "vice", "map"]),
    ("trailer2", 62.5, 3.1, ["lucia", "jason", "duo", "story", "sunset", "palm", "leonida", "vice", "character"]),
    ("trailer2", 76.5, 3.0, ["lucia", "jason", "duo", "bar", "night", "story", "lighting", "character", "crowd"]),
    ("trailer2", 104.5, 3.1, ["police", "cop", "cops", "wanted", "arrest", "busted", "jail", "prison", "law", "crime"]),
    ("trailer2", 111.5, 3.0, ["lucia", "fight", "combat", "action", "jail", "prison", "brawl", "training", "mistake"]),
    ("trailer2", 118.5, 3.1, ["truck", "car", "night", "chase", "getaway", "escape", "police", "action", "speed", "reckless"]),
    ("trailer2", 139.5, 3.1, ["bike", "motorcycle", "plane", "sky", "stunt", "escape", "action", "chase", "heist", "spot"]),
    ("trailer2", 146.5, 3.1, ["lucia", "jason", "car", "getaway", "night", "drive", "heist", "escape", "police", "driver"]),

    # Launch Trailer (rz1B4B2yBZY)
    ("launch", 4.0, 3.0, ["boat", "marina", "water", "ocean", "map", "leonida", "day", "aerial", "skyline", "spot"]),
    ("launch", 12.0, 3.1, ["ocean", "water", "plane", "seaplane", "beach", "sunset", "lighting", "map", "physics", "leonida"]),
    ("launch", 16.0, 3.0, ["city", "skyline", "night", "neon", "vice", "map", "lighting", "aerial", "building", "open"]),
    ("launch", 20.0, 2.8, ["car", "supercar", "fast", "race", "speed", "street", "vehicle", "fuel", "trunk"]),
    ("launch", 24.0, 3.1, ["lucia", "jason", "car", "drive", "duo", "day", "sunset", "vice", "getaway", "driver"]),
    ("launch", 48.0, 3.0, ["bike", "dirt", "stunt", "jump", "air", "palm", "sunset", "action", "escape", "spot"]),
    ("launch", 60.0, 2.8, ["heist", "action", "duo", "lucia", "jason", "fire", "chaos", "fight", "combat"]),
    ("launch", 68.0, 3.0, ["helicopter", "rooftop", "skyline", "city", "night", "action", "heist", "police", "chase", "escape"]),
]

FALLBACK_TOPICS_BY_CHANNEL = {
    "LEONIDA 6": [
        {
            "title": "The Beach Detail Most GTA 6 Players Walk Past #Shorts",
            "hook": "MISSED THIS BEACH DETAIL",
            "script": "Stop sprinting across the GTA 6 beach and watch the NPCs around you for ten seconds. People work out, walk dogs, react to passing noise, and crowd the boardwalk with totally different routines depending on the hour. That ocean haze and sunlight shift turns every stroll into a movie scene. Which spot in Leonida is your favorite? Subscribe for daily GTA 6.",
        },
        {
            "title": "Why GTA 6 Night Skyline Hits Different #Shorts",
            "hook": "LOOK AT THAT SKYLINE",
            "script": "Fly over Vice City at night in GTA 6 and stare at how far the neon city actually stretches. Every rooftop, highway bridge, and waterfront marina reflects warm glow across the ocean water without looking flat or copied. It makes Los Santos feel tiny by comparison. Have you explored the marina at sunset yet? Subscribe for daily GTA 6.",
        },
        {
            "title": "This Insane GTA 6 Stunt Spot Changes Everything #Shorts",
            "hook": "TRY THIS STUNT SPOT",
            "script": "Most players rush straight into GTA 6 missions and completely skip the wild stunt lines near the highway and marina. Grab a dirt bike at sunset and you can launch across bridges, chase low-flying planes, and escape cops straight through narrow alleys. Which ride do you use for stunts? Subscribe for daily GTA 6.",
        },
    ],
    "VicePulse": [
        {
            "title": "Why GTA 6 Police Catch Sloppy Drivers Instantly #Shorts",
            "hook": "COPS CATCH YOU FAST",
            "script": "Old GTA 5 getaway habits will get you busted fast in GTA 6. The police react faster, box off narrow night streets, and punish reckless drivers who crash one block after a store heist. If you do not plan a clean vehicle swap or helicopter route, that chase ends inside jail fast. What is your best escape trick? Subscribe for daily GTA 6.",
        },
        {
            "title": "The #1 Mistake On Lucia And Jason Heists #Shorts",
            "hook": "STOP MAKING THIS MISTAKE",
            "script": "Rushing inside a convenience store without scouting your exit is the fastest way to ruin a Lucia and Jason heist in GTA 6. One sloppy turn traps both partners while police close the street outside. Park your getaway car facing traffic, keep the engine angle clean, and move fast before sirens surround the block. Play smart or get busted? Subscribe for daily GTA 6.",
        },
        {
            "title": "Why Night Chases In GTA 6 Feel Brutal #Shorts",
            "hook": "NIGHT CHASES ARE BRUTAL",
            "script": "Getting spotted at night in Vice City feels completely different from daytime escapes in GTA 6. Dark alleys hide sudden roadblocks, neon traffic blinds your corners, and helicopters light up every rooftop you try to hide on. One tiny crash sends your wanted level spiraling out of control. Can you survive five stars at midnight? Subscribe for daily GTA 6.",
        },
    ],
}


def _title_tokens(title: str) -> Set[str]:
    clean = re.sub(r"[^a-z0-9\s]", " ", (title or "").lower())
    return {w for w in clean.split() if len(w) > 2 and w not in STOPWORDS}


def is_title_too_similar(candidate: str, existing_titles_lower: Set[str], threshold: float = 0.60) -> bool:
    """Rejects exact duplicates AND near-duplicate rephrases via Jaccard overlap."""
    cand_norm = candidate.strip().lower()
    if not cand_norm or cand_norm in existing_titles_lower:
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
        """Generates a unique, post-launch 2027 GTA 6 Shorts script tailored to the channel."""
        profile = CHANNEL_PROFILES.get(channel_name, CHANNEL_PROFILES["LEONIDA 6"])

        if GEMINI_API_KEY:
            try:
                from google import genai
                client = genai.Client(api_key=GEMINI_API_KEY)
                angle = random.choice(profile["angles"])
                recent_sample = ", ".join(sorted(list(existing_titles_lower))[-14:])
                prompt = (
                    f"You are writing a high-retention YouTube Short in 2027 (GTA 6 is ALREADY OUT) for a channel focused on: {profile['focus']}.\n"
                    f"Topic angle: {angle}.\n"
                    f"Do NOT repeat or paraphrase these existing titles: [{recent_sample}].\n"
                    f"Strict rules:\n"
                    f"1. NEVER say 'before launch', 'when GTA 6 drops', 'leaks', or 'rumors'. Talk about GTA 6 as a playable game right now.\n"
                    f"2. Start immediately with a punchy curiosity-gap hook (max 12 words, no 'Hey guys').\n"
                    f"3. Total script: 52 to 66 words (~20-24s spoken naturally).\n"
                    f"4. End with a quick comment question + 'Subscribe for daily GTA 6.'\n"
                    f"5. Title: under 55 chars, strong curiosity gap, end with #Shorts, NO emojis.\n"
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

    def _ensure_broll_bank(self) -> Dict[str, Tuple[Path, str]]:
        """Ensures all 3 official Rockstar video-only trailers are cached locally/on cloud."""
        available: Dict[str, Tuple[Path, str]] = {}
        for key, (vid_id, path, lb_crop) in BROLL_SOURCES.items():
            if path.exists() and path.stat().st_size > 2_000_000:
                available[key] = (path, lb_crop)
                continue
            dl = self.renderer.download_video_slice(
                f"https://www.youtube.com/watch?v={vid_id}",
                vid_id,
                0.0,
                168.0 if key == "trailer2" else 91.0,
                output_path=path,
                video_only=True,
            )
            if dl and dl.exists() and dl.stat().st_size > 2_000_000:
                available[key] = (dl, lb_crop)
        logger.info(f"B-roll bank ready: {sorted(available.keys())} ({len(available)}/3 official trailers)")
        return available

    def _select_matched_shots(
        self,
        available_bank: Dict[str, Tuple[Path, str]],
        hook: str,
        title: str,
        script: str,
        target_duration: float,
    ) -> List[Tuple[Path, str, float, float, str]]:
        """
        Scores every tagged shot across all available trailers against the script text.
        Shot #1 (0-3s scroll-stopper) prioritizes hook/title keywords strongly.
        Enforces trailer diversity (avoids repeating consecutive shots from the same trailer when possible).
        """
        hook_text = f"{hook} {title}".lower()
        body_text = script.lower()
        hook_words = set(re.findall(r"[a-z]{3,}", hook_text))
        body_words = set(re.findall(r"[a-z]{3,}", body_text))

        scored: List[Tuple[float, str, float, float, List[str]]] = []
        for src_key, start, dur, tags in TAGGED_BROLL_SHOTS:
            if src_key not in available_bank:
                continue
            tag_set = set(tags)
            score = 0.0
            for t in tag_set:
                if t in hook_words:
                    score += 4.0
                elif t in hook_text:
                    score += 2.5
                if t in body_words:
                    score += 1.6
                elif t in body_text:
                    score += 0.8
            # Tiny random tiebreaker so identical themes still vary visuals across runs
            score += random.uniform(0.0, 1.2)
            scored.append((score, src_key, start, dur, tags))

        scored.sort(key=lambda x: x[0], reverse=True)

        selected: List[Tuple[Path, str, float, float, str]] = []
        total = 0.0
        last_src = ""
        used_keys: Set[Tuple[str, float]] = set()

        # Pass 1: greedy highest-score with trailer alternation
        while total < target_duration + 1.0 and len(selected) < 12:
            pick = None
            for cand in scored:
                s, sk, st, d, tags = cand
                if (sk, st) in used_keys:
                    continue
                if len(available_bank) > 1 and sk == last_src:
                    continue
                pick = cand
                break
            if pick is None:
                for cand in scored:
                    if (cand[1], cand[2]) not in used_keys:
                        pick = cand
                        break
            if pick is None:
                break
            s, sk, st, d, tags = pick
            used_keys.add((sk, st))
            last_src = sk
            p, lb_crop = available_bank[sk]
            selected.append((p, lb_crop, st, d, f"{sk}@{st:.1f}s({','.join(tags[:2])})"))
            total += d

        logger.info(f"Matched {len(selected)} shots to script: {[x[4] for x in selected[:4]]}...")
        return selected

    def _build_multiscene_bg(
        self,
        target_duration: float,
        out_bg: Path,
        hook: str = "",
        title: str = "",
        script: str = "",
    ) -> bool:
        """Builds a fast-paced, script-matched multi-trailer 1080x1920 SAR=1:1 silent video track."""
        bank = self._ensure_broll_bank()
        seg_files: List[Path] = []
        try:
            plan: List[Tuple[Path, str, float, float, bool]] = []
            if bank:
                matched = self._select_matched_shots(bank, hook, title, script, target_duration)
                plan = [(p, lb, st, d, False) for p, lb, st, d, _label in matched]
            else:
                locals_list = sorted(
                    [
                        p for p in OUTPUT_DIR.glob("short_*.mp4")
                        if "_ai_" not in p.name and "_v2_" not in p.name and "_v4_" not in p.name and p.stat().st_size > 15_000_000
                    ],
                    key=lambda p: p.stat().st_size,
                    reverse=True,
                )
                if not locals_list:
                    logger.error("No B-roll or local gameplay clips available.")
                    return False
                random.shuffle(locals_list)
                n_segs = max(5, int(target_duration // 3.1) + 1)
                for i in range(n_segs):
                    src = locals_list[i % len(locals_list)]
                    src_dur = self._get_media_duration(src)
                    plan.append((src, "", random.uniform(4.0, max(5.0, src_dur - 5.0)), 3.2, True))

            for idx, (src, lb_crop, start, dur, is_splitscreen) in enumerate(plan):
                seg_out = TEMP_DIR / f"{out_bg.stem}_seg{idx}.mp4"
                zoom = 1.07 if (idx % 2 == 1) else 1.00
                if is_splitscreen:
                    crop_expr = f"crop=1080:1240:0:680,crop=iw*{0.92/zoom:.3f}:ih*{0.92/zoom:.3f}:(iw-ow)/2:(ih-oh)/2,"
                else:
                    # Strip baked-in cinemascope black bars FIRST, then zoom/crop cleanly to full-bleed 9:16
                    crop_expr = (
                        f"{lb_crop}"
                        f"crop=iw/{zoom:.3f}:ih/{zoom:.3f}:(iw-ow)/2:(ih-oh)/2,"
                        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    )
                vf = (
                    f"{crop_expr}"
                    f"scale=1080:1920,setsar=1,"
                    f"eq=contrast=1.07:brightness=0.0:saturation=1.18,"
                    f"unsharp=3:3:0.5:3:3:0.0"
                )
                # Fast-coarse + exact-fine seek avoids AV1 keyframe snapping onto wrong scene
                coarse_ss = max(0.0, start - 2.0)
                fine_ss = start - coarse_ss
                cmd = [
                    "ffmpeg", "-y",
                    "-ss", f"{coarse_ss:.2f}",
                    "-i", str(src),
                    "-ss", f"{fine_ss:.2f}",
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
                logger.info(f"Built scene-matched multi-trailer B-roll ({len(seg_files)} cuts, {target_duration:.1f}s).")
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
        """Generates a QA-verified, scene-matched multi-trailer GTA 6 Short."""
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

        if not self._build_multiscene_bg(
            dur, bg_mp4, hook=meta["hook"], title=meta["title"], script=meta["script"]
        ):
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
                "-stream_loop", "-1", "-i", str(bgm_file),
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
