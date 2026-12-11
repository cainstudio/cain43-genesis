#!/usr/bin/env python3
import base64,hashlib,json,pathlib
from cryptography.hazmat.primitives.asymmetric import ed25519
ROOT=pathlib.Path(__file__).resolve().parent
def canon(o): return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for c in iter(lambda:f.read(1<<16),b''): h.update(c)
 return h.hexdigest()
m=json.loads((ROOT/'MERKLE_MANIFEST.json').read_text()); ok=True
for e in m['files']:
 p=ROOT/e['path']
 if not p.exists() or sha(p)!=e['sha256']: print('FAIL leaf',e['path']); ok=False
leaves=[hashlib.sha256(b'\x00'+canon(e)).digest() for e in m['files']]; level=leaves[:]
while len(level)>1:
 if len(level)%2: level=level+[level[-1]]
 level=[hashlib.sha256(b'\x01'+level[i]+level[i+1]).digest() for i in range(0,len(level),2)]
root=level[0].hex() if level else ''
print('merkle_root',root,'match',root==m['merkle_root']); ok=ok and root==m['merkle_root']
s=json.loads((ROOT/'FINAL_OMEGA_SEAL_RECORD.json').read_text())
pub=ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(s['public_key_b64']))
try: pub.verify(base64.b64decode(s['signature_b64']),canon(s['payload'])); print('seal_signature OK')
except Exception as e: print('seal_signature FAIL',e); ok=False
print('seal_root_match',s['payload']['merkle_root']==m['merkle_root']); ok=ok and s['payload']['merkle_root']==m['merkle_root']
bad=0
for line in (ROOT/'SHA256SUMS.txt').read_text().splitlines():
 if not line.strip(): continue
 h,rel=line.split('  ',1); p=ROOT/rel.lstrip('./')
 if not p.exists() or sha(p)!=h: bad+=1
print('sha256sums_bad',bad); ok=ok and bad==0
print('OVERALL','PASS' if ok else 'FAIL')
raise SystemExit(0 if ok else 1)
