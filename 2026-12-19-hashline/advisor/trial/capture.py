import os,sys
open(os.environ['CAPTURE_TO'],'w').write(sys.stdin.read())
print('{"notes": []}')
