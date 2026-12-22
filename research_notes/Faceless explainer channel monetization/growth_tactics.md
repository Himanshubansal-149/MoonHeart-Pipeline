# Evidence-Based Growth Tactics for a New Faceless Explainer Channel (EN + Hindi audio), as of Dec 2026

Evidence labels used throughout: **[OFFICIAL]** = YouTube or Google staff, Help Center, blog.youtube. **[STUDY]** = creator-tool or industry dataset (vidIQ, 1of10, AIR, Metricool), often by vendors and usually correlational. **[ANECDOTE]** = a single creator or channel case. Dates appear where known.

## 1. What YouTube officially says about recommendations (satisfaction, CTR vs AVD, new channels, Shorts vs long-form)

### Takeaway
YouTube says recommendations are "pulled" for each viewer and each session, not "pushed" to an audience. No single metric decides them. CTR and watch time still count, but they are weighed against satisfaction signals (surveys, likes and dislikes) and that weighting varies by viewer and context. Shorts and long-form are recommended largely separately. There is a one-way bridge: recent long-form videos can be shown to people who watch the channel's Shorts.

### Cited Findings
- [OFFICIAL, Jan 2025] Todd Beaupré, YouTube's Senior Director of Growth & Discovery, told Rene Ritchie that recommendations are about "pulling" content for each viewer. Satisfaction is "how do they feel about the time they're spending". Signals include "likes, dislikes, these survey responses". Time of day and device are also signals. Older videos can become "relevant again", sometimes for a different audience. — [Search Engine Journal summary of Creator Insider interview](https://www.searchenginejournal.com/how-youtubes-recommendation-system-works-in-2025/538379/)
- [OFFICIAL, Jan 2025] Beaupré says recommendations now use LLM technology to understand what a video contains, so the system relies less on memorised viewer-video patterns ("more like the expert chef and less like the… memorized recipe"). — [SEJ](https://www.searchenginejournal.com/how-youtubes-recommendation-system-works-in-2025/538379/)
- [OFFICIAL, Jan 2025] Beaupré advises judging performance over "90 days or more" because seasonality and dips are normal. — [SEJ](https://www.searchenginejournal.com/how-youtubes-recommendation-system-works-in-2025/538379/)
- [OFFICIAL, Sep 1 2026] Creator Insider, "YouTube Algorithm 2026", Beaupré with Ritchie:
  - "No metric on its own is a good indicator of value."
  - "We don't want to just assume that all time is valuable."
  - Ranking weights are not the same for one viewer at different times.
  - In the first hour, "videos are reaching people who've never watched the channel before".
  - "We're not basing decisions just on those initial moments."
  - Subscribers click a channel's uploads "probably" about 10% of the time or less ("even your best videos, 90% of the time, your subscribed audience isn't deciding to watch").
  - Suggested videos on the watch page are the top place where people watch channels they subscribe to. The subscriptions feed is much smaller.
  - YouTube runs "hundreds of experiments", including one that capped how often a single video is recommended to a viewer at 8.
  - "Viewers don't want to be picking up the remote every five to 10 minutes", which is in favour of series and bingeable formats.
  - YouTube is not deliberately pushing longer videos ("We want the data to tell us that answer").
  - Caveat: PPC Land notes the interview gives no underlying data for any of these figures.
  - Source: [PPC Land report](https://ppc.land/subscribers-skip-90-of-uploads-in-their-feed-youtube-director-says/); [video](https://www.youtube.com/watch?v=rHLjxrbXmmY)
- [OFFICIAL, Help Center] The listed inputs are viewing behaviour, likes, dislikes, subscriptions and feedback, including satisfaction surveys. The system tries to understand a viewer's interests across Shorts, long videos, live streams and posts. — [YouTube Help: Good to know about recommendations](https://support.google.com/youtube/answer/16559651); [How YouTube Works: recommendations](https://www.youtube.com/intl/ALL_ca/howyoutubeworks/recommendations/)
- [OFFICIAL, Help Center] Thumbnail Test & Compare deliberately reports watch-time share rather than CTR, "because watch time includes both" CTR and retention. This shows that CTR alone is not the target. — [YouTube Help: Test & compare thumbnails](https://support.google.com/youtube/answer/13861714)
- [OFFICIAL, Dec 2025, quoted] Rene Ritchie: "If you over-index on CTR, it could become click-bait, which could tank retention, and hurt performance." YouTube's "packaging" idea treats the title, thumbnail and first 30 seconds as one unit. — [SEJ, Dec 22 2025](https://www.searchenginejournal.com/do-faces-help-youtube-thumbnails-heres-what-the-data-says/563944/)
- [ACADEMIC, 2016, older] Covington, Adams and Sargin, "Deep Neural Networks for YouTube Recommendations" (RecSys 2016). It describes a two-stage system: candidate generation, then ranking. Ranking was trained on **expected watch time** rather than click probability, specifically to avoid rewarding clickbait. Today's system has added satisfaction signals on top of this. — [Google Research](https://research.google/pubs/deep-neural-networks-for-youtube-recommendations/)
- [OFFICIAL, 2023] Shorts and long-form each have their own recommendation system, and engagement with one does not directly boost the other. YouTube separated Shorts watch history from long-form history because the audiences differ. Todd Sherman, Shorts product lead, said in 2023 that Shorts engagement does not necessarily lift long-form ranking. — [SEJ: Shorts algorithm Q&A](https://www.searchenginejournal.com/youtube-shorts-algorithm/543939/); [TechCrunch, Aug 2023](https://techcrunch.com/2023/08/25/youtube-demystifies-the-shorts-algorithm-views-and-answers-other-creator-questions/)
- [OFFICIAL, Aug 2022] There is a one-way bridge. Recommendations shown to Shorts viewers can include **recent long-form videos from channels they watch in Shorts**. — [vidIQ report on the YouTube update](https://vidiq.com/blog/post/youtube-recommends-long-form-videos-shorts-viewers)
- [OFFICIAL, 2021, older] YouTube's "On YouTube's recommendation system" post (Cristos Goodrow) explains "valued watchtime" and says millions of viewer surveys are used to train satisfaction prediction. — [blog.youtube](https://blog.youtube/inside-youtube/on-youtubes-recommendation-system/)

### Inferences
- A new channel does not need subscribers to get reach. Beaupré says first-hour impressions already go to non-subscribers, and subscribers click only about 10% of the time anyway. The practical levers are packaging and satisfaction: viewers should feel the promise was delivered.
- Explainer content probably benefits from survey-type signals ("Was this helpful?"), because a clear, accurate payoff tends to earn positive survey answers even when the video is shorter.
- Beaupré's "series" remark and the strength of suggested-video traffic favour multi-part topics and tightly linked playlists.

### Gaps
- YouTube has published no official rule for new-channel "exploration" (how many test impressions a new video gets). A vidIQ blog (Jan 2025) claims YouTube actively favours new content from up-and-coming channels, but that is third-party interpretation: [vidIQ](https://vidiq.com/blog/post/new-creators-youtube/).
- Survey question wording ("Was this video helpful?") comes only from secondary sources.
- Whether a Shorts view links to long-form growth for an individual channel is not quantified officially.

## 2. Titles and thumbnails: Test & Compare, CTR benchmarks, faces, text, curiosity gaps

### Takeaway
YouTube's native A/B tool now tests up to three titles, three thumbnails, or combinations of the two. It picks the winner by watch-time share, not CTR. The official CTR range is 2–10% for half of all channels and videos. Large datasets show that faces are not a universal win, so a faceless channel loses little by design.

### Cited Findings
- [OFFICIAL] Test & Compare thumbnail testing was announced at VidCon 2023 and rolled out to all channels in 2024. — [TubeFilter, Jul 2025](https://www.tubefilter.com/2025/07/16/youtube-feature-test-and-compare-titles-thumbnails/); [SEJ thumbnail rollout](https://www.searchenginejournal.com/youtube-rolls-out-thumbnail-a-b-testing-to-all-channels/519281/)
- [OFFICIAL, Help page] Title testing details:
  - A limited group got title testing in July 2025, and it then rolled out globally to creators with Advanced Features in late 2025. One secondary source gives Dec 2025 as the wide-rollout date, which I could not confirm.
  - Limits: up to 3 variants, a test runs up to 2 weeks, desktop Studio only, long-form only.
  - Not available for Made for Kids, age-restricted or private videos.
  - Requires Advanced Features (phone or ID verification).
  - Sources: [YouTube Help: A/B test titles & thumbnails](https://support.google.com/youtube/answer/16391400); [SEJ: title A/B testing global](https://www.searchenginejournal.com/youtube-title-a-b-testing-rolls-out-globally-to-creators/562571/); [vidIQ](https://vidiq.com/blog/post/youtube-launches-new-title-testing-tool)
- [OFFICIAL] How results are reported:
  - "Winner" means the variant clearly outperformed on watch-time share with statistical significance.
  - "Preferred" means it likely did better but the result is not significant.
  - Variants are shown at the same time, unlike third-party sequential tests.
  - Results can differ because of statistical variation and because a video's audience changes over time.
  - Source: [YouTube Help 13861714](https://support.google.com/youtube/answer/13861714)
- [OFFICIAL] "Half of all channels and videos on YouTube have an impressions CTR that can range between 2% and 10%". The range is wider for new videos or channels (less than about a week old, or under 100 views). CTR varies by content type, audience and traffic surface. — [YouTube Help: Impressions & CTR FAQ](https://support.google.com/youtube/answer/7628154)
- [OFFICIAL, Sep 2026] Even established channels see only about 10% CTR from subscribers. — [PPC Land](https://ppc.land/subscribers-skip-90-of-uploads-in-their-feed-youtube-director-says/)
- [STUDY, 1of10, 2025 data] More than 300,000 "viral" 2025 videos from tens of thousands of channels, scored by outlier score (views vs. the channel median):
  - Thumbnails with and without faces perform **about the same** overall.
  - Faces helped only above a certain subscriber threshold, and only modestly.
  - Results vary by niche: finance did better with faces, business did worse.
  - Thumbnails with multiple faces beat single-face ones.
  - Education is not broken out.
  - Source: [SEJ, Dec 22 2025](https://www.searchenginejournal.com/do-faces-help-youtube-thumbnails-heres-what-the-data-says/563944/)
- [STUDY, 1of10 blog] Faces are not a guaranteed CTR boost. Vlogs with extreme expressions do best. Tech, education and news lean towards neutral thumbnails. — [1of10](https://1of10.com/blog/should-you-use-your-face-in-your-youtube-thumbnails)
- [STUDY, vidIQ, Jul 2026] Of 500 "breakout" thumbnails, 69% used a face, rising to 75% of the top 100 and 80% of the top 50. This measures how common faces are among winners, not whether faces cause the win, and vidIQ says the thumbnail is only one factor. — [vidIQ thumbnail study](https://vidiq.com/research/youtube-thumbnail-study/)
- [STUDY vs STUDY conflict] A vidIQ post (Dec 3 2025) claimed "your face in the thumbnail is probably killing your views" without data. 1of10's dataset contradicts it. — [SEJ](https://www.searchenginejournal.com/do-faces-help-youtube-thumbnails-heres-what-the-data-says/563944/)
- [ANECDOTE, Veritasium, Aug 2021, older] "Clickbait is Unreasonably Effective":
  - The video separates two kinds of clickbait. Type I is a concise, compelling statement of what the video really contains. Type II is deceptive.
  - It argues that the best packaging sits near the Type II line without crossing it.
  - Veritasium re-packaged one of its own videos (the asteroid video) with a simpler title and a new thumbnail to show how much packaging matters.
  - Sources: [Veritasium page](https://www.veritasium.com/videos/2021/8/17/we-need-to-talk-about-clickbait); [Gigazine summary](https://gigazine.net/gsc_news/en/20210830-clickbait-effective)
- [ANECDOTE, MrBeast leaked guide, 2024] "How to succeed in MrBeast production":
  - The team tracks three metrics: CTR, AVD and AVP.
  - The title and thumbnail set an expectation, and the first minute must confirm it.
  - Source: [gwern PDF](https://gwern.net/doc/economics/advertising/2024-mrbeast-howtosucceedinmrbeastproduction.pdf); [TubeFilter](https://www.tubefilter.com/2024/09/17/mrbeast-internal-production-guide-leaked-key-points/)

### Inferences
- Run Test & Compare on every long-form upload once Advanced Features is unlocked. Test genuinely different concepts, not small tweaks. Read the result as watch-time share.
- For a faceless explainer, a strong single visual object or a before/after contrast plus at most 3–4 words of text is consistent with the niche-neutral evidence. This is an inference: I found no faceless-specific study.
- Curiosity-gap titles should be "Type I": the payoff has to actually be in the video, or retention and survey signals will punish it.

### Gaps
- I found no aggregate published data on average lift from Test & Compare wins.
- I found no rigorous 2024–2026 study isolating **text on thumbnails** or **curiosity-gap titles**.
- I could not retrieve Veritasium's exact CTR numbers.
- I did not locate a Paddy Galloway case study with numbers within budget.

## 3. Retention: hooks, benchmarks for 8–12 minute explainers, pacing, chapters

### Takeaway
YouTube publishes definitions, such as the "Intro" metric (the share still watching at 30 seconds), but no benchmarks. Vendor benchmarks conflict: roughly 30% AVP is realistic for 6–9 minute educational videos according to vidIQ, while others claim 40–50%. Keeping about 60% at 30 seconds is a common target.

### Cited Findings
- [OFFICIAL] YouTube Studio's key-moments metrics include "Intro": the percentage of the audience still watching after the first 30 seconds. Other key moments are spikes, dips and top moments. — [YouTube Help: key moments for audience retention](https://support.google.com/youtube/answer/9314415)
- [STUDY/vendor] A realistic good AVP for a 6–9 minute talking-head or education video is about 30%. vidIQ calls 50% claims inflated. — [vidIQ retention guide](https://vidiq.com/blog/post/increase-audience-retention-youtube/)
- [Vendor, conflicting] Other vendors put "good" long-form AVP at about 40–50% or about 50%. Teleprompter.com advises comparing against your own videos of similar length. — [AIR glossary](https://air.io/en/youtube-glossary/what-is-youtube-audience-retention-and-average-view-duration); [Teleprompter](https://www.teleprompter.com/blog/youtube-audience-retention)
- [Vendor] 30-second retention targets: about 60% (vidIQ), 50–70% (Podcastle). Losing more than 40% in the first 30 seconds signals a weak intro (Opus). — [Podcastle](https://podcastle.ai/blog/audience-retention-challenges); [Opus](https://www.opus.pro/blog/youtube-retention-graphs-explained)
- [ANECDOTE, MrBeast guide 2024] The first minute is the most fragile part of a video. In the guide's example, 21M of 60M viewers were lost in the first minute, which the guide treats as a good result. Minutes 1–3 and 3–6 have defined jobs: re-engagement, then escalating payoffs. — [Creator Handbook summary](https://www.creatorhandbook.net/leaked-document-allegedly-reveals-mrbeasts-secrets-to-youtube-success-the-key-takeaways/); [Alexander Jarvis memo](https://www.alexanderjarvis.com/memo-how-to-succeed-in-mrbeast-production/)
- [Vendor] Chapters: Influencer Marketing Hub reports 2.96% engagement with chapters vs. 1.25% without for videos under 20 minutes, with no methodology given. It says chapters can lower AVD because people skip ahead, but help educational content. — [Influencer Marketing Hub](https://influencermarketinghub.com/youtube-chapters-key-moments/)
- [STUDY, Metricool 2026] Platform-wide, long-form views rose 76% year on year, while average view duration fell 37% and engagement fell 45%. Attention per view is shrinking. — [TubeFilter, Aug 2026](https://www.tubefilter.com/2026/08/03/youtube-shorts-long-form-study-metricool/)

### Inferences
- Hook template supported by the evidence: deliver the exact promise from the thumbnail and title within the first 5–10 seconds, show the stakes, preview the payoff, and skip any logo or intro card. Aim for at least 60% still watching at 30 seconds and about 35–45% AVP on 8–12 minute explainers.
- Use chapters, because explainers fit the "helpful" satisfaction signal and chapters also appear as key moments in Google Search. Watch whether AVD drops.

### Gaps
- I found no YouTube-published or independent retention benchmark specific to 8–12 minute explainers.
- I found no rigorous data on pattern interrupts or cut frequency.

## 4. Upload cadence and consistency

### Takeaway
More frequent uploading correlates with faster growth in vidIQ's 10.2M-channel study, and vidIQ explicitly says this is not causal. YouTube says a viewer's lack of interest in one upload is normal and that recommendations are pulled per video. For a new channel, two quality videos a week is well inside the range of growing channels.

### Cited Findings
- [STUDY, vidIQ Jul 2026] 10.2M channels with at least 1,000 subscribers, uploads counted Apr 2025 to Mar 2026, Shorts included:
  - Median monthly view growth rises with upload tier: 0.53% for channels uploading less than monthly, 1.32% for 4–7 uploads a month (0.39% subscriber growth), and 2.18% for 12+ uploads a month.
  - vidIQ says this does not prove causation.
  - Sources: [vidIQ upload frequency study](https://vidiq.com/research/youtube-upload-frequency-study/); [vidIQ blog](https://vidiq.com/blog/post/How-Often-Post-on-Youtube/)
- [STUDY, vidIQ Jul 2026, first-10-videos] 448,413 channels created H1 2025, each with at least 10 same-format uploads in their first 90 days. Median views at 30 days:

  | Upload position | Long-form | Shorts |
  |---|---|---|
  | 1st | 180 | 1,362 |
  | 5th | 211 | 1,275 |
  | 10th | 272 | 1,344 |
  | Best of first 10 | 1,948 | 8,832 |

  - Long-form medians rose 51% from the 1st to the 10th upload. Shorts showed no upward trend.
  - The best long-form video among the first 10 was about 10.8x the first.
  - 57.8% of long-form channels had at least one video over 1,000 views, and 30.8% had one over 10,000.
  - Only 30.2% of individual long-form videos passed 1,000 views.
  - The study is observational.
  - Source: [vidIQ first 10 videos study](https://vidiq.com/research/youtube-first-10-videos-study/)
- [OFFICIAL, Sep 2026] "It's normal for an audience that has been interested in your channel to not be interested in every upload". — [PPC Land](https://ppc.land/subscribers-skip-90-of-uploads-in-their-feed-youtube-director-says/)
- [Secondary] A vidIQ-era analysis reportedly found no link between a short gap before an upload and that video breaking out. I could not verify it at the primary source. — [Overseeros blog](https://www.overseeros.com/blog/does-posting-more-on-youtube-help)

### Inferences
- Long-form improves with repetition: medians rise and breakouts are skewed towards a few videos. So the job is to ship roughly 20–25 long-form videos in the first 3 months at two a week and iterate on packaging, rather than to maximise volume. Hits are rare and lumpy, since only about 10% of individual long-form videos reach 10,000 views.

### Gaps
- There is no causal (experimental) evidence on whether cadence itself matters.
- There is no study of the trade-off between quality and quantity specifically for faceless channels.

## 5. Long-form vs Shorts for growth and monetisation; Shorts cut from long videos; "related video" link

### Takeaway
Shorts get far more early views (about 7x median views for new channels) but earn a fraction of long-form RPM, roughly 3–14% according to AIR. A mixed strategy correlates with more subscribers in **education** (+37% for small channels, +12% for mid-size) but not in science and tech (-16% at mid-size). Linking Shorts to a long video via the Related Video field is the main conversion lever, and even then conversion is well under 1%.

### Cited Findings
- [OFFICIAL] Shorts and long-form are recommended by separate systems. Since 2022, recent long-form videos from a channel can be recommended to people who watch its Shorts. — [vidIQ on YouTube update](https://vidiq.com/blog/post/youtube-recommends-long-form-videos-shorts-viewers); [SEJ](https://www.searchenginejournal.com/youtube-shorts-algorithm/543939/)
- [OFFICIAL feature, 2023+] "Related video" or "Related links" lets a Short link to one of the creator's own videos, configured in Studio. — [vidIQ](https://vidiq.com/blog/post/youtube-related-links-connect-shorts-long-videos); [Metricool](https://metricool.com/youtube-previews-new-option-to-link-shorts-to-longer-videos/)
- [STUDY, AIR, May 2026] 18,000 English channels in 11 niches, Mar 2025 to Mar 2026, correlational:
  - Education channels mixing Shorts and long-form had about 37% more median subscribers than long-only channels at small size, and about 12% more at mid-size.
  - In science and tech, long-only channels had about 16% more at mid-size (1M–10M monthly views).
  - Recommended mix: Shorts at 25–40% of uploads. Long-form performance "thins" above 55%. The median among education mixers was about 38%.
  - Channels that changed their Shorts ratio by more than 30 percentage points in mid-year did worst. In education at 1M–10M, these channels had 56,350 median subscribers, the weakest group.
  - Using the Related Video field plus a spoken CTA reportedly lifts Shorts-to-long-form conversion from 0.04% to 0.5%. No methodology is given.
  - Source: [AIR study](https://air.io/en/audience-growth/do-youtube-shorts-help-your-long-form-videos-grow-data-from-18000-channels)
- [STUDY, vidIQ 2026] For new channels, median 30-day views are 1,362 for a first Short vs. 180 for a first long-form video. 86.5% of Shorts channels got at least one video over 1,000 views in their first 10, vs. 57.8% of long-form channels. — [vidIQ](https://vidiq.com/research/youtube-first-10-videos-study/)
- [Policy + STUDY] Revenue share:
  - Creators keep 55% of long-form ad revenue and 45% of the Shorts pool.
  - Shorts RPM is typically about $0.01–0.07 per 1,000 views, vs. about $1–25+ for long-form.
  - AIR's 274-channel data puts Shorts RPM at 3–14% of long-form RPM in almost every niche (music is the exception).
  - Videos of 8 minutes or longer can carry mid-roll ads.
  - Sources: [vidIQ Shorts monetization](https://vidiq.com/blog/post/youtube-shorts-monetization/); [AIR RPM study](https://air.io/en/air-data-findings/youtube-shorts-rpm-vs-long-form-how-much-do-shorts-earn-in-2026); [Digiday](https://digiday.com/media/how-youtube-shorts-revenue-compares-to-long-form-video-revenue-for-creators)
- [STUDY, Metricool 2026] Ad impressions were down 51% year on year in its sample. — [TubeFilter](https://www.tubefilter.com/2026/08/03/youtube-shorts-long-form-study-metricool/)

### Inferences
- For two long-form explainers a week, add one or two Shorts per week cut from each long video, with Related Video set to the parent video. That lands in the 25–40% ratio, and the ratio should stay steady rather than swing.
- Monetisation should rest on long-form explainers of 8 minutes or more, which earn the 55% share and mid-rolls. Treat Shorts mainly as a way to be discovered.

### Gaps
- YouTube has published no figure on Shorts-to-long-form conversion.
- I found no study isolating Shorts **cut from** long videos vs. native Shorts.
- The AIR conversion figures are unverified.

## 6. Multi-language audio (dubbing) and the Hindi opportunity

### Takeaway
YouTube's own data: creators with multi-language audio tracks get more than 25% of their watch time from non-primary languages on average, and Beaupré says dubbing at least 80% of watch time works better. Auto-dubbing covers 27 languages. India is YouTube's largest market by users (about 491M in Jan 2025), and dubbed or translated content is mainstream there.

### Cited Findings
- [OFFICIAL, Sep 10 2025] Multi-language audio expanded to "millions of creators":
  - Creators uploading these tracks averaged over 25% of watch time from views in the non-primary language (data as of July 2025).
  - Jamie Oliver's channel tripled its views.
  - Mark Rober averages more than 30 language dubs per video.
  - MrBeast and Mark Rober are "reaching millions more viewers in new regions".
  - YouTube is piloting multi-language thumbnails.
  - Source: [blog.youtube: multi-language audio](https://blog.youtube/news-and-events/multi-language-audio/); [TechCrunch](https://techcrunch.com/2025/09/10/youtubes-multi-language-audio-feature-for-dubbing-videos-rolls-out-to-all-creators/)
- [OFFICIAL, Jan 2025] Beaupré: creators who dub "at least 80% of the… watch time", meaning most of their catalogue, tend to see more success. Translated titles and descriptions should be uploaded alongside the dubbed tracks. — [SEJ](https://www.searchenginejournal.com/how-youtubes-recommendation-system-works-in-2025/538379/)
- [OFFICIAL, May 15 2026] Auto dubbing is available in 27 languages, eight of which have "Expressive Speech". — [blog.youtube: auto dubbing explained](https://blog.youtube/creator-and-artist-stories/youtube-auto-dubbing-explained/)
- [Note] The 25% figure measures **creator-uploaded** tracks, not AI auto-dubbing. Some secondary coverage blurs the two. — [blog.youtube](https://blog.youtube/news-and-events/multi-language-audio/)
- [STUDY/estimate] India had 491M YouTube users in Jan 2025 by ad-reach estimates (DataReportal), and 518M by Apr 2026 (via Statista). Google Brandcast 2025 says Shorts reach more than 650M monthly logged-in viewers in India. — [DataReportal](https://datareportal.com/essential-youtube-stats); [SocialPilot](https://www.socialpilot.co/youtube-marketing/youtube-statistics); [Google India Brandcast 2025](https://blog.google/intl/en-in/brandcast-2025-ctv-shorts-and-youtube-as-indias-new-tv/)
- [OFFICIAL, Dec 2025] 77% of Gen Z in India watched content or creators translated from another language. — [Google India blog, 2025 trends](https://blog.google/intl/en-in/products/platforms/2025s-biggest-trends-on-youtube-that-gave-india-a-new-shared-vernacular/); [Business Today](https://www.businesstoday.in/technology/news/story/indian-gen-z-embraces-translated-international-content-as-language-barriers-dissolve-507375-2025-12-19)
- [OFFICIAL, older and undated] Google viewer research found 54% of Indian online-video viewers preferred Hindi vs. 16% for English. — [TechRadar](https://techradar.com/news/1-in-3-indians-watch-online-videos-usually-in-hindi-says-google)

### Inferences
- Add the Hindi track to **every** video, not some, to meet Beaupré's 80% guidance. Also add Hindi titles and descriptions, and localised thumbnails when available.
- Expect India views to earn lower RPM than US or UK views. The upside is watch time and subscribers at scale, not RPM. (This is inference: I did not pull RPM-by-country data here.)

### Gaps
- There is no official Hindi-specific dubbing result.
- There is no current count of Hindi-speaking YouTube users; the 54% figure is old.

## 7. Search vs browse: evergreen search explainers vs trends; Google Trends and search suggestions

### Takeaway
Officially, older videos can "become relevant again" and recommendations now use LLMs to understand what videos contain. Both support evergreen explainers. The strongest official signal for a new channel is that suggested videos (shown next to related videos) dominate where people watch, and Beaupré says adjacency is "not simply just because it's related".

### Cited Findings
- [OFFICIAL, Jan 2025] Videos can resurface later for new audiences. Advice is to judge over 90+ days. — [SEJ](https://www.searchenginejournal.com/how-youtubes-recommendation-system-works-in-2025/538379/)
- [OFFICIAL, Sep 2026] Suggested videos are the top surface. "The reason that a video can appear next to another video is not simply just because it's related." "Many viewers watch hundreds of channels and they're not all related." YouTube advises creators to "align channels with audiences". — [PPC Land](https://ppc.land/subscribers-skip-90-of-uploads-in-their-feed-youtube-director-says/)
- [OFFICIAL] YouTube's related-videos traffic guide on blog.youtube covers how suggested traffic works. — [blog.youtube: related videos traffic guide](https://blog.youtube/creator-and-artist-stories/youtube-related-videos-traffic-guide/)

### Inferences
- A sensible mix is about 70% evergreen search-intent explainers, with titles built from YouTube autocomplete phrasing, and about 30% topical "why is X happening" videos picked using Google Trends (YouTube Search filter) for browse spikes. This is inference, not tested data.
- Making videos that sit naturally next to large channels' videos on the same topics is the main route into suggested traffic.

### Gaps
- I found no 2024–2026 dataset on the split between search and browse traffic for explainer channels, and no study measuring the ROI of Google Trends or autocomplete.

## 8. Community features: end screens, playlists, pinned comments, posts

### Takeaway
Evidence is thin and mostly from vendors or single channels. YouTube provides analytics for end screens and playlists but publishes no effect sizes.

### Cited Findings
- [OFFICIAL] End screens can promote videos, playlists and subscribing in the last 5–20 seconds, and their performance appears in Analytics. Viewers can hide them. — [YouTube Help: end screens](https://support.google.com/youtube/answer/6388789); [blog.youtube: hiding end screens](https://blog.youtube/news-and-events/hiding-end-screens-what-youtube-creators-need-to-know/)
- [OFFICIAL] The Studio "Top playlists" report ranks playlists by watch time. — [YouTube Help](https://support.google.com/youtube/answer/9314487)
- [OFFICIAL, Sep 2026] Beaupré favours series and bingeable formats ("viewers don't want to be picking up the remote every five to 10 minutes"). — [PPC Land](https://ppc.land/subscribers-skip-90-of-uploads-in-their-feed-youtube-director-says/)
- [ANECDOTE] vidIQ's own channel saw viewers go from watching one video to two before leaving after it added end screens. — [vidIQ](https://vidiq.com/blog/post/make-viewers-watch-multiple-youtube-videos)
- [Vendor] Backlinko claims playlists generate more watch time than single videos but gives no data. — [Backlinko](https://backlinko.com/hub/youtube/studio)

### Inferences
- Use an end screen on every video pointing to the single most relevant next video, and organise videos into topic series playlists. The cost is low and the direction matches YouTube's series guidance.

### Gaps
- I found no measured effects for pinned comments or community posts in 2024–2026 sources.
- I found no independent study of end-screen click-through rates.
