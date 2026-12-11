#!/usr/bin/env python3
import hashlib,json,pathlib,shutil
REPO=pathlib.Path('/root/cain-studio-platform'); ROOT=pathlib.Path(__file__).resolve().parent; PAY=ROOT/'payload'
if PAY.exists(): shutil.rmtree(PAY)
(PAY/'code').mkdir(parents=True); (PAY/'results').mkdir(); (PAY/'engines').mkdir()
def cp(src,dst):
 s=REPO/src; d=PAY/dst
 if s.is_dir(): shutil.copytree(s,d)
 else: d.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(s,d)
for f in ['CAIN43_ADAPTIVE_DISCOVERY_ENGINE/adaptive.py','CAIN43_ADAPTIVE_DISCOVERY_ENGINE/run_cain43.py',
          'CAIN43_EVIDENCE_WEIGHTED_MEMORY/memory.py','CAIN43_EVIDENCE_WEIGHTED_MEMORY/run_factorial.py',
          'CAIN43_INVENTION_ENGINE/invention.py','CAIN43_EXPERIMENTAL_ENGINE/experimental.py',
          'CAIN43_CROSS_DOMAIN_BENCHMARK/benchmark8.py','CAIN43_META_IMPROVEMENT_ENGINE/analyze.py']:
    cp('CAIN43_GENESIS_2026-12-11/'+f,'code/'+pathlib.Path(f).name)
mapping={
 'CAIN43_ADAPTIVE_DISCOVERY_ENGINE/artifacts':'adaptive',
 'CAIN43_EVIDENCE_WEIGHTED_MEMORY/artifacts':'factorial',
 'CAIN43_INVENTION_ENGINE':'invention',
 'CAIN43_EXPERIMENTAL_ENGINE':'experimental',
 'CAIN43_EVIDENCE_WEIGHTED_MEMORY':'memory',
 'CAIN43_CROSS_DOMAIN_BENCHMARK':'benchmark',
 'CAIN43_META_IMPROVEMENT_ENGINE':'meta',
 'CAIN43_SECURITY_REVIEW':'security',
}
for src,dst in mapping.items():
    cp('CAIN43_GENESIS_2026-12-11/'+src,'results/'+dst)
for d in ['cain/ksr81r','cain/ksr82']:
 cp(d,'engines/'+d)
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for c in iter(lambda:f.read(1<<16),b''): h.update(c)
 return h.hexdigest()
files=[{'path':str(p.relative_to(PAY)),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(PAY.rglob('*')) if p.is_file()]
(ROOT/'PAYLOAD_MANIFEST.json').write_text(json.dumps({'schema':'cain42.cain43.reproduction_payload.v1','files':files},indent=1)+'\n')
print('files',len(files),'bytes',sum(f['bytes'] for f in files))
