#!/usr/bin/env python3
"""Build docs/feed.xml from episodes.json.

Each episode needs: guid, title, pub ("YYYY-MM-DD HH:MM:SS", Asia/Shanghai),
source, file (release asset name), release (release tag), slug.
Optional: lang (transcript language), description.
A <podcast:transcript> tag is added only when docs/transcripts/<slug>.vtt exists.
Byte length and duration are read from the local MP3 in audio_dir (default ../release-assets).
"""
import json, os, subprocess, sys
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "..", "release-assets")
SH = timezone(timedelta(hours=8))

def probe(path):
    size = os.path.getsize(path)
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).decode().strip())
    return size, dur

def hms(sec):
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

def rfc2822(pub):
    dt = datetime.strptime(pub, "%Y-%m-%d %H:%M:%S").replace(tzinfo=SH)
    return format_datetime(dt)

def main():
    m = json.load(open(os.path.join(ROOT, "episodes.json"), encoding="utf-8"))
    ch = m["channel"]
    eps = sorted(m["episodes"], key=lambda e: e["pub"], reverse=True)
    out = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append('<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:podcast="https://podcastindex.org/namespace/1.0" xmlns:atom="http://www.w3.org/2005/Atom">')
    out.append("  <channel>")
    out.append(f"    <title>{escape(ch['title'])}</title>")
    out.append(f"    <link>{escape(ch['link'])}</link>")
    out.append(f"    <description>{escape(ch['description'])}</description>")
    out.append(f"    <language>{escape(ch.get('language', 'zh-cn'))}</language>")
    out.append(f"    <itunes:author>{escape(ch.get('author', ''))}</itunes:author>")
    out.append("    <itunes:explicit>false</itunes:explicit>")
    out.append(f'    <atom:link href="{escape(ch["feed_url"])}" rel="self" type="application/rss+xml"/>')
    newest = None
    items = []
    missing_audio = []
    with_vtt = 0
    for e in eps:
        path = os.path.join(AUDIO_DIR, e["file"])
        if not os.path.exists(path):
            missing_audio.append(e["file"])
            size, dur = e.get("bytes"), e.get("duration")
            if size is None or dur is None:
                raise SystemExit(f"missing audio and no cached bytes/duration: {e['file']}")
        else:
            size, dur = probe(path)
            e["bytes"], e["duration"] = size, round(dur, 3)
        pub = rfc2822(e["pub"])
        if newest is None:
            newest = pub
        desc = e.get("description") or f"来源：{e['source']}"
        url = f"{m['audio_base']}/{e['release']}/{e['file']}"
        item = ["    <item>"]
        item.append(f"      <title>{escape(e['title'])}</title>")
        item.append(f'      <guid isPermaLink="false">{escape(e["guid"])}</guid>')
        item.append(f"      <pubDate>{pub}</pubDate>")
        item.append(f"      <description>{escape(desc)}</description>")
        item.append(f"      <link>{escape(e['source'])}</link>")
        item.append(f'      <enclosure url="{escape(url)}" length="{int(size)}" type="audio/mpeg"/>')
        item.append(f"      <itunes:duration>{hms(float(dur))}</itunes:duration>")
        item.append("      <itunes:explicit>false</itunes:explicit>")
        vtt = os.path.join(ROOT, "docs", "transcripts", e["slug"] + ".vtt")
        if os.path.exists(vtt) and os.path.getsize(vtt) > 10:
            lang = e.get("lang", "zh")
            turl = f"{m['transcript_base']}/{e['slug']}.vtt"
            item.append(f'      <podcast:transcript url="{escape(turl)}" type="text/vtt" language="{escape(lang)}"/>')
            with_vtt += 1
        item.append("    </item>")
        items.append("\n".join(item))
    if newest:
        out.append(f"    <lastBuildDate>{newest}</lastBuildDate>")
    out.extend(items)
    out.append("  </channel>")
    out.append("</rss>")
    docs = os.path.join(ROOT, "docs")
    os.makedirs(docs, exist_ok=True)
    feed = os.path.join(docs, "feed.xml")
    open(feed, "w", encoding="utf-8").write("\n".join(out) + "\n")
    ET.parse(feed)
    json.dump(m, open(os.path.join(ROOT, "episodes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"wrote {feed}: {len(eps)} episodes, {with_vtt} with transcripts")
    if missing_audio:
        print("audio not local (used cached size/duration):", ", ".join(missing_audio))

if __name__ == "__main__":
    main()
