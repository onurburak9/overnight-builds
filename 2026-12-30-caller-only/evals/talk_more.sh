# The calls behind the page: the main chart (o3), interruptions, levels and a TV switched on (o2), two batches at a time, about 16 min
export ROOT=$(cd "$(dirname "$0")/.." && pwd); G=gate,agc=1
{ for a in "tv 0 6" "tv 6 12" "tv 12 18" "noise 0 6" "noise 6 12" "person 0 6" "person 6 12" "clean 0 6" "clean 6 12"; do echo $HOME/o3 test $a $G; done
for a in "tv 0 6 $G,cut=1" "tv 6 12 $G,cut=1" "clean 0 6 $G,cut=1" "clean 6 12 $G,cut=1" "tv 0 6 own,agc=1,cut=1"; do echo $HOME/o2 test $a; done
for l in 0 6 12 24; do for f in "0 6" "6 12"; do echo $HOME/o2 test tv $f $G,level=$l; echo $HOME/o2 test tv $f own,agc=1,level=$l; done; done
for f in "0 6" "6 12"; do echo $HOME/o2 test tv $f $G,since=15; echo $HOME/o2 test tv $f own,agc=1,since=15; echo $HOME/o2 test tv $f off,agc=1,since=15; done; } | xargs -P2 -L1 sh -c 'OUT=$0 sh "$ROOT/evals/talk_test.sh" "$@"'
echo ALLDONE
