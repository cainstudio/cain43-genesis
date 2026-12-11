#!/usr/bin/env python3
import json, pathlib, statistics, math
ROOT=pathlib.Path(__file__).resolve().parent
ad=json.loads((ROOT/'CAIN43_ADAPTIVE_DISCOVERY_ENGINE/artifacts/RESULTS.json').read_text())
raw=json.loads((ROOT/'CAIN43_ADAPTIVE_DISCOVERY_ENGINE/artifacts/RAW_RESULTS.json').read_text())
fac=json.loads((ROOT/'CAIN43_EVIDENCE_WEIGHTED_MEMORY/artifacts/FACTORIAL_RESULTS.json').read_text())
inv=json.loads((ROOT/'CAIN43_INVENTION_ENGINE/INVENTION_RESULTS.json').read_text())
bench=json.loads((ROOT/'CAIN43_CROSS_DOMAIN_BENCHMARK/BENCHMARK8_RESULTS.json').read_text())
meta=json.loads((ROOT/'CAIN43_META_IMPROVEMENT_ENGINE/META_IMPROVEMENT_ANALYSIS.json').read_text())
def paired(d):
 n=len(d); m=statistics.fmean(d); sd=statistics.stdev(d) if n>1 else 0; se=sd/math.sqrt(n) if n else 0
 t=m/se if se else 0; p2=math.erfc(abs(t)/math.sqrt(2)) if se else 0
 return {'n':n,'mean':round(m,6),'sd':round(sd,6),'p_two_sided':round(p2,8),'ci95':[round(m-2.093*se,6),round(m+2.093*se,6)]}
# transfer paired
L={}
for r in raw['rows']: L.setdefault(r['arm'],{})[r['seed']]=r['summary']
seeds=ad['n_seeds'] and raw['seeds']
t_ad=[L['ADAPTIVE'][s]['transfer_dynamic_rate'] for s in seeds]
t_hu=[L['HUMAN'][s]['transfer_dynamic_rate'] for s in seeds]
transfer={'adaptive_minus_human':paired([a-b for a,b in zip(t_ad,t_hu)]),
          'arms':{a:ad['arms'][a]['transfer_dynamic_rate'] for a in ad['arms']}}
compute={'ADAPTIVE':{'solve_rate':ad['arms']['ADAPTIVE']['final_all_solve_rate'],'eval_ops':ad['arms']['ADAPTIVE']['eval_ops_total'],
                     'capability_per_1k_ops':round(ad['arms']['ADAPTIVE']['final_all_solve_rate']/(ad['arms']['ADAPTIVE']['eval_ops_total']/1000),6)},
         'HUMAN':{'solve_rate':ad['arms']['HUMAN']['final_all_solve_rate'],'eval_ops':ad['arms']['HUMAN']['eval_ops_total'],
                  'capability_per_1k_ops':round(ad['arms']['HUMAN']['final_all_solve_rate']/(ad['arms']['HUMAN']['eval_ops_total']/1000),6)},
         'FROZEN_3X':{'solve_rate':ad['arms']['FROZEN_3X']['final_all_solve_rate'],'eval_ops':ad['arms']['FROZEN_3X']['eval_ops_total'],
                      'capability_per_1k_ops':round(ad['arms']['FROZEN_3X']['final_all_solve_rate']/(ad['arms']['FROZEN_3X']['eval_ops_total']/1000),6)}}
cm={'schema':'cain42.cain43.compute_matched_results.v1',
    'status_line':'AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED',
    'experiment':ad['experiment_id'],'n_seeds':ad['n_seeds'],
    'primary':ad['primary'],'arms':ad['arms'],'compute_efficiency':compute,
    'compute_matched_contrast':{'contrast':'ADAPTIVE - FROZEN_3X','effect':next(s for s in ad['secondary'] if s['control']=='FROZEN_3X')['mean'],
                                'p_two_sided':next(s for s in ad['secondary'] if s['control']=='FROZEN_3X')['p_two_sided'],
                                'p_holm':next(s for s in ad['secondary'] if s['control']=='FROZEN_3X')['p_holm'],
                                'compute_ratio':ad['primary']['ratios']['FROZEN_3X']},
    'verdict':'NO_ADAPTIVE_GAIN_OVER_HUMAN; ADAPTIVE beats the compute-matched frozen control but is less efficient than the human procedure.'}
(ROOT/'CAIN43_COMPUTE_MATCHED_RESULTS.json').write_text(json.dumps(cm,indent=1)+'\n')
abl={'schema':'cain42.cain43.ablation_results.v1','status_line':cm['status_line'],
     'adaptive_vs_full':next(s for s in ad['secondary'] if s['control']=='FULL'),
     'adaptive_vs_no_memory':next(s for s in ad['secondary'] if s['control']=='NO_MEMORY'),
     'adaptive_vs_no_diagnosis':next(s for s in ad['secondary'] if s['control']=='NO_DIAGNOSIS'),
     'memory_factorial':fac,
     'levels':meta['levels'],'verdict':meta['verdict'],
     'note':'No ablation shows that memory, diagnosis or the adaptive step earns its place by the 0.05 SESOI.'}
(ROOT/'CAIN43_ABLATION_RESULTS.json').write_text(json.dumps(abl,indent=1)+'\n')
tr={'schema':'cain42.cain43.transfer_results.v1','status_line':cm['status_line'],
    'adaptive_transfer':transfer,'benchmark':bench['summary'],
    'invention_transfer':inv['guided']['transfer'],
    'verdict':'NO_GENERAL_TRANSFER: adaptive transfer loses to human; the invented composition is family-specific (26/26 on filtered_sum, 9/26 on seq_sum).'}
(ROOT/'CAIN43_TRANSFER_RESULTS.json').write_text(json.dumps(tr,indent=1)+'\n')
print('wrote compute, ablation, transfer results')
