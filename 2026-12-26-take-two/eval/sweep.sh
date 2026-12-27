#!/bin/sh
# eval/sweep.sh 'JSON' 'JSON' ... : comparison scores over sets b, g and k for each option set
for o in "$@"; do echo "$o  $(TTO="$o" eval/all.sh /tmp/t/b[1-4] /tmp/t/g[1-4] /tmp/t/k[1-4] | sed 's/break damped.*break, against/break, against/; s/restart, alone[^;]*; //g' | tr '\n' ' ')"; done
