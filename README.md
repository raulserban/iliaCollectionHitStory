# iliaCollections | HitStory

Automated publishing for the Instagram page **@iliacollections.hitstory**: the story behind the hit, as a carousel.

**Status:** scripts only. No songs and no start date yet; `schedule.json` is empty, so the scheduled runs do nothing.

## How it works

- GitHub Actions runs `publish.py` every 30 minutes between 07:15 and 23:45 Bucharest.
- Each song in `schedule.json` has a date and a time. A run publishes at most one song: the oldest one whose time has passed and that is not in `posted.json` yet. Late is possible, early never, twice never.

## Adding a song

1. Put the slides in `songs/NNN/1.jpg … N.jpg` (JPEG, 4:5, e.g. 1080×1350), e.g. `songs/001/`.
2. Add an entry to `schedule.json`:
   ```json
   {"number": 1, "title": "Gary Moore - Empty Rooms", "date": "2027-01-15",
    "time": "18:00", "slides": 7, "caption": "... #hashtags"}
   ```

## Files

| Path | What it is |
|---|---|
| `songs/NNN/` | the carousel slides for song NNN |
| `schedule.json` | number, title, date, time, slide count and caption for each song |
| `posted.json` | log of what was published (created by the bot) |
| `publish.py` | the publishing script |
| `check_token.py` | diagnostic: shows which account `IG_TOKEN` can reach (never prints the token) |
| `.github/workflows/` | `publish.yml` (the schedule) and `check-token.yml` (manual token check) |

## Common tasks

- **Check the token:** Actions → *Check token* → *Run workflow*.
- **Test a song without publishing:** Actions → *Publish HitStory* → *Run workflow* → song number, leave "Test only" checked.
- **New token:** Settings → Secrets and variables → Actions → `IG_TOKEN` → Update.
