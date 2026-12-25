Rebuilds data/figure.json and data/poses.json. The scripts still hold the paths of the machine they ran on (/home/user/dl); change them, or work there.

1. Clips: the files named in clips.txt, from github.com/una-dinosauria/cmu-mocap (CMU Graphics Lab Motion Capture Database, free for any use; BVH conversion by B. Hahne), into /home/user/dl/cmu-mocap/data/.
2. Mesh: makehuman/data/3dobjs/base.obj, rigs/default.mhskel, rigs/default_weights.mhw and targets/macrodetails/*young* from github.com/makehumancommunity/makehuman (assets are CC0) into /home/user/dl/ and /home/user/dl/targets/ (folder names joined with _). Or set DL.
3. `scan.py` (every clip to joint positions, 12 a second), `pick.py` (scores frames, spreads candidates), then curated.json was chosen by eye, `pack.py` writes the poses and the bare figure, and `node dress.js /home/user/dl/figure.bare.json ../data/figure.json` puts the vest and shorts on. `add_scan.py 5 CLIP...` offers frames of just a few clips.

bvh.py reads a clip, retarget.py turns it into rotations for the mannequin's 68 kept bones, figure.py shapes the mannequin.
