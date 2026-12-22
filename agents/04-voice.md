# Voice agent (code, not an LLM)
Generate one WAV per scene with Kokoro (fallback Piper), for English and for the Hindi localisation. Verify the voice licence allows commercial use and record it in `assets.json`.
Keep a pronunciation dictionary for tool names. Normalise to about -14 LUFS. Fail on empty, clipped or unusually short audio.
Make a 20-second sample of 3 voices per language once; the owner chooses.
