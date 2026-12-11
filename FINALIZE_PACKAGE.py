#!/usr/bin/env python3
import base64,hashlib,json,os,pathlib,shutil
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
ROOT=pathlib.Path(__file__).resolve().parent; PRIV=pathlib.Path('/root/cain42-private/cain43-2026-12-11'); PRIV.mkdir(parents=True,exist_ok=True)
EXCLUDE={'MERKLE_MANIFEST.json','FINAL_OMEGA_SEAL_RECORD.json','SHA256SUMS.txt','REMEDIATION_SEAL.pub','CAIN43_LOGS/package_integrity.log'}
def canon(o): return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for c in iter(lambda:f.read(1<<16),b''): h.update(c)
 return h.hexdigest()
def b64(b): return base64.b64encode(b).decode()
for d in list(ROOT.rglob('__pycache__')): shutil.rmtree(d,ignore_errors=True)
for p in list(ROOT.rglob('*.pyc')): p.unlink(missing_ok=True)
files=[]
for p in sorted(ROOT.rglob('*')):
 if p.is_file():
  rel=str(p.relative_to(ROOT))
  if rel in EXCLUDE or rel.startswith('.'): continue
  files.append({'path':rel,'sha256':sha(p),'bytes':p.stat().st_size})
leaves=[hashlib.sha256(b'\x00'+canon(e)).digest() for e in files]
level=leaves[:]
while len(level)>1:
 if len(level)%2: level=level+[level[-1]]
 level=[hashlib.sha256(b'\x01'+level[i]+level[i+1]).digest() for i in range(0,len(level),2)]
root=level[0].hex() if level else hashlib.sha256(b'').hexdigest()
(ROOT/'MERKLE_MANIFEST.json').write_text(json.dumps({'schema':'cain42.cain43.merkle_manifest.v1','package':'CAIN43_GENESIS_2026-12-11','merkle_scheme':'domain-separated binary','file_count':len(files),'total_bytes':sum(e['bytes'] for e in files),'merkle_root':root,'excluded':sorted(EXCLUDE),'files':files},indent=1)+'\n')
kp=PRIV/'seal.pem'
if kp.exists(): priv=serialization.load_pem_private_key(kp.read_bytes(),password=None)
else:
 priv=ed25519.Ed25519PrivateKey.generate(); kp.write_bytes(priv.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())); os.chmod(kp,0o600)
pub=priv.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
(ROOT/'REMEDIATION_SEAL.pub').write_text(b64(pub)+'\n')
g=json.loads((ROOT/'CAIN43_GATE_RESULTS.json').read_text())
payload={'package':'CAIN43_GENESIS_2026-12-11','merkle_root':root,'file_count':len(files),'total_bytes':sum(e['bytes'] for e in files),'status_line':'AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED','scope':'artifact integrity of this CAIN-43 package only','not_an_omega_seal':True,'gate_summary':g['summary']}
sig=priv.sign(canon(payload))
(ROOT/'FINAL_OMEGA_SEAL_RECORD.json').write_text(json.dumps({'schema':'cain42.cain43.local_seal.v1','seal_label':'LOCAL-CAIN43-SEAL-2026-12-11','not_an_omega_seal':True,'official_omega_seal':None,'verdict':'ALLOWED','authorizes':False,'authorizes_note':'artifact integrity only; does not authorize a scientific claim','payload':payload,'signature_b64':b64(sig),'public_key_b64':b64(pub),'key_id':'cain43/2026-12-11'},indent=1)+'\n')
lines=[]
for p in sorted(ROOT.rglob('*')):
 if p.is_file() and p.name!='SHA256SUMS.txt' and str(p.relative_to(ROOT)) not in EXCLUDE:
  lines.append(f"{sha(p)}  ./{p.relative_to(ROOT)}")
(ROOT/'SHA256SUMS.txt').write_text('\n'.join(lines)+'\n')
print('files',len(files),'root',root)
