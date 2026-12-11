"""Build the IT Service Desk Analytics Power BI report (.pbix) with pbix-mcp.

Reads form_responses_tickets.csv + ticket_resolution_log.csv, cleans/joins them,
and writes ServiceDeskAnalytics.pbix (3 pages) with an embedded data model.
"""
import io, json, zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
from pbix_mcp.builder import PBIXBuilder

HERE = Path(__file__).resolve().parent
OUT = HERE / "ServiceDeskAnalytics.pbix"

# ---------- Load + clean ----------
form = pd.read_csv(HERE / "form_responses_tickets.csv", keep_default_na=False)
res = pd.read_csv(HERE / "ticket_resolution_log.csv", keep_default_na=False, na_values=[""])

df = form.merge(res, on="Ticket ID", how="left", validate="one_to_one")
df["SubmittedAt"] = pd.to_datetime(df["Timestamp"], format="%m/%d/%Y %H:%M:%S")
df["ResolvedAt"] = pd.to_datetime(df["Resolved At"], format="%m/%d/%Y %H:%M:%S", errors="coerce")
df["HoursToResolve"] = ((df["ResolvedAt"] - df["SubmittedAt"]).dt.total_seconds() / 3600).round(2)
df["SubmittedDate"] = df["SubmittedAt"].dt.normalize()
df["FCR"] = (df["First Contact Resolution"] == "Yes").astype(int)
df["Reopened"] = (df["Reopened"] == "Yes").astype(int)
urgency_order = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}
df["UrgencyOrder"] = df["Urgency"].map(urgency_order).astype(int)


def none_if_nan(v):
    return None if pd.isna(v) else v


tickets_rows = []
for r in df.itertuples(index=False):
    tickets_rows.append({
        "Ticket ID": r[df.columns.get_loc("Ticket ID")],
        "Submitted At": r.SubmittedAt.to_pydatetime(),
        "Submitted Date": r.SubmittedDate.to_pydatetime(),
        "Department": r.Department,
        "Issue Type": r[df.columns.get_loc("Issue Type")],
        "Urgency": r.Urgency,
        "Urgency Order": int(r.UrgencyOrder),
        "Steps Tried": r[df.columns.get_loc("Steps Tried")],
        "Assigned To": r[df.columns.get_loc("Assigned To")],
        "Status": r.Status,
        "Resolved At": None if pd.isna(r.ResolvedAt) else r.ResolvedAt.to_pydatetime(),
        "Hours To Resolve": none_if_nan(r.HoursToResolve),
        "FCR": int(r.FCR),
        "Reopened": int(r.Reopened),
        "Resolution Category": none_if_nan(r[df.columns.get_loc("Resolution Category")]) or "Unresolved",
    })

# Calendar (continuous dates)
dates = pd.date_range(df["SubmittedDate"].min(), df["SubmittedDate"].max(), freq="D")
calendar_rows = [{
    "Date": d.to_pydatetime(),
    "Year": int(d.year),
    "Month": d.strftime("%Y-%m"),
    "Month Number": int(d.year * 100 + d.month),
    "Weekday": d.strftime("%a"),
} for d in dates]

# Data-quality audit (disconnected table)
quality_rows = [
    {"Check": "Form submissions", "Value": int(len(form))},
    {"Check": "Resolution log rows", "Value": int(len(res))},
    {"Check": "Tickets without a resolution row", "Value": int(df["Status"].isna().sum())},
    {"Check": "Open / in-progress tickets (no resolved time)", "Value": int(df["ResolvedAt"].isna().sum())},
    {"Check": "Tickets where user tried nothing first", "Value": int((df["Steps Tried"] == "None").sum())},
    {"Check": "Duplicate ticket IDs", "Value": int(df["Ticket ID"].duplicated().sum())},
]

# ---------- Model ----------
b = PBIXBuilder("ServiceDeskAnalytics")
b.add_table("Tickets", [
    {"name": "Ticket ID", "data_type": "String"},
    {"name": "Submitted At", "data_type": "DateTime"},
    {"name": "Submitted Date", "data_type": "DateTime"},
    {"name": "Department", "data_type": "String"},
    {"name": "Issue Type", "data_type": "String"},
    {"name": "Urgency", "data_type": "String"},
    {"name": "Urgency Order", "data_type": "Int64"},
    {"name": "Steps Tried", "data_type": "String"},
    {"name": "Assigned To", "data_type": "String"},
    {"name": "Status", "data_type": "String"},
    {"name": "Resolved At", "data_type": "DateTime"},
    {"name": "Hours To Resolve", "data_type": "Double"},
    {"name": "FCR", "data_type": "Int64"},
    {"name": "Reopened", "data_type": "Int64"},
    {"name": "Resolution Category", "data_type": "String"},
], rows=tickets_rows)
b.add_table("Calendar", [
    {"name": "Date", "data_type": "DateTime"},
    {"name": "Year", "data_type": "Int64"},
    {"name": "Month", "data_type": "String"},
    {"name": "Month Number", "data_type": "Int64"},
    {"name": "Weekday", "data_type": "String"},
], rows=calendar_rows)
b.add_table("Data Quality", [
    {"name": "Check", "data_type": "String"},
    {"name": "Value", "data_type": "Int64"},
], rows=quality_rows)
b.add_relationship("Tickets", "Submitted Date", "Calendar", "Date")

M = "Tickets"
b.add_measure(M, "Total Tickets", "COUNTROWS(Tickets)", format_string="#,0")
b.add_measure(M, "Resolved Tickets",
              'CALCULATE(COUNTROWS(Tickets), Tickets[Status] = "Resolved")', format_string="#,0")
b.add_measure(M, "Open Backlog",
              'COALESCE(CALCULATE(COUNTROWS(Tickets), Tickets[Status] <> "Resolved"), 0)', format_string="#,0")
b.add_measure(M, "FCR %",
              'DIVIDE(CALCULATE(SUM(Tickets[FCR]), Tickets[Status] = "Resolved"), [Resolved Tickets])',
              format_string="0.0%")
b.add_measure(M, "Avg Hours to Resolve", "AVERAGE(Tickets[Hours To Resolve])", format_string="0.0")
b.add_measure(M, "Median Hours to Resolve", "MEDIAN(Tickets[Hours To Resolve])", format_string="0.0")
b.add_measure(M, "Reopen %", "DIVIDE(SUM(Tickets[Reopened]), [Resolved Tickets])", format_string="0.0%")
b.add_measure(M, "Tried Nothing First %",
              'DIVIDE(COALESCE(CALCULATE(COUNTROWS(Tickets), KEEPFILTERS(Tickets[Steps Tried] = "None")), 0), [Total Tickets])',
              format_string="0.0%")


def card(name, measure, x, y, w=290, h=110):
    return {"type": "card", "name": name, "config": {"measure": measure}, "x": x, "y": y, "width": w, "height": h}


def chart(kind, name, cat_table, cat_col, measure, x, y, w, h):
    return {"type": kind, "name": name,
            "config": {"roles": {"Category": [{"table": cat_table, "column": cat_col}],
                                 "Y": [{"measure": measure}]}},
            "x": x, "y": y, "width": w, "height": h}


# Native visuals are positioned over a static title bar and page background.
b.add_page("Overview", [
    card("total","Total Tickets",20,79,300,105),
    card("first","FCR %",333,79,300,105),
    card("mean","Avg Hours to Resolve",646,79,300,105),
    card("open","Open Backlog",959,79,301,105),
    chart("lineChart","volume","Calendar","Month","Total Tickets",20,198,922,211),
    {"type":"slicer","name":"dept","config":{"column":{"table":"Tickets","column":"Department"}},
     "x":955,"y":198,"width":305,"height":321},
    chart("clusteredBarChart","issues","Tickets","Issue Type","Total Tickets",20,422,922,280),
    card("median","Median Hours to Resolve",955,532,305,170)])
def table(name,fields,x,y,w,h):
    return dict(type='tableEx',name=name,config=dict(columns=fields),x=x,y=y,width=w,height=h)
b.add_page("Resolution Performance",[
    chart("clusteredColumnChart","speed","Tickets","Urgency","Avg Hours to Resolve",20,79,597,299),
    chart("clusteredBarChart","fcr","Tickets","Issue Type","FCR %",630,79,630,299),
    chart("clusteredBarChart","reopen","Tickets","Issue Type","Reopen %",20,391,597,311),
    table("staff",[dict(table="Tickets",column="Assigned To")]+[dict(measure=k) for k in
        ["Resolved Tickets","Open Backlog","Avg Hours to Resolve","FCR %"]],630,391,630,311)])
b.add_page("Data Quality",[
    card("resolved","Resolved Tickets",20,79,300,112),
    card("pending","Open Backlog",333,79,300,112),
    card("tried","Tried Nothing First %",646,79,300,112),
    card("reopened","Reopen %",959,79,301,112),
    table("audit",[dict(table="Data Quality",column=k) for k in ["Check","Value"]],20,204,552,498),
    chart("clusteredBarChart","steps","Tickets","Steps Tried","Total Tickets",585,204,675,498)])
titles={"volume":"Monthly ticket volume","issues":"Tickets by issue type",
        "speed":"Average resolution time by urgency (hours)","fcr":"First-contact resolution by issue type",
        "reopen":"Reopened tickets by issue type (%)","staff":"Technician workload",
        "audit":"Intake and resolution log checks","steps":"Steps tried before submitting a ticket"}
def literal(s):
    return {"expr":{"Literal":{"Value":s}}}
def properties(**kw):
    return [dict(properties=kw)]
def color(value):
    return dict(solid=dict(color=literal("'"+value+"'")))
def decorate(container):
    cfg=json.loads(container['config'])
    name=cfg['name']
    visual=cfg['singleVisual']
    kind=visual['visualType']
    if name in ('issues','speed','fcr','reopen','steps'):
        query=json.loads(container['query'])
        proto=visual['prototypeQuery']
        order=[dict(Direction=1 if name=='speed' else 2,Expression={'Measure':proto['Select'][1]['Measure']})]
        proto['OrderBy']=order
        query['Commands'][0]['SemanticQueryDataShapeCommand']['Query']['OrderBy']=order
        container['query']=json.dumps(query)
    obj=visual.setdefault('objects',{})
    vc=visual.setdefault('vcObjects',{})
    vc['background']=properties(show=literal('true'),color=color('#FFFFFF'),transparency=literal('0D'))
    if name in titles:
        vc['title']=properties(show=literal('true'),text=literal("'"+titles[name]+"'"),fontSize=literal('13D'),
                               fontColor=color('#172F51'),bold=literal('true'))
    if kind=='card':
        obj['labels']=properties(fontSize=literal('32D'),color=color('#204C85'),labelDisplayUnits=literal('1D'))
        obj['categoryLabels']=properties(fontSize=literal('12D'),color=color('#324761'))
    if 'Chart' in kind:
        ink={'reopen':'#BC573E','fcr':'#108279','steps':'#108279','volume':'#108279'}.get(name,'#3167A4')
        obj['dataPoint']=properties(defaultColor=color(ink))
        obj['categoryAxis']=properties(showAxisTitle=literal('false'),maxMarginFactor=literal('45D'))
        obj['valueAxis']=properties(showAxisTitle=literal('false'))
        if kind!='lineChart':
            obj['labels']=properties(show=literal('true'),labelDisplayUnits=literal('1D'))
    if kind=='tableEx':
        size=literal('12D' if name=='audit' else '10D')
        obj['values']=properties(fontSize=size)
        obj['columnHeaders']=properties(fontSize=size)
        obj['grid']=properties(rowPadding=literal('12D'))
        if name=='audit':
            obj['total']=properties(totals=literal('false'))
    container['config']=json.dumps(cfg)
def heading(page,i,resources,out):
    name=f'header{i}.svg'
    resources.append(dict(name=name,path=name,type=100))
    svg=f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720">
    <rect width="1280" height="720" fill="#edf2f7"/>
    <rect width="1280" height="64" fill="#142f51"/>
    <rect x="22" y="17" width="5" height="30" fill="#4ad2bd"/>
    <text x="42" y="42" font-family="Segoe UI" font-size="25" font-weight="600" fill="white">{page['displayName']}</text>
    <text x="1258" y="39" text-anchor="end" font-family="Segoe UI" font-size="15" fill="#e2edf9">IT Service Desk   |   Sep 2025 – Nov 2026   |   Simulated data</text></svg>"""
    out.writestr('Report/StaticResources/RegisteredResources/'+name,svg.encode())
    pos=dict(x=0,y=0,width=1280,height=720,z=0,tabOrder=99000)
    item={'ResourcePackageItem':dict(PackageName='RegisteredResources',PackageType=1,ItemName=name)}
    image=dict(visualType='image',objects=dict(general=properties(imageUrl={'expr':item})),
               vcObjects=dict(padding=properties(**{k:literal('0D') for k in ['top','bottom','left','right']})))
    config=dict(name=f'abcde{i:015x}',layouts=[dict(id=0,position=pos)],singleVisual=image)
    page['visualContainers'].insert(0,dict(**pos,config=json.dumps(config),filters='[]'))
with zipfile.ZipFile(io.BytesIO(b.build())) as src, zipfile.ZipFile(OUT,'w',zipfile.ZIP_DEFLATED) as out:
    for file in src.namelist():
        payload=src.read(file)
        if file=='[Content_Types].xml':
            payload=payload.replace(b'</Types>',b'<Default Extension="svg" ContentType="image/svg+xml"/></Types>')
        if file=='Report/Layout':
            layout=json.loads(payload.decode('utf-16-le'))
            resources=[]
            layout['resourcePackages']=[{'resourcePackage':dict(name='RegisteredResources',type=1,disabled=False,items=resources)}]
            for i,page in enumerate(layout['sections']):
                page['displayOption']=1
                for j,container in enumerate(page['visualContainers']):
                    container['z']=(j+1)*1000
                    decorate(container)
                heading(page,i,resources,out)
            payload=json.dumps(layout).encode('utf-16-le')
        out.writestr(file,payload)
print('Saved',OUT)
