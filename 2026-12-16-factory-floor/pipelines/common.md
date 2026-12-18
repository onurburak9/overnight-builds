Workspace rules (same for every agent in every pipeline):
- Work only inside the folder {WS}. Do not read, list or search anything outside it: no `find /`,
  no `ls` of parent folders, no reading other folders under /home/user or /tmp, no artifacts,
  no web. Everything you need is in {WS}.
- Python 3 standard library only for the module. pytest is installed for tests.
- No network, no git, no publishing, no messages to anyone.
- Finish with a short report (under 120 words): what you did, what you ran, anything unclear in
  the spec and how you decided it.
