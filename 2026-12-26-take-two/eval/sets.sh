#!/bin/sh
# short line per family of sets: b h f (tuned on b, tk; h and f only to look at)
for g in "$@"; do echo "$g: $(eval/all.sh /tmp/t/$g[1-4] | tr "\n" " ")"; cp /tmp/t/last.txt /tmp/t/last_$g.txt; done
