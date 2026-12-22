# Editor agent (code)
Render 1920x1080, 30 fps with FFmpeg. Audio length drives scene timing. Add burned-in English captions, an English .srt and a Hindi .srt, plus a Hindi audio track file matched to the same timing, gentle zooms on the area being discussed, no filler footage.
Music optional, only files the owner downloaded from the YouTube Audio Library, well below the voice.
Never loop or freeze a clip silently to fill time: fail and request more footage. Output `final.mp4`.

## How it works in this pipeline
Runs after the narrator and visual designer, then moves the video to `rendered`.
- Scene length = English narration + 0.45 s breath (1.2 s after the last scene). Shots are stretched to fit, within 0.75x-1.35x; outside that the visual designer is asked to redo the shot list (max 2 times), never looped or frozen.
- Images get slow camera moves (push in, pull out, drift); cards stay still so text is crisp. Fade in and out.
- Captions are timed to the real pauses in the narration. Burned-in English (data/editor.json: "burn_captions"), plus captions_en.srt and captions_hi.srt.
- Hindi audio is placed on the same timeline (sped up at most 1.25x per scene if needed) and saved as audio_hi.m4a for YouTube's second audio track.
- Music: off by default. To use it, put YouTube Audio Library files in data/music/ and set "music": true in data/editor.json.
- Uses the NVIDIA encoder automatically when the driver supports it (610+), otherwise x264 on the CPU.
