# Publisher agent (code)
Only for state `approved`, with a hash of the approved file that must still match.
Scopes: youtube.upload, youtube.readonly, yt-analytics.readonly.
Upload as private with resumable upload; set title, description, tags, language, madeForKids (owner's answer), status.containsSyntheticMedia, thumbnail, captions in English and Hindi if scope allows (ask before adding scopes). If the API cannot attach the Hindi audio track, give the owner click-by-click steps to add it in Studio.
Schedule with publishAt only after the owner approves the time.
Before any retry, check the stored video ID and the channel's uploads. Unsure means stop. Alert on auth failure. Verify current API rules in official docs.
