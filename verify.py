"""Regression checks for the published simulated snapshot."""
from pathlib import Path
from zipfile import ZipFile
import json
import pandas as pd
from pbixray import PBIXRay

root = Path(__file__).resolve().parent
path = root / 'ServiceDeskAnalytics.pbix'
report = PBIXRay(str(path))
assert set(report.tables) == {'Calendar','Tickets','Data Quality'}
assert len(report.dax_measures) == 8
rel, = report.relationships.itertuples()
assert (rel.FromTableName,rel.FromColumnName,rel.ToTableName,rel.ToColumnName,rel.IsActive) == ('Tickets','Submitted Date','Calendar','Date',1)
t = report.get_table('Tickets')
dates = report.get_table('Calendar')['Date']
assert len(dates) == 453 and dates.nunique() == 453
assert t['Submitted Date'].isin(dates).all()
assert len(t) == t['Ticket ID'].nunique() == 622
for name in ['form_responses_tickets','ticket_resolution_log']:
    source = pd.read_csv(root / (name+'.csv'),keep_default_na=False)
    assert len(source) == 622 and set(source['Ticket ID']) == set(t['Ticket ID'])
closed = t[t.Status == 'Resolved']
assert len(closed) == 615 and t['Resolved At'].isna().sum() == 7
assert closed.FCR.sum() == 393 and closed.Reopened.sum() == 15
assert (t['Steps Tried']=='None').sum() == 91
assert round(closed['Hours To Resolve'].mean(),1) == 3.5
assert round(closed['Hours To Resolve'].median(),1) == 2.0
assert len(t[t.Department=='Finance']) == 95
with ZipFile(path) as z:
    assert z.testzip() is None
    pages = json.loads(z.read('Report/Layout').decode('utf-16-le'))['sections']
    assert [p['displayName'] for p in pages] == ['Overview','Resolution Performance','Data Quality']
(root/'Measures.dax').write_text('\n\n'.join(m.Name+' = '+m.Expression for m in report.dax_measures.itertuples())+'\n',encoding='utf8')
print('Passed model, data, metric and page checks.')
