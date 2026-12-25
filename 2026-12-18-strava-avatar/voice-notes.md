# Notes on asking by voice

"Ask your avatar" is a small voice-agent pattern: a transcribed question goes to one of a few intents by plain keyword
rules (`parseAsk`), slots are filled (trait, target, how far back), and `answerAsk` writes an answer for a speech voice.
No model. All voices here are synthetic (Piper), so read the spoken scores as a floor for made-up speech, not as a
measure of real callers.

## Fresh phrasing
Four question sets were written by separate sub-agents that never saw the rules. Each was scored once before any tuning on it.

| Set | Right | Safe miss | Wrong answer |
| --- | --- | --- | --- |
| blind 1 (60, casual) | 52 | 1 | 7 |
| blind 2 (60, tired, indirect) | 50 | 1 | 9 |
| blind 3 (70, mixed speakers) | 60 | 2 | 8 |
| blind 4 (80, written to be hard for keywords) | 60 | 11 | 9 |

- New phrasing lands at 75 to 87% every round. Each round of fixes closes the misses it saw, and the next set brings new ones.
- The costly error is the confident wrong answer, not "I can't answer that". The worst kind is an off-topic question with a
  trait word ("whats a good engine oil"). A list of things the page doesn't track, and asking for a question cue, cut these.
- Every answer names the trait and the page shows "Heard as", so a misroute is noticed at once.
- After an outside review the rules were fixed again and a fifth set was scored once: 71 of 80, 3 wrong (the code before
  the fixes: 61 of 80, 13 wrong). Today blind 4 stands at 62 with 6 wrong and blind 5 at 73 with 1 wrong; neither was tuned on.
- A nearest-neighbour router trained on the 250 tuned questions did worse alone (47 of 80 on blind 4). As a fallback behind
  the rules it added a few right answers and more wrong ones.

## Through a voice
- Spoken by many varied Piper voices and heard by Whisper base.en, blind 4 dropped from 60 to 53. In one clean voice, blind 4
  went from 62 to 59 and blind 5 stayed at 73. So most of the loss came from the synthetic voices.
- Short muscle words are what gets misheard (abs as "ads", pecs as "packs", delts as "adults"). A bigger Whisper didn't help.
  Keyword boosting on a small zipformer gave 2 more of 60 at a modest weight, and lost some when set high.
- "Did you mean ...?" paid only with the weaker recogniser. With the better one the misses are whole phrases.

## Writing for a speech voice
- Keep a count away from a size: "two 10-minute sessions" can be heard as one number. Say "two sessions of around ten minutes".
- "Down two" is heard as "down to". Say "down by two".
- Put the time before the old value: "6.5 two weeks ago" can be heard as "6.52 weeks ago".
- Reading scripts out with text to speech and back through speech recognition catches these cheaply (`tools/batch.py`).
