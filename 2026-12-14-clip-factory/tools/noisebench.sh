#!/bin/bash
# usage: noisebench.sh COND STREAM   COND = clean | pink10 | babble10 | babble5
set -e
cond=$1; s=$2; out=/tmp/b7_$cond/$s; mkdir -p $out
cp /tmp/b7/$s/truth.json $out/
cd /home/user/night
case $cond in
  clean) cp /tmp/b7/$s/stream.wav $out/stream.wav;;
  pink*) /tmp/cf/bin/python -m clipfactory.noise /tmp/b7/$s/stream.wav $out/stream.wav --kind pink --snr ${cond#pink};;
  babble*) /tmp/cf/bin/python -m clipfactory.noise /tmp/b7/$s/stream.wav $out/stream.wav --kind babble --snr ${cond#babble};;
esac
/tmp/cf/bin/python -m clipfactory.ingest $out/stream.wav $out/transcript.json
/tmp/cf/bin/python -m clipfactory.resegment $out/transcript.json $out/stream.wav $out/transcript_rs.json
echo "$cond $s done"
