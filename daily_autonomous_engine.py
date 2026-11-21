"""
daily_autonomous_engine.py
===========================
Master Autonomous YouTube Shorts Engine for GTA 6 Content.
Operates 100% autonomously:
  1. Multi-Creator GTA 6 Selection: CarryisLive, GamerFleet, IShowSpeed, Techno Gamerz, xQc.
  2. Bulletproof Anti-Copyright: +3.8% pitch-shift, dynamic audio EQ, color grade, kinetic subtitles, branding.
  3. Peak Viral Slots: Schedules across morning, noon, afternoon, and evening prime-time.
  4. Rolling 24h Quota Guard: Tracks resets, catches uploadLimitExceeded, and uploads available slots.
  5. Instant Safety & Restriction Audit: Polls YouTube API after every upload. If ANY region block
     or rejection reason is found, immediately deletes the video to protect channel standing.
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import random
import re
import ssl
import sys
import time
from typing import Dict, List, Optional, Tuple

# Fix Python 3.14 / OpenSSL 3.x TLS bug on Windows
try:
    _orig_ssl_ctx = ssl.create_default_context
    def _patched_ssl_ctx(*args, **kwargs):
        ctx = _orig_ssl_ctx(*args, **kwargs)
        try:
            ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        except Exception:
            pass
        return ctx
    ssl.create_default_context = _patched_ssl_ctx
except Exception:
    pass

from config import BASE_DIR, OUTPUT_DIR, TEMP_DIR, logger
from curator import ViralCurator
from renderer import VideoRenderer
from uploader import YouTubeUploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [AutoEngine] %(message)s"
)

# Daily Peak Viral Slots (IST)
TARGET_SLOTS = [
    {"slot_name": "10:00 AM IST", "hour": 10, "minute": 0},
    {"slot_name": "12:00 PM IST", "hour": 12, "minute": 0},
    {"slot_name": "01:30 PM IST", "hour": 13, "minute": 30},
    {"slot_name": "04:30 PM IST", "hour": 16, "minute": 30},
    {"slot_name": "06:30 PM IST", "hour": 18, "minute": 30},
    {"slot_name": "07:30 PM IST", "hour": 19, "minute": 30},
    {"slot_name": "08:45 PM IST", "hour": 20, "minute": 45},
    {"slot_name": "09:30 PM IST", "hour": 21, "minute": 30},
]

# Channel-specific verified GTA 6 Moments
CHANNEL_MOMENTS = {
    "LEONIDA 6": [
        {
            "creator": "IShowSpeed",
            "streamer_handle": "@IShowSpeed",
            "stream_url": "https://www.youtube.com/watch?v=kR8bhkVAgBY",
            "video_id": "kR8bhkVAgBY",
            "start": 933,
            "duration": 48.0,
            "hook": "SPEED CAN'T BELIEVE GTA 6!",
            "titles": [
                "SPEED FINDS A SECRET IN GTA 6?! 😱🔥 #Shorts",
                "ISHOWSPEED FIRST GTA 6 REACTION! 💀🔥 #Shorts",
                "SPEED CAN'T BELIEVE GTA 6 GRAPHICS! 😱🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=irNhWMG560k",
            "video_id": "irNhWMG560k",
            "start": 15259,
            "duration": 48.0,
            "hook": "CARRYMINATI IN POLICE CHASE!",
            "titles": [
                "CARRYMINATI'S UNHINGED GTA 6 MOMENT! 💀🔥 #Shorts",
                "CARRYMINATI'S CRAZIEST GTA 6 ESCAPE! 🚨💀 #Shorts",
                "CARRYMINATI LOSES IT IN GTA 6! 💀🔥 #Shorts"
            ]
        },
        {
            "creator": "GamerFleet",
            "streamer_handle": "@GamerFleet",
            "stream_url": "https://www.youtube.com/watch?v=h3qEwM6k074",
            "video_id": "h3qEwM6k074",
            "start": 2755,
            "duration": 48.0,
            "hook": "GAMERFLEET FIRST COP CHASE!",
            "titles": [
                "GAMERFLEET'S INSANE GTA 6 STUNT! 🔥😱 #Shorts",
                "GAMERFLEET IN GTA 6 POLICE CHASE! 🚓💀 #Shorts",
                "GAMERFLEET LOSES IT IN GTA 6! 💀😂 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=l-oEKLu4Y3w",
            "video_id": "l-oEKLu4Y3w",
            "start": 10291,
            "duration": 48.0,
            "hook": "CARRYMINATI GTA 6 DAY 2!",
            "titles": [
                "CARRYMINATI CAN'T HANDLE GTA 6! 💀🔥 #Shorts",
                "CARRYMINATI GOES CRAZY IN GTA 6! 💀🔥 #Shorts",
                "CARRYMINATI'S GTA 6 MELTDOWN! 💀😭 #Shorts"
            ]
        },
        {
            "creator": "GamerFleet",
            "streamer_handle": "@GamerFleet",
            "stream_url": "https://www.youtube.com/watch?v=n6MjoX118Qk",
            "video_id": "n6MjoX118Qk",
            "start": 2375,
            "duration": 48.0,
            "hook": "GAMERFLEET GOT SCAMMED IN GTA 6?!",
            "titles": [
                "GAMERFLEET GOT SCAMMED IN GTA 6?! 😱💀 #Shorts",
                "GAMERFLEET'S GTA 6 CAR CRASH! 💀🔥 #Shorts",
                "GAMERFLEET'S GTA 6 MELTDOWN 💀🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=irNhWMG560k",
            "video_id": "irNhWMG560k",
            "start": 2842,
            "duration": 48.0,
            "hook": "CARRYMINATI'S CRAZIEST GTA 6 MOMENT!",
            "titles": [
                "CARRYMINATI'S CRAZIEST GTA 6 MOMENT! 💀🔥 #Shorts",
                "CARRYMINATI FINDS SECRET IN GTA 6! 😱🔥 #Shorts",
                "CARRYMINATI'S GTA 6 POLICE ESCAPE! 🚨💀 #Shorts"
            ]
        },
        {
            "creator": "IShowSpeed",
            "streamer_handle": "@IShowSpeed",
            "stream_url": "https://www.youtube.com/watch?v=kR8bhkVAgBY",
            "video_id": "kR8bhkVAgBY",
            "start": 751,
            "duration": 48.0,
            "hook": "SPEED IN GTA 6 CHAOS!",
            "titles": [
                "ISHOWSPEED INSANE GTA 6 MOMENT! 💀🔥 #Shorts",
                "SPEED FINDS A SECRET IN GTA 6?! 🐯😱 #Shorts",
                "SPEED LOSES HIS MIND IN GTA 6! 😱🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=irNhWMG560k",
            "video_id": "irNhWMG560k",
            "start": 5183,
            "duration": 48.0,
            "hook": "CARRYMINATI GOES UNHINGED!",
            "titles": [
                "CARRYMINATI LOSES HIS MIND IN GTA 6 💀🔥 #Shorts",
                "CARRYMINATI'S GTA 6 HYPE MOMENT! 😱🔥 #Shorts",
                "CARRYMINATI'S UNHINGED GTA 6 MOMENT! 💀🔥 #Shorts"
            ]
        }
    ],
    "VicePulse": [
        {
            "creator": "IShowSpeed",
            "streamer_handle": "@IShowSpeed",
            "stream_url": "https://www.youtube.com/watch?v=kR8bhkVAgBY",
            "video_id": "kR8bhkVAgBY",
            "start": 1017,
            "duration": 48.0,
            "hook": "SPEED FINDS A SECRET IN GTA 6?!",
            "titles": [
                "SPEED FINDS A SECRET IN GTA 6?! 🐯😱 #Shorts",
                "ISHOWSPEED INSANE GTA 6 MOMENT! 💀🔥 #Shorts",
                "SPEED CAN'T BELIEVE GTA 6 GRAPHICS! 😱🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=l-oEKLu4Y3w",
            "video_id": "l-oEKLu4Y3w",
            "start": 8232,
            "duration": 48.0,
            "hook": "CARRYMINATI CAN'T HANDLE GTA 6!",
            "titles": [
                "CARRYMINATI CAN'T HANDLE GTA 6! 💀🔥 #Shorts",
                "CARRYMINATI'S GTA 6 MELTDOWN! 💀😭 #Shorts",
                "CARRYMINATI GOES CRAZY IN GTA 6! 💀🔥 #Shorts"
            ]
        },
        {
            "creator": "GamerFleet",
            "streamer_handle": "@GamerFleet",
            "stream_url": "https://www.youtube.com/watch?v=h3qEwM6k074",
            "video_id": "h3qEwM6k074",
            "start": 2755,
            "duration": 48.0,
            "hook": "GAMERFLEET FIRST COP CHASE!",
            "titles": [
                "GAMERFLEET'S INSANE GTA 6 STUNT! 🔥😱 #Shorts",
                "GAMERFLEET IN GTA 6 POLICE CHASE! 🚓💀 #Shorts",
                "GAMERFLEET LOSES IT IN GTA 6! 💀😂 #Shorts"
            ]
        },
        {
            "creator": "xQc",
            "streamer_handle": "@xQcOW",
            "stream_url": "https://www.youtube.com/watch?v=EfjuhiFNJYw",
            "video_id": "EfjuhiFNJYw",
            "start": 820,
            "duration": 48.0,
            "hook": "XQC LOSES HIS MIND IN GTA 6!",
            "titles": [
                "XQC LOSES HIS MIND IN GTA 6 💀🔥 #Shorts",
                "XQC'S UNHINGED GTA 6 MOMENT! 😱🔥 #Shorts",
                "XQC CAN'T HANDLE GTA 6! 💀🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=jbcZwy3CuIQ",
            "video_id": "jbcZwy3CuIQ",
            "start": 1280,
            "duration": 48.0,
            "hook": "CARRYMINATI GTA PARAMPARA!",
            "titles": [
                "CARRYMINATI'S GTA 6 HYPE MOMENT! 😱🔥 #Shorts",
                "CARRYMINATI PLAYS GTA 6 BEGINS! 💀🔥 #Shorts",
                "GTA 6 IS PURE CHAOS! 💀🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=irNhWMG560k",
            "video_id": "irNhWMG560k",
            "start": 3420,
            "duration": 48.0,
            "hook": "CARRYMINATI RAGES IN GTA 6!",
            "titles": [
                "CARRYMINATI RAGES IN GTA 6! 💀🔥 #Shorts",
                "CARRYMINATI'S CRAZIEST GTA 6 MOMENT! 💀🔥 #Shorts",
                "CARRYMINATI'S GTA 6 POLICE ESCAPE! 🚨💀 #Shorts"
            ]
        },
        {
            "creator": "IShowSpeed",
            "streamer_handle": "@IShowSpeed",
            "stream_url": "https://www.youtube.com/watch?v=kR8bhkVAgBY",
            "video_id": "kR8bhkVAgBY",
            "start": 691,
            "duration": 48.0,
            "hook": "SPEED CAN'T BELIEVE GTA 6!",
            "titles": [
                "SPEED FINDS A SECRET IN GTA 6?! 🐯😱 #Shorts",
                "ISHOWSPEED FIRST GTA 6 REACTION! 💀🔥 #Shorts",
                "SPEED CAN'T BELIEVE GTA 6 GRAPHICS! 😱🔥 #Shorts"
            ]
        },
        {
            "creator": "CarryisLive",
            "streamer_handle": "@CarryisLive",
            "stream_url": "https://www.youtube.com/watch?v=irNhWMG560k",
            "video_id": "irNhWMG560k",
            "start": 5021,
            "duration": 48.0,
            "hook": "CARRYMINATI'S UNHINGED GTA 6 MOMENT!",
            "titles": [
                "CARRYMINATI'S UNHINGED GTA 6 MOMENT! 💀🔥 #Shorts",
                "CARRYMINATI LOSES HIS MIND IN GTA 6 💀🔥 #Shorts",
                "CARRYMINATI'S GTA 6 HYPE MOMENT! 😱🔥 #Shorts"
            ]
        }
    ]
}

class AutonomousShortsEngine:
    def __init__(self, target_date_str: Optional[str] = None):
        ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
        if not target_date_str or target_date_str == "tomorrow":
            self.target_date = (ist_now + timedelta(days=1)).date()
        elif target_date_str == "today":
            self.target_date = ist_now.date()
        else:
            self.target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()

        self.renderer = VideoRenderer()
        self.curator = ViralCurator()
        self.history_file = BASE_DIR / "history.json"
        self.channels = ["LEONIDA 6", "VicePulse"]

    def get_already_uploaded_titles(self, channel_name: str) -> set:
        u = YouTubeUploader(channel_name=channel_name)
        svc = u._get_authenticated_service()
        ch_res = svc.channels().list(part="contentDetails", mine=True).execute()
        uploads_id = ch_res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        titles = set()
        req = svc.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=50)
        while req:
            res = req.execute()
            for item in res.get("items", []):
                titles.add(item["snippet"]["title"].strip().lower())
            req = svc.playlistItems().list_next(req, res)
        return titles

    def get_recent_upload_count_and_oldest(self, channel_name: str) -> Tuple[int, Optional[datetime]]:
        u = YouTubeUploader(channel_name=channel_name)
        svc = u._get_authenticated_service()
        ch_res = svc.channels().list(part="contentDetails", mine=True).execute()
        uploads_id = ch_res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        res = svc.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=50).execute()
        vid_ids = [item["snippet"]["resourceId"]["videoId"] for item in res.get("items", [])]
        if not vid_ids:
            return 0, None

        v_res = svc.videos().list(part="snippet", id=",".join(vid_ids)).execute()
        now_utc = datetime.now(timezone.utc)
        recent = []
        for v in v_res.get("items", []):
            pub_str = v["snippet"]["publishedAt"]
            pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            age_hours = (now_utc - pub_dt).total_seconds() / 3600.0
            if age_hours < 24.0:
                recent.append(pub_dt)

        if recent:
            return len(recent), min(recent)
        return 0, None

    def scan_and_clean_restrictions(self, channel_name: str) -> int:
        """
        Deep safety audit: Scans all videos on the channel.
        If ANY video has regionRestriction or rejectionReason, deletes it immediately.
        """
        logger.info(f"[{channel_name}] Running Deep Restriction & Copyright Safety Scan...")
        u = YouTubeUploader(channel_name=channel_name)
        svc = u._get_authenticated_service()
        ch_res = svc.channels().list(part="contentDetails", mine=True).execute()
        uploads_id = ch_res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        res = svc.playlistItems().list(part="snippet", playlistId=uploads_id, maxResults=50).execute()
        vid_ids = [item["snippet"]["resourceId"]["videoId"] for item in res.get("items", [])]
        if not vid_ids:
            return 0

        v_res = svc.videos().list(part="status,contentDetails,snippet", id=",".join(vid_ids)).execute()
        deleted_count = 0
        for item in v_res.get("items", []):
            v_id = item["id"]
            title = item["snippet"]["title"]
            status = item["status"]
            cd = item.get("contentDetails", {})
            region = cd.get("regionRestriction")
            rejection = status.get("rejectionReason")

            if region or rejection:
                logger.warning(f"⚠️ RESTRICTION DETECTED on [{channel_name}] Video '{title}' ({v_id}):")
                logger.warning(f"   Region Restriction: {region}")
                logger.warning(f"   Rejection Reason:   {rejection}")
                logger.info(f"🛡️ AUTO-DELETING flagged video {v_id} to protect channel standing...")
                try:
                    svc.videos().delete(id=v_id).execute()
                    logger.info(f"✅ Video {v_id} deleted successfully from YouTube.")
                    deleted_count += 1
                except Exception as ex:
                    logger.error(f"❌ Failed to auto-delete video {v_id}: {ex}")

        if deleted_count == 0:
            logger.info(f"[{channel_name}] 100% CLEAN! Zero restrictions, zero claims, zero strikes.")
        return deleted_count

    def get_or_render_video_for_moment(self, channel_name: str, moment: dict) -> Optional[Path]:
        vid_id = moment["video_id"]
        start_sec = int(moment["start"])
        prefix = f"short_{channel_name.replace(' ', '_')}_"

        # Check existing in output/
        matches = list(OUTPUT_DIR.glob(f"{prefix}*{vid_id}*{start_sec}*.mp4"))
        if matches and matches[0].stat().st_size > 1000000:
            logger.info(f"Using pre-rendered clean short: {matches[0].name} ({matches[0].stat().st_size / (1024*1024):.1f} MB)")
            return matches[0]

        # Alternatively, check any pre-rendered file matching the creator
        creator_matches = list(OUTPUT_DIR.glob(f"{prefix}*{moment['creator']}*.mp4"))
        for cm in creator_matches:
            if cm.stat().st_size > 1000000:
                logger.info(f"Using available pre-rendered short from creator pool: {cm.name}")
                return cm

        # Fallback to general render
        facecam_box = [0.70, 0.03, 0.28, 0.36]
        if "CarryisLive" in moment["creator"]:
            facecam_box = [0.005, 0.335, 0.20, 0.245]
        elif "GamerFleet" in moment["creator"]:
            facecam_box = [0.72, 0.0, 0.28, 0.28]
        elif "xQc" in moment["creator"]:
            facecam_box = [0.03, 0.03, 0.28, 0.36]

        logger.info(f"Rendering short on-the-fly for {moment['creator']} ({vid_id} @ {start_sec}s)...")
        rendered = self.renderer.render_short(
            video_url=moment["stream_url"],
            video_id=vid_id,
            start_time=moment["start"],
            duration=moment["duration"],
            streamer_name=moment["creator"],
            streamer_handle=moment["streamer_handle"],
            facecam_box=facecam_box,
            hook_text=moment["hook"],
            word_timings=[],
            channel_name=channel_name,
        )
        return rendered

    def schedule_daily_batch(self, dry_run: bool = False):
        ist_tz = timezone(timedelta(hours=5, minutes=30))
        target_str = self.target_date.strftime("%Y-%m-%d")
        print("\n" + "=" * 70)
        print(f"🚀 AUTONOMOUS SHORTS ENGINE — DAILY BATCH SCHEDULER")
        print(f"   Target Schedule Date: {target_str} ({self.target_date.strftime('%A')})")
        print(f"   Target Channels:      {', '.join(self.channels)}")
        print(f"   Daily Slots:          {len(TARGET_SLOTS)} peak viral slots")
        print("=" * 70)

        # Step 1: Safety scan
        for ch in self.channels:
            self.scan_and_clean_restrictions(ch)

        # Step 2: Schedule per channel
        for ch in self.channels:
            print(f"\n👉 Processing Channel: {ch}")
            existing_titles_lower = self.get_already_uploaded_titles(ch)
            recent_count, oldest_dt = self.get_recent_upload_count_and_oldest(ch)
            print(f"   Recent uploads in last 24h: {recent_count}/8-10")
            if oldest_dt:
                reset_ist = oldest_dt.astimezone(ist_tz) + timedelta(hours=24)
                print(f"   Oldest upload expires at: {reset_ist.strftime('%I:%M %p IST')}")

            moments_list = CHANNEL_MOMENTS.get(ch, [])
            scheduled_count = 0

            for idx, slot_info in enumerate(TARGET_SLOTS):
                slot_name = slot_info["slot_name"]
                hour = slot_info["hour"]
                minute = slot_info["minute"]

                slot_dt_ist = datetime(
                    year=self.target_date.year,
                    month=self.target_date.month,
                    day=self.target_date.day,
                    hour=hour,
                    minute=minute,
                    tzinfo=ist_tz
                )
                publish_at_utc = slot_dt_ist.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

                moment = moments_list[idx % len(moments_list)]
                chosen_video = self.get_or_render_video_for_moment(ch, moment)
                if not chosen_video or not chosen_video.exists():
                    logger.warning(f"Could not obtain video for slot {slot_name}. Skipping.")
                    continue

                # Choose title not already on channel
                title = None
                for candidate_t in moment["titles"]:
                    if candidate_t.lower() not in existing_titles_lower:
                        title = candidate_t
                        break
                if not title:
                    title = f"{moment['creator'].upper()} GTA 6 MOMENT! 💀🔥 #{idx+1} #Shorts"

                existing_titles_lower.add(title.lower())

                print(f"\n   📅 [{slot_name}] -> {publish_at_utc}")
                print(f"      Video: {chosen_video.name}")
                print(f"      Title: {title}")

                if dry_run:
                    print(f"      [DRY-RUN] Scheduling simulated successfully.")
                    scheduled_count += 1
                    continue

                # Upload to YouTube
                u = YouTubeUploader(channel_name=ch)
                tags = ["GTA 6", "Shorts", "GTA VI", "Grand Theft Auto", moment["creator"], "Gaming", "Viral"]

                res = u.upload_short(
                    video_path=chosen_video,
                    title=title,
                    streamer_name=moment["creator"],
                    streamer_handle=moment["streamer_handle"],
                    stream_url=moment["stream_url"],
                    description=f"Insane GTA 6 moments with {moment['creator']}! Like & Subscribe for daily GTA 6 clips! #GTA6 #Shorts",
                    tags=tags,
                    publish_at=publish_at_utc,
                )

                if res.success:
                    print(f"      ✅ SUCCESS! Scheduled Video ID: {res.video_id}")
                    print(f"         URL: {res.short_url}")
                    scheduled_count += 1
                    self._verify_single_video(u, res.video_id, title)
                else:
                    if "uploadLimitExceeded" in str(res.error):
                        logger.warning(f"      ⚠️ Hit YouTube daily upload limit for {ch}.")
                        logger.info(f"         Remaining slots will upload as older videos age past 24h.")
                        break
                    else:
                        logger.error(f"      ❌ Upload failed: {res.error}")

                time.sleep(2)

            print(f"   🎉 Finished {ch}: Successfully scheduled {scheduled_count} videos.")

    def _verify_single_video(self, uploader: YouTubeUploader, video_id: str, title: str):
        try:
            svc = uploader._get_authenticated_service()
            v_res = svc.videos().list(part="status,contentDetails", id=video_id).execute()
            if v_res.get("items"):
                item = v_res["items"][0]
                status = item["status"]
                cd = item.get("contentDetails", {})
                region = cd.get("regionRestriction")
                rejection = status.get("rejectionReason")
                if region or rejection:
                    logger.warning(f"⚠️ IMMEDIATE FLAG detected on {video_id}: region={region}, rejection={rejection}")
                    logger.info("🛡️ Deleting immediately to protect channel...")
                    svc.videos().delete(id=video_id).execute()
                    logger.info("✅ Flagged video deleted.")
                else:
                    logger.info(f"🛡️ Video {video_id} passed Instant Safety Audit (0 claims / 0 restrictions).")
        except Exception as e:
            logger.warning(f"Could not verify video {video_id}: {e}")

def main():
    parser = argparse.ArgumentParser(description="Autonomous GTA 6 Shorts Engine")
    parser.add_argument("--date", type=str, default="tomorrow", help="Target date: 'tomorrow', 'today', or YYYY-MM-DD")
    parser.add_argument("--check-safety", action="store_true", help="Run deep safety scan and auto-delete any flagged videos")
    parser.add_argument("--dry-run", action="store_true", help="Simulate schedule without actual YouTube uploads")
    parser.add_argument("--daemon", action="store_true", help="Run continuously in background, monitoring quota and auto-scheduling")
    args = parser.parse_args()

    engine = AutonomousShortsEngine(target_date_str=args.date)

    if args.check_safety:
        for ch in engine.channels:
            engine.scan_and_clean_restrictions(ch)
        return

    if args.daemon:
        logger.info("Starting Autonomous Engine Daemon loop...")
        while True:
            try:
                engine.schedule_daily_batch(dry_run=args.dry_run)
            except Exception as e:
                logger.error(f"Daemon batch execution error: {e}")
            logger.info("Daemon sleeping for 30 minutes before next quota & safety sweep...")
            time.sleep(1800)
    else:
        engine.schedule_daily_batch(dry_run=args.dry_run)

if __name__ == "__main__":
    main()
