# Research (pages opened tonight)

**Why letters go wrong on a phone line**
- https://homepage.ntu.edu.tw/~karchung/Phonetics%20II%20page%20fourteen.htm : phone audio carries about 300-3,400 Hz; the hiss that separates S from F lies above it.
- https://isip.piconepress.com/publications/presentations_misc/1997/isip/alphadigits/alpha_2.html : B/D differ only in the first 10-20 ms; S/F hard even for people on a phone line.
- S. J. Cox et al. (ioa.org.uk PDF): people hearing isolated letters err under about 2% and telephone bandwidth costs them "very little". The PDF's tables are unreadable, so no more than that. Disagrees in tone with the page above.

**What callers do when a system reads something back wrong**
- Krahmer et al., Dutch train timetable calls, 443 question-answer pairs (theune.personalweb.utwente.nl/PUBS/error_detection_speech_tech.pdf): after an explicit
  check of something wrong, 56.6% of answers hold a "no", 37.1% neither yes nor no, 6.1% a "yes" word; 72.6% already hold a correction; answers are twice as long (3.4 words
  against 1.7). **Callers who accepted a wrong value were removed as outliers**, so this can't be used as a notice rate.
- Shin et al. 2002 (sail.usc.edu PDF): 235 error stretches, 78% got back on track; explicit confirmation 60% of 10, prompt repeat 90% of 21. Too small to rank methods.
- Nobody found here measures how often a caller notices one wrong character in a read-back. It stays an assumption we sweep.

**What vendors say today**
- AssemblyAI (why-voice-agents-mishear-names-numbers-codes): entity error on 12,460 calls, best to worst model listed: phone numbers 2.0-4.4%, emails 14-31%, names 10-24%. "A confirm step belongs in every flow." No cost or catch rate. Vendor's own test.
- Roark: 96.6% of words right can mean 77% of codes right; ask for a position when a caller flags one; phonetic alphabet after two misses; then keypad. No measurements of the flows.
- Replicant: length check before confirming; second, slower transcription pass on turns that carry a value; "A as in apple".
- frontierengg pattern page: "okay" isn't a yes; change the channel after two failures.
- outcomeschool: confirm the 0.55 and 0.62 characters only (illustrative). Nobody says what doubtful-only checks miss.
- Voice Code Bench (besimple.ai, Oct 2026): 22 speech models, whole-recording success 28-69%; Parakeet v3 37%. People reading emails, IDs, dates.

**LiveKit Agents 1.9.7 source** (beta/workflows)
- `PHONE_REGEX = ^\+?[1-9]\d{6,14}$`: 7 to 15 digits. A 10-digit number heard with one digit missing is accepted as valid.
- First read-back: phone "in groups", name and email "repeat", worded by the model. From the second value on, the tool result gives the exact characters.
- `confirm_*` is rebuilt for each value, so a late confirm of an older value is refused.
- 1.8.13: GetEmailTask speaks symbols as words when spelling.

**Data**: AN4 (CMU, about 1991, 84 speakers here, spelled names, numbers, made-up codes; free for any use with the notice kept). NVIDIA's public copy.

**HD voice on phone calls today (opened 12:38 AM)**
- docs.livekit.io/telephony/features/hd-voice: LiveKit SIP offers G.722 first and picks it whenever it is offered; LiveKit Phone Numbers have HD out of the box; check Telephony > Calls for the codec (G722/8000). Every leg must carry a wideband codec.
- docs.livekit.io/reference/telephony/codecs-negotiation: LiveKit supports PCMU, PCMA and G.722 only (so not AMR-WB directly).
- twilio.com changelog, Nov 16, 2026: HD audio rolling out in the US, inbound first and outbound through Calls or Dial; gradual; "HD Audio" tag in Voice Insights. Dec 14, 2026: AMR-WB for SIP trunks in public beta, by sign-up; needs AMR-WB on the SIP side, which LiveKit's list does not have.
- support.telnyx.com 8394071: HD on +1 US local numbers, callers on AT&T, T-Mobile or Verizon with 4G/5G; no monthly charge since July 2025; G722, Opus or AMR-WB on the SIP side; not guaranteed.

**Two recognisers at once: who does it, what it costs (opened 3:31 AM)**
- sierra.ai/blog/voice-ai-is-only-as-good-as-what-it-hears: runs several transcription providers in parallel and merges them; "Disagreement between models tells us something." About 25% fewer wrong utterances than the best single one on its own benchmark. When unclear, asks the caller, for example to spell a name. No figures for names or codes, or for skipping a read-back.
- livekit.com/pricing/inference: streaming speech-to-text $0.0025 (AssemblyAI Universal-Streaming) to $0.0095 a minute for most; Deepgram Nova-3 $0.0048, Flux $0.0065. A second one for a quarter of a minute per value is about a tenth of a cent.
- assemblyai.com/blog/why-your-voice-agent-mishears-8-as-h: tell the recogniser what was asked and wait longer for the end of the turn while a code is read (1.0 and 2.4 s in their example). Their own test: 2.03% errors on phone numbers. It argues against switching models for this. Not tested here: the local recognisers take no context.
