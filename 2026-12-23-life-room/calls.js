// The spoken clock, for when your eyes are on the paper: what is said, and when. Deciding is kept apart from speaking so node can test it.
(function (root) {
  const N = { 30: "Thirty seconds", 60: "One minute", 120: "Two minutes", 300: "Five minutes" }, long = s => N[s] || (s ? `${s} seconds` : "No clock");
  // seconds left at which something is said
  const cues = secs => [...(secs >= 120 ? [[secs / 2, "Halfway."]] : []), ...(secs >= 300 ? [[60, "One minute left."]] : []), ...(secs >= 30 ? [[10, "Ten seconds."]] : [])];
  // the latest cue between two readings of the clock (a sleeping tab may skip over some; only the last one still matters)
  const due = (secs, before, now) => { let say = null; for (const [t, w] of cues(secs)) if (before > t && now <= t && now > t - 3) say = w; return say; };
  const opening = (list, i) => i && list[i] === list[i - 1] ? "" : `${long(list[i])}.`;
  const closing = (list, i) => i + 1 < list.length ? (i + 2 === list.length ? "Change. Last pose." : "Change.") : "Pencils down.";
  const Calls = { cues, due, opening, closing, long };
  if (typeof module !== "undefined") module.exports = Calls; else root.Calls = Calls;
})(typeof self !== "undefined" ? self : this);
