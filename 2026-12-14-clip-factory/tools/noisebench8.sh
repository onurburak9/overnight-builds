#!/bin/bash
# usage: noisebench8.sh COND STREAM  (base audio /tmp/b8, output /tmp/b8_COND/STREAM; makes transcript.json, _rs, _na)
set -e
cond=$1; s=$2; out=/tmp/b8_$cond/$s; mkdir -p $out
cp /tmp/b8/$s/truth.json $out/
cd /home/user/night
case $cond in
  clean) cp /tmp/b8/$s/stream.wav $out/stream.wav;;
  pink*) /tmp/cf/bin/python -m clipfactory.noise /tmp/b8/$s/stream.wav $out/stream.wav --kind pink --snr ${cond#pink};;
  babble*) /tmp/cf/bin/python -m clipfactory.noise /tmp/b8/$s/stream.wav $out/stream.wav --kind babble --snr ${cond#babble};;
esac
/tmp/cf/bin/python -m clipfactory.ingest $out/stream.wav $out/transcript.json
/tmp/cf/bin/python -m clipfactory.resegment $out/transcript.json $out/stream.wav $out/transcript_rs.json
/tmp/cf/bin/python -m clipfactory.resegment $out/transcript.json $out/stream.wav $out/transcript_na.json --noise-aware
echo "$cond $s done"
