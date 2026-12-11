#!/usr/bin/env python3
import json, pathlib
ROOT=pathlib.Path(__file__).resolve().parent.parent
res=json.loads((ROOT/'CAIN43_ADAPTIVE_DISCOVERY_ENGINE/artifacts/RESULTS.json').read_text())
arms=res['arms']; p=res['primary']; sec={s['control']:s for s in res['secondary']}
def level1():
    d=arms['ADAPTIVE']['final_all_solve_rate']-arms['COMPUTE_MATCHED']['final_all_solve_rate']
    return {'contrast':'ADAPTIVE - COMPUTE_MATCHED','effect':round(d,6),'pass':d>=0.05,
            'note':'first-order capability vs pooled nonrecursive learner'}
def level2():
    d=arms['ADAPTIVE']['final_all_solve_rate']-arms['NO_MEMORY']['final_all_solve_rate']
    return {'contrast':'ADAPTIVE - NO_MEMORY','effect':round(d,6),'pass':d>=0.05,
            'note':'negative means removing memory is better; inheritance not demonstrated'}
def level3():
    return {'contrast':'ADAPTIVE - HUMAN','effect':p['mean'],'ci95':p['ci95'],'p_one_sided':p['p_one_sided'],
            'pass':p['mean']>=0.05 and p['p_one_sided']<0.05,
            'note':'the adaptive improver does not beat the human-designed improver'}
def level4():
    s=sec.get('SINGLE_GENERATION',{})
    return {'contrast':'ADAPTIVE - SINGLE_GENERATION','effect':s.get('mean'),'p_two_sided':s.get('p_two_sided'),
            'p_holm':s.get('p_holm'),'pass':bool(s.get('mean',0)>=0.05 and s.get('p_holm',1)<0.05),
            'note':'no compounding beyond a single generation at greater budget'}
out={'schema':'cain42.cain43.meta_improvement.v1',
     'status_line':'AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED',
     'experiment':res['experiment_id'],'n_seeds':res['n_seeds'],
     'levels':{'L1_discover':level1(),'L2_inherit':level2(),'L3_improve_improver':level3(),'L4_compound':level4()},
     'primary':p,
     'verdict':{'L1':'PASS' if level1()['pass'] else 'FAIL',
                'L2':'PASS' if level2()['pass'] else 'FAIL',
                'L3':'PASS' if level3()['pass'] else 'FAIL',
                'L4':'PASS' if level4()['pass'] else 'FAIL',
                'overall_second_order':'NOT ESTABLISHED'},
     'note':'Level 1 is first-order. Levels 2-4 are the recursive claim and do not pass.'}
(ROOT/'CAIN43_META_IMPROVEMENT_ENGINE/META_IMPROVEMENT_ANALYSIS.json').write_text(json.dumps(out,indent=1)+'\n')
print(json.dumps(out['verdict'],indent=1))
for k,v in out['levels'].items(): print(k, json.dumps(v))
