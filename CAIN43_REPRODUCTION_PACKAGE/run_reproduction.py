#!/usr/bin/env python3
"""CAIN-43 offline reproduction checker. Does not modify the payload."""
from __future__ import annotations
import json, pathlib, shutil, subprocess, sys, tempfile
BASE=pathlib.Path(__file__).resolve().parent; PAY=BASE/'payload'; PY=sys.executable
def load(rel): return json.loads((PAY/rel).read_text())
def run(cmd,cwd):
 cp=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True,timeout=120)
 return {'cmd':' '.join(map(str,cmd)),'returncode':cp.returncode,'out':cp.stdout[-800:],'err':cp.stderr[-400:]}
def main():
 out={'schema':'cain42.cain43.reproduction_output.v1','steps':[]}
 ad=load('results/adaptive/RESULTS.json'); fac=load('results/factorial/FACTORIAL_RESULTS.json')
 inv=load('results/invention/INVENTION_RESULTS.json'); exp=load('results/experimental/EXPERIMENTAL_ENGINE_TESTS.json')
 mem=load('results/memory/MEMORY_TESTS.json'); bench=load('results/benchmark/BENCHMARK8_RESULTS.json')
 meta=load('results/meta/META_IMPROVEMENT_ANALYSIS.json'); sec=load('results/security/REVIEW_STATUS.json')
 out['adaptive']={'primary':ad['primary'],'arms':ad['arms']}
 out['factorial']={'decision':fac['decision'],'contrasts':fac['contrasts']}
 checks={
  'adaptive_loses_to_human':ad['primary']['verdict']=='NO_ADAPTIVE_GAIN_OVER_HUMAN' and ad['primary']['mean']<0.05,
  'adaptive_beats_frozen':next(s for s in ad['secondary'] if s['control']=='FROZEN_3X')['mean']>0.05,
  'memory_not_earned':fac['decision']['memory_earns_place'] is False,
  'diagnosis_not_earned':fac['decision']['diagnosis_earns_place'] is False,
  'verified_filter_neutral':fac['decision']['verified_filter_improves'] is False,
  'invention_guided_beats_random':inv['guided']['validated_inventions']>inv['random_baseline']['validated_inventions'],
  'experimental_8_of_8':exp['passed']==8 and exp['failed']==0,
  'memory_8_of_8':mem['passed']==8 and mem['failed']==0,
  'benchmark_8_domains':len(bench['domains'])==8,
  'meta_L1_pass_L2_L3_L4_fail':meta['verdict']=={'L1':'PASS','L2':'FAIL','L3':'FAIL','L4':'FAIL','overall_second_order':'NOT ESTABLISHED'},
  'security_partial_not_deployed':sec['verdict'].startswith('PARTIAL') and sec['deployment']['status']=='NOT AUTHORIZED',
 }
 out['checks']=checks; out['overall']='MATCH' if all(checks.values()) else 'DISCREPANCY'
 # light tests in a temp copy
 tmp=pathlib.Path(tempfile.mkdtemp(prefix='c43-repro-',dir='/tmp/opencode'))
 try:
  shutil.copytree(PAY/'code',tmp/'code')
  for name in ['invention.py','experimental.py','memory.py']:
   # scripts write their result next to themselves; cwd is the temp code dir
   out['steps'].append({'name':name,**run([PY,name],tmp/'code')})
 finally:
  shutil.rmtree(tmp,ignore_errors=True)
 print(json.dumps(out,indent=1))
 (BASE/'REPRODUCTION_OUTPUT.json').write_text(json.dumps(out,indent=1)+'\n')
 return 0 if out['overall']=='MATCH' else 1
if __name__=='__main__': raise SystemExit(main())
