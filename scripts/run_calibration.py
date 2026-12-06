import json
from pathlib import Path
from calibration_walkforward_v2 import load,evaluate

def main():
    rows,sources=load(); report=evaluate(rows)
    report.update(sources=sources,sourceCoverageComplete=all(s.get('rows',0)>0 for s in sources))
    if report['status']!='evaluated' or not report['sourceCoverageComplete'] or len(report['markets'])!=3:
        raise SystemExit('Incomplete research: no output published')
    Path('calibration_walkforward_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    best={m:{'method':v['selected'],'parameters':v['parameters'],'test':v['test'][v['selected']],'productionApproved':False} for m,v in report['markets'].items()}
    Path('calibration_best.json').write_text(json.dumps(best,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
