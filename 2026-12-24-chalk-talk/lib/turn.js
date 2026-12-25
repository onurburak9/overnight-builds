// When does the turn end, in seconds after the voice stopped? A touch in the silence (or up to 0.15 s before it) keeps it open for `hold` more
// seconds, as agent/hold.py does. Assumes the turn detector said "finished" and the transcript is quick.
export function ends(delay, hold, touches) { let end = delay; for (const t of touches) if (t > -0.15 && t < end) end = Math.max(end, t + hold); return end; }
