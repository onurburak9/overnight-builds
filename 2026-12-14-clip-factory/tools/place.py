"""Rebuild helper for a fresh container: read_file(paths=[...]) saves each file under /tmp/claude-tool-results
with a random name. Write the [path, sha256] pairs from list_files into list.json, then:
    python3 tools/place.py /home/user/night list.json
to copy every saved file to its artifact path (matched by sha256)."""
import sys,hashlib,os,json,shutil
# usage: place.py dest_root listing.json  (listing: [[path,sha],...])
dest=sys.argv[1]; lst=json.load(open(sys.argv[2]))
src="/tmp/claude-tool-results"
by={}
for root,_,fs in os.walk(src):
    for f in fs:
        p=os.path.join(root,f); by[hashlib.sha256(open(p,'rb').read()).hexdigest()]=p
miss=0
for path,sha in lst:
    if sha in by:
        o=os.path.join(dest,path); os.makedirs(os.path.dirname(o),exist_ok=True); shutil.copy(by[sha],o)
    else: print("MISSING",path); miss+=1
print("placed",len(lst)-miss)
