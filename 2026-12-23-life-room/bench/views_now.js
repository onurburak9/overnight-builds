// the same 140 views with today's landmark positions (drawings.json was made with views.json, where the pit of the neck sat too low)
const Pose = require("../pose.js"), F = Pose.figures(require("../data/figure.json")), P = require("../data/poses.json").poses;
module.exports = require("./views.json").map(v => ({ ...v, points: Pose.flat(...(b => [b, Pose.frame(b, .8)])(Pose.build(F[v.build], P[v.pose], v.build, v.turn))) }));
