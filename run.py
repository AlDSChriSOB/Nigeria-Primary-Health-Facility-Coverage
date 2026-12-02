import csv, hashlib, html, io, json, re, statistics, subprocess, sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode
from tempfile import TemporaryDirectory

DHS='https://www.dhsprogram.com/pubs/pdf/FR395/FR395.pdf'
POP='https://microdata.nigerianstat.gov.ng/index.php/catalog/182/download/1392/Demographic%20Bulletin%202023.pdf'
ARC='https://services3.arcgis.com/BU6Aadhn6tbBEdyk/ArcGIS/rest/services/GRID3_NGA_health_facilities_v2_0/FeatureServer/0/query'
ARCQ=ARC+'?'+urlencode(dict(where='1=1',outStatistics=json.dumps([dict(statisticType='count',onStatisticField='OBJECTID',outStatisticFieldName='n')]),groupByFieldsForStatistics='state,facility_level',returnGeometry='false',f='json'))
FIN='https://thedocs.worldbank.org/en/doc/be6615202d1f08a25855c8ac2d615122-0050012025/related/GlobalFindexDatabase2025.csv'
STATES=set('Abia|Adamawa|Akwa Ibom|Anambra|Bauchi|Bayelsa|Benue|Borno|Cross River|Delta|Ebonyi|Edo|Ekiti|Enugu|FCT|Gombe|Imo|Jigawa|Kaduna|Kano|Katsina|Kebbi|Kogi|Kwara|Lagos|Nasarawa|Niger|Ogun|Ondo|Osun|Oyo|Plateau|Rivers|Sokoto|Taraba|Yobe|Zamfara'.split('|'))
W=set('Lowest Second Middle Fourth Highest'.split())
def norm(x):
    x=x.strip().removesuffix(' state').title()
    return 'FCT' if x in ('Fct-Abuja','Fct Abuja','Fct') else x
def pdf(data):
    with TemporaryDirectory() as d:
        p=Path(d)/'file.pdf';p.write_bytes(data)
        r=subprocess.run(['pdftotext','-layout',str(p),'-'],check=True,capture_output=True)
        return r.stdout.decode()
def parse_health(data):
    t=pdf(data)
    # Start at actual layout tables (headings following a page break); retain first Total only for live births.
    a=t.split('\fTable 9.8 Place of delivery\n',1)[1].split('STILLBIRTHS',1)[0]
    b=re.split(r'\f\s*Table 10\.4 Vaccinations by background characteristics\n',t,1)[1].split('Table 10.5',1)[0]
    def get(block, label, i, j):
        rows={}
        for line in block.splitlines():
            p=re.split(r'\s{2,}',line.strip()); n=norm(p[0])
            if n not in STATES|W|{'Total','Urban','Rural'} or n in rows or len(p)<=max(i,j): continue
            raw=p[i]
            try: value=float(raw.strip('()')); size=int(p[j].replace(',',''))
            except ValueError: continue
            rows[n]=(value,size,raw.startswith('('))
        assert len(rows)==45 and set(rows)==STATES|W|{'Total','Urban','Rural'},(label,len(rows),STATES-set(rows))
        return [('State' if n in STATES else 'Wealth quintile' if n in W else 'Residence' if n in ('Urban','Rural') else 'National',n,label,v,k,'Caution: published small-sample estimate' if f else '') for n,(v,k,f) in rows.items()]
    return get(a,'Live births delivered in a facility',7,8)+get(b,'Fully vaccinated (basic antigens), age 12–23 months',21,24)
def parse_facility(a,p):
    rows={}
    for x in json.loads(a)['features']:
        x=x['attributes']
        k=(norm(x['state']),x['facility_level'])
        if k in rows: raise ValueError('duplicate state and level')
        rows[k]=int(x['n'])
    assert {x for x,l in rows if l=='Primary'}==STATES
    t=pdf(p).split('\fAnnex 3 : Projected Population, 2023\n',1)[1].split(' Source: National Population Commission',1)[0]
    pop={}
    for line in t.splitlines():
        f=re.split(r'\s{2,}',line.strip())
        if len(f)==4 and norm(f[0]) in STATES|{'Nigeria'}:
            m,w,n=map(lambda x:int(x.replace(',','')),f[1:])
            assert m+w==n
            assert norm(f[0]) not in pop
            pop[norm(f[0])]=n
    assert set(pop)==STATES|{'Nigeria'} and sum(pop[s] for s in STATES)==pop['Nigeria']
    return [(s,rows[s,'Primary'],pop[s],round(rows[s,'Primary']*100000/pop[s],3),rows.get((s,'Secondary'),0),rows.get((s,'Tertiary'),0),rows.get((s,'Unknown'),0)) for s in sorted(STATES) if (s,'Primary') in rows]
def parse_findex(raw):
    rows=[]
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        if r['codewb']!='NGA' or r['group'] not in ('all','gender','income','age_cat','urbanicity','education','laborforce'):continue
        def cv(k):
            v=r[k]
            return '' if v in ('NA','') else round(100*float(v),3)
        rows.append((int(r['year']),r['group'],r['group2'],cv('mobileaccount_t_d'), cv('account_t_d'),cv('fiaccount_t_d')))
    assert len(rows)>40 and len({x[:3] for x in rows})==len(rows)
    return rows
CONFIG={
'14':('Nigeria’s maternal and child healthcare gaps',['Breakdown','Area or group','Indicator','Percent','Weighted denominator','Caution'],[DHS],'Nigeria DHS 2024, tables 9.8 and 10.4. The indicators capture care coverage, not mortality or causal effects. Wealth and residence are separately tabulated, not joint estimates. Counts are rounded weighted denominators; no confidence intervals or LGA estimates are inferred. Parenthesized estimates are flagged.'),
'15':('Nigeria’s listed primary healthcare coverage',['State','Primary records','Projected population 2023','Primary records/100,000','Secondary records','Tertiary records','Unknown level records'],[ARCQ,POP],'GRID3 v2.0 incorporates 2024 registry inputs but is non-exhaustive and non-validated; presence does not mean a facility is active or sufficiently staffed. Denominators are NPC projections published in the NBS Demographic Bulletin 2023. State counts screen data coverage; they do not prove service gaps, travel times or LGA capacity. No facility names or points are collected.'),
'18':('Nigeria’s mobile money and financial inclusion',['Year','Breakdown','Adult group','Mobile money account (%)','Any account (%)','Financial-institution account (%)'],[FIN],'World Bank Global Findex 2025 country-level public aggregate database. Shares refer to adults age 15+. Blank means unavailable; it is not zero. Urban/rural are residence groups, not state estimates. These are national survey estimates, not provider counts, app-level adoption or evidence of causation.')
}
def facts(kind, rows):
    if kind=='14':
        d={(r[1],r[2]):r[3] for r in rows}
        return {i:{'national':d['Total',i],'highest_wealth_minus_lowest_pp':round(d['Highest',i]-d['Lowest',i],1),'urban_minus_rural_pp':round(d['Urban',i]-d['Rural',i],1),'states_conventionally_reported_below_national':sum(r[0]=='State' and r[2]==i and r[3]<d['Total',i] and not r[5] for r in rows)} for i in dict.fromkeys(r[2] for r in rows)}
    if kind=='15':
        return {'states':len(rows),'primary_facility_records':sum(r[1] for r in rows),'national_listed_primary_per_100k':round(100000*sum(r[1] for r in rows)/sum(r[2] for r in rows),2),'lowest_coverage_first':[[r[0],r[3]] for r in sorted(rows,key=lambda r:r[3])[:5]]}
    d={r[2]:r[3] for r in rows if r[0]==2024}
    return {'national_mobile_money_accounts_pct':d['all'],'men_minus_women_pp':round(d['men']-d['women'],2),'urban_minus_rural_pp':round(d['urban']-d['rural'],2),'age_25plus_minus_15to24_pp':round(d['age 25+']-d['ages 15-24'],2)}
def checks(k,rows):
    assert len(rows)>=37
    if k=='14':
        assert len(rows)==90 and len({tuple(r[:3]) for r in rows})==90
        assert all(0<=r[3]<=100 and r[4]>0 for r in rows)
        assert {r[3] for r in rows if r[1]=='Total'}=={43.3,39.4}
    elif k=='15':
        assert len(rows)==37 and sum(r[2] for r in rows)==221250127
        assert all(r[1]>0 and abs(r[3]-100000*r[1]/r[2])<=0.000501 for r in rows)
    else:
        assert len({tuple(r[:3]) for r in rows})==len(rows)
        assert all(x=='' or 0<=x<=100 for r in rows for x in r[3:])
        assert round(facts(k,rows)['national_mobile_money_accounts_pct'],1)==32.8
def render(cfg, rows, summary):
    title,cols,sources,caveat=cfg
    e=lambda x:html.escape(str(x))
    h=''.join('<th scope="col">'+e(x)+'</th>' for x in cols)
    b=''.join('<tr>'+''.join('<td>'+e(v)+'</td>' for v in r)+'</tr>' for r in rows)
    fs=''.join('<li><b>'+e(k.replace('_',' '))+'</b>: '+e(v)+'</li>' for k,v in summary.items())
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>body{{font:16px/1.5 system-ui;margin:auto;padding:clamp(1rem,5vw,3rem);max-width:75rem;background:#f0f5ef;color:#183026}}h1{{font-size:clamp(2rem,5vw,3.5rem);line-height:1.15}}h2{{color:#234837}}a{{color:#075a40}}section{{background:white;border:1px solid #afc5b4;border-radius:15px;padding:1.1rem;margin:1rem 0}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%}}th,td{{text-align:left;padding:.55rem;border-bottom:1px solid #dbe8dc}}th{{background:#e4efe8}}input{{padding:.35rem;font:inherit}}tr[hidden]{{display:none}}</style><main><p>UK &amp; NIGERIA / DATA ANALYTICS</p><h1>{e(title)}</h1><section><h2>Findings</h2><ul>{fs}</ul><p>{e(caveat)}</p></section><section><h2>Explore the data</h2><label for="filter">Filter by text</label> <input id="filter" type="search"><p><a download href="observations.csv">Download CSV</a> · <a href="provenance.json">See provenance</a></p><div class="scroll"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div></section></main><script>const q=document.querySelector('#filter');q.addEventListener('input',()=>{{for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(q.value.toLowerCase().trim())}})</script></html>"""
def main():
    p=Path(__file__).resolve().parent;k=p.name[:2]
    cfg=CONFIG[k]
    snap=p/'snapshot.json'
    if '--refresh' in sys.argv or '--cache' in sys.argv:
        if '--cache' in sys.argv:
            c=Path(sys.argv[sys.argv.index('--cache')+1]); raw=[(c/n).read_bytes() for n in {'14':['dhs.pdf'],'15':['facilities.json','pop.pdf'],'18':['findex.csv']}[k]]
        else:
            raw=[urlopen(u,timeout=90).read() for u in cfg[2]]
        extract={'14':parse_health,'15':parse_facility,'18':parse_findex}[k](*raw)
        sources=[{'url':u,'sha256':hashlib.sha256(b).hexdigest()} for u,b in zip(cfg[2],raw)]
        checks(k,extract)
        snap.write_text(json.dumps(dict(rows=extract,sources=sources),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    data=json.loads(snap.read_text(encoding='utf-8')); rows=data['rows'];checks(k,rows);s=facts(k,rows)
    (p/'index.html').write_text(render(cfg,rows,s),encoding='utf-8')
    with (p/'observations.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(cfg[1]);w.writerows(rows)
    (p/'provenance.json').write_text(json.dumps({'sources':data['sources'],'observations':len(rows),'findings':s,'limitations':cfg[3]},indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    if '--test'in sys.argv:
        with (p/'observations.csv').open(encoding='utf-8') as f:assert len(list(csv.reader(f)))==len(rows)+1
        assert 'id="filter"' in (p/'index.html').read_text(encoding='utf-8')
    print(k,len(rows),json.dumps(s,ensure_ascii=False))
if __name__=='__main__': main()
