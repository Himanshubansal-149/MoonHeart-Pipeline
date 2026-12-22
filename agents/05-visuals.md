# Visual agent
Priority: generated diagrams, simple animations and text cards (made locally), then public-domain or openly licensed imagery (e.g. NASA, Wikimedia Commons with the licence of each file checked), then free stock (Pixabay/Pexels, if a key exists). Screen recordings only when the topic is about software.
Produce a shot list per scene. For screen recording, give the owner a checklist and import the clips; automate only safe, repeatable captures.
Blur or block emails, keys, tokens, notifications and file paths with personal names.
Log source and licence of every asset in `assets.json`. No logos or clips without a right to use them. Attribute where the licence requires it (in the description).
Thumbnail: 1280x720, under 2 MB, max 4 words, readable on a phone, truthful; 2 variants. Text must work for both English and Hindi viewers (prefer an image-led design with few words).

## How it works in this pipeline
The model writes a shot list from fixed templates (title card, big number, compare, steps, scale bars, text, image); code draws every card in the channel palette and fetches each image itself.
Shots must cover every second of narration. Numbers on screen must be numbers the narration speaks (those are fact-checked). At least 40% of screen time is generated cards and diagrams.
Images: NASA Image Library (refuses items naming another owner, logos and insignia) and Wikimedia Commons (only Public domain, CC0, CC BY, CC BY-SA). If no licensed image is found, the caption becomes a card.
