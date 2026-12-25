"""Stand-in advisor for tests: prints $FAKE_ADVISOR_OUT, logs its prompt, exits $FAKE_ADVISOR_EXIT."""
import os
import sys
import time

prompt = sys.stdin.read()
with open(os.environ["FAKE_ADVISOR_LOG"], "a") as f:
    f.write(prompt + "\n=====\n")
time.sleep(float(os.environ.get("FAKE_ADVISOR_SLEEP", "0")))
sys.stdout.write(os.environ.get("FAKE_ADVISOR_OUT", '{"notes": []}'))
sys.exit(int(os.environ.get("FAKE_ADVISOR_EXIT", "0")))
