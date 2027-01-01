# t.sh SPLIT KIND FROM TO ARM
export OMP_NUM_THREADS=1; cd "${ROOT:-$(dirname "$0")/..}"; o="${OUT:-$HOME/o}/U-$1-$2-$3-$5"; timeout 100 ~/n/v/bin/python evals/talk.py ${MIX:-$HOME/w/mix} $1 $2 $3 $4 $5 "$o.json" > "$o.txt" 2>&1; grep "^\[\|Error" "$o.txt"; grep -c "slower than realtime" "$o.txt"
