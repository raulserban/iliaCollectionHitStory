"""Publish the next due HitStory carousel to Instagram.

Runs in GitHub Actions. Reads schedule.json, finds the oldest song whose
date + time (Europe/Bucharest) has passed and that is not in posted.json yet,
publishes its slides as a carousel with the caption, and records the result in
posted.json so a song is never posted twice.

schedule.json entry:
  {"number": 1, "title": "Gary Moore - Empty Rooms", "date": "2027-01-15",
   "time": "18:00", "slides": 7, "caption": "..."}
Slides live in songs/NNN/1.jpg ... songs/NNN/<slides>.jpg (JPEG, 4:5).

Environment:
  IG_TOKEN     access token (GitHub secret)
  IG_USER_ID   Instagram professional account ID
  SONG_NUMBER  optional: publish this song number instead of the next due one
  DRY_RUN      "true" = create the media containers but do NOT publish
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

GRAPH = "https://graph.facebook.com/v27.0"
REPO_RAW = "https://raw.githubusercontent.com/raulserban/iliaCollectionHitStory/main"
HERE = os.path.dirname(os.path.abspath(__file__))
TZ = ZoneInfo("Europe/Bucharest")
MIN_GAP = datetime.timedelta(minutes=90)  # never two posts closer than this

TOKEN = os.environ["IG_TOKEN"].strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "17841413523473830").strip()
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"
SONG_NUMBER = os.environ.get("SONG_NUMBER", "").strip()


def log(msg):
    print(msg.replace(TOKEN, "***"), flush=True)


def api(method, path, params=None, attempts=4):
    params = dict(params or {})
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params)
    url = f"{GRAPH}/{path}"
    for i in range(1, attempts + 1):
        try:
            if method == "GET":
                req = urllib.request.Request(f"{url}?{data}")
            else:
                req = urllib.request.Request(url, data=data.encode(), method="POST")
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            log(f"HTTP {e.code} on {method} {path} (attempt {i}): {body}")
            if e.code < 500 and e.code != 429:
                raise SystemExit(f"Instagram API error: {body}".replace(TOKEN, "***"))
        except (urllib.error.URLError, TimeoutError) as e:
            log(f"Network error on {method} {path} (attempt {i}): {e}")
        time.sleep(10 * i)
    raise SystemExit(f"Giving up on {method} {path}")


def wait_finished(container_id, label):
    for _ in range(30):
        st = api("GET", container_id, {"fields": "status_code"}).get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"{label}: container status {st}")
        time.sleep(5)
    raise SystemExit(f"{label}: container not ready in time")


def due_at(s):
    d = datetime.date.fromisoformat(s["date"])
    hh, mm = map(int, s.get("time", "18:00").split(":"))
    return datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)


def main():
    schedule = json.load(open(os.path.join(HERE, "schedule.json")))
    posted_path = os.path.join(HERE, "posted.json")
    posted = json.load(open(posted_path)) if os.path.exists(posted_path) else {}
    now = datetime.datetime.now(TZ)

    if not schedule:
        log("schedule.json is empty - nothing to publish yet.")
        return

    if SONG_NUMBER:
        song = next((s for s in schedule if s["number"] == int(SONG_NUMBER)), None)
        if not song:
            raise SystemExit(f"Song {SONG_NUMBER} not in schedule")
    else:
        # Rule: a song may go out LATE, never EARLY. One post per run at most.
        due = [s for s in schedule if due_at(s) <= now and f"{s['number']:03d}" not in posted]
        if not due:
            nxt = min((s for s in schedule if due_at(s) > now), key=due_at, default=None)
            log(f"Nothing due now ({now:%Y-%m-%d %H:%M} Bucharest). Next: "
                + (f"{nxt['number']:03d} at {due_at(nxt):%Y-%m-%d %H:%M}" if nxt else "none"))
            return
        song = min(due, key=due_at)
        last = max((v.get("timestamp") or "" for v in posted.values()), default="")
        if last:
            last_dt = datetime.datetime.strptime(last, "%Y-%m-%dT%H:%M:%S%z")
            if now - last_dt < MIN_GAP:
                log(f"{song['number']:03d} is due, but the last post was at "
                    f"{last_dt.astimezone(TZ):%H:%M}. Waiting (min. 90 min between posts).")
                return
        late = int((now - due_at(song)).total_seconds() // 60)
        log(f"{song['number']:03d} was due at {due_at(song):%Y-%m-%d %H:%M} ({late} min late).")

    num = f"{song['number']:03d}"
    if num in posted and not DRY_RUN:
        log(f"Song {num} already posted: {posted[num].get('permalink')}. Skipping.")
        return

    log(f"Song {num} - {song['title']} | dry_run={DRY_RUN}")
    recent = api("GET", f"{IG_USER_ID}/media", {"fields": "caption,permalink", "limit": "5"})
    for m in recent.get("data", []):
        if (m.get("caption") or "").strip() == song["caption"].strip() and not DRY_RUN:
            log(f"Song {num} already on Instagram: {m.get('permalink')}. Skipping.")
            return

    children = []
    for i in range(1, int(song.get("slides", 7)) + 1):
        url = f"{REPO_RAW}/songs/{num}/{i}.jpg"
        c = api("POST", f"{IG_USER_ID}/media", {"image_url": url, "is_carousel_item": "true"})
        log(f"  slide {i}: container {c['id']}")
        children.append(c["id"])
    for i, cid in enumerate(children, 1):
        wait_finished(cid, f"slide {i}")

    carousel = api("POST", f"{IG_USER_ID}/media", {
        "media_type": "CAROUSEL",
        "children": ",".join(children),
        "caption": song["caption"],
    })
    wait_finished(carousel["id"], "carousel")
    log(f"  carousel container {carousel['id']} ready")

    if DRY_RUN:
        log("DRY RUN OK - everything is ready, nothing was published.")
        return

    media = api("POST", f"{IG_USER_ID}/media_publish", {"creation_id": carousel["id"]})
    info = api("GET", media["id"], {"fields": "permalink,timestamp"})
    log(f"PUBLISHED song {num}: {info.get('permalink')}")
    posted[num] = {"title": song["title"], "media_id": media["id"],
                   "permalink": info.get("permalink"), "timestamp": info.get("timestamp")}
    with open(posted_path, "w") as f:
        json.dump(posted, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
