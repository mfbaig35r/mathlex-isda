"""Checks CDM sample data files against their PDFs with the Mathlex kernel.
The data file is the document under check; the PDF's text is a text layer source.

    pip install "git+https://github.com/mfbaig35r/mathlex#subdirectory=kernel"
    git clone https://github.com/finos/common-domain-model
    python check_cdm_samples.py common-domain-model

Needs Python 3.13 and pdftotext (poppler). Covers 29 credit support documents; the two Euroclear files are skipped.
Prototype: it finds each term with patterns written for these samples. Terms it cannot find are listed as "not read"."""
import json,re,glob,os,sys,subprocess,tempfile,collections
from pathlib import Path
from mathlex_kernel.check import check
from mathlex_kernel.core import canonical
from mathlex_kernel.readers import text as treader
D=(sys.argv[1] if len(sys.argv)>1 else '.')+'/examples/samples/legal-agreements/isda-credit-support-annex-docs'
Q={"quote":True}; op=lambda o,*a,**k:{"op":"core."+o,"args":list(a),**({"opts":k} if k else {})}
T=lambda s:{"text":s}
def pick(m,e=Q):
    items=list(m.items()); out=T("?")
    for k,v in reversed(items): out=op("if",op("eq",e,T(k)),T(v),out)
    return out
CCY=pick({"United States Dollars":"USD","United States Dollar":"USD","USD":"USD","Termination Currency i.e., USD":"USD","Euro":"EUR","EUR":"EUR","Great British Pounds":"GBP"})
MON=pick({m:f"{i:02}" for i,m in enumerate("January February March April May June July August September October November December".split(),1)})
hours={}
for h in range(24):
    H=h%12 or 12; ap="a.m." if h<12 else "p.m."
    hours[f"{H}:00 {ap}"]=f"{h:02}:00:00"
hours.update({"3:00pm":"15:00:00","4:00pm":"16:00:00","1:00pm":"13:00:00","1.00pm":"13:00:00","10.00am":"10:00:00","5:00pm":"17:00:00","10:00am.":"10:00:00","11:00am.":"11:00:00","13:00":"13:00:00","12 noon":"12:00:00"})
TIME=pick(hours); LAW=pick({"English Law":"GBEN","New York Law":"USNY"})
DAY=op("if",op("lt",op("integer",Q),{"number":"10"}),op("concat",T("0"),Q),Q)
def g(d,*p):
    for k in p:
        try:d=d[k]
        except Exception:return None
    return d
def layer(pdf):
    t=subprocess.run(["pdftotext","-layout",pdf,"-"],capture_output=True,text=True).stdout
    t="".join(c for c in t if c.isprintable() or c.isspace())
    return re.sub(r"\s+"," ",t).replace("#"," ").replace("\ufffc"," ").strip()
def money(n,mil):
    if re.fullmatch("[Zz]ero",n): return op("if",op("eq",op("lower",Q),T("zero")),{"number":"0"},{"number":"-1"})
    return op("mul",op("integer",Q),{"number":"1000000"}) if mil else op("integer",Q)
num=lambda i:i.startswith(('minimum','threshold','rounding'))
def one(js):
    d=json.load(open(js)); pdf=js[:-5]+".pdf"; L=layer(pdf); e=g(d,'agreementTerms','agreement','creditSupportAgreementElections'); o=e['creditSupportObligations']
    fields=[]   # id, shown in data, quote span in layer, derivation
    skipped=[]
    def add(i,val,m,grp,der):
        if val is None: return
        if m is None or der is None: skipped.append(i); return
        fields.append((i,str(val),m.span(grp),der))
    am=lambda k,p:next((g(x,'fixedAmount','amount','value') for x in g(o,k,'partyElection') or [] if x.get('party')==p),None)
    M=r"((?:\d[\d,]*\d)|[Zz]ero|\d[\d,.]*)( [Mm]illion)?"
    for k,n in (('minimumTransferAmount','Minimum Transfer Amount'),('threshold','Threshold')):
        for p,P in (('Party1','A'),('Party2','B')):
            v=am(k,p)
            m=re.search(rf"{n}(?: \(IM\))?[”\"] means:?,? with respect to Party {P}(?: at any time)?: ?(?:USD |EUR |EURO |GBP |\$ ?)?{M}",L) or (re.search(rf"{n}[”\"] means with respect to Party A and Party B: USD {M}",L))
            add(f"{k}.{P}",v,m,1,money(m.group(1),m.group(2)) if m else None)
    add("base_currency",g(e,'baseAndEligibleCurrency','baseCurrency'),re.search(r"Base Currency[”\"] means:? (?:United States Dollars, unless otherwise specified here: (?=Gr))?(Great British Pounds|United States Dollars?|Termination Currency i\.e\., USD|USD|Euro|EUR)",L),1,CCY)
    add("resolution_time",g(e,'disputeResolution','resolutionTime','hourMinuteTime'),re.search(r"Resolution Time[”\"] means (\d+[:.]\d\d(?: ?(?:[ap]\.m\.|[ap]m\.?))?|12 noon)",L),1,TIME)
    add("notification_time",g(e,'calculationAndTiming','notificationTime','partyElections',0,'notificationTime','hourMinuteTime'),re.search(r"Notification Time(?: \(IM\))?[”\"]:? means (\d+[:.]\d\d(?: ?(?:[ap]\.m\.|[ap]m\.?))?|12 noon)",L),1,TIME)
    add("rounding",g(o,'rounding','deliveryAmount'),re.search(r"integral multiple of (?:USD |EUR |GBP |\$)?(\d[\d,]*\d)",L),1,op("integer",Q))
    add("governing_law",g(d,'legalAgreementIdentification','governingLaw'),re.search(r"Subject to (English Law|New York Law)",L),1,LAW)
    DM=r"(?:(?P<m1>[A-Z][a-z]+) (?P<d1>\d+)(?:st|nd|rd|th)?,? (?P<y1>\d{4})|(?P<d2>\d+)(?:st|nd|rd|th)? (?P<m2>[A-Z][a-z]+) (?P<y2>\d{4}))"
    def date(i,iso,m):
        if iso is None: return
        if m is None: skipped.append(i); return
        s='1' if m.group('y1') else '2'
        for part,(a,b),der in (('year',(0,4),None),('month',(5,7),MON),('day',(8,10),DAY)):
            grp={'year':'y','month':'m','day':'d'}[part]+s; fields.append((f"{i}.{part}",iso[a:b],m.span(grp),der))
    head=L[:900]
    date("agreement_date",d.get('agreementDate'),re.search(r"(?:made on|dated as of) "+DM,head))
    date("master_date",g(e,'masterAgreementDatedAsOfDate','masterAgreementDatedAsOfDate'),re.search(r"Master Agreement[^\d]{0,40}dated as of "+DM,head))
    doc="Data record\n\n"+"\n\n".join(f"{i}: {v}" for i,v,_,_ in fields)+"\n"; lay="Text layer\n\n"+L+"\n"
    parsed=treader.read(lay.encode()); body=parsed.part("body").blocks[1].text; off=body.find(L); assert off==0 and body==L,(len(body),len(L))
    blobs={}
    def addb(b): a=canonical.content_address(b); blobs[a]=b; return a
    j=lambda v:addb(canonical.dumps(v)); src=addb(lay.encode()); claims=[]
    for n,(i,v,(a,b),der) in enumerate(fields):
        ev={"source":src,"locator":{"path":["body","p",1],"start":a,"end":b},"quote":L[a:b]}
        if der is not None: ev["derivation"]=der
        claims.append({"id":re.sub("party1","party_a",re.sub("party2","party_b",re.sub(r"(?<=[a-z])(?=[A-Z])","_",i).lower())),"type":"value","kind":"core.integer" if num(i) else "core.text","at":{"path":["body","p",n+1],"start":len(i)+2,"end":len(i)+2+len(v)},"value":int(v) if num(i) else v,"evidence":ev})
    core=j({"manifest":"1","package":"core","version":"1.0.0","imports":[]}); de=j({"claims":{c["id"]:{"kind":c["kind"]} for c in claims},"rules":[]})
    man=j({"manifest":"1","package":"isda-sample","version":"0.1.0","imports":[{"package":"core","version":"1.0.0","manifest":core}],"types":[{"name":"isda-sample.csa-record","definition":de}]})
    lib=[{"package":"core","version":"1.0.0","manifest":core},{"package":"isda-sample","version":"0.1.0","manifest":man}]; AT="2026-12-25T00:00:00Z"
    so=[j({"signoff":"1","by":"rehearsal","role":"rehearsal","at":AT,"bound":{},"covers":{"kind":"package",**l}}) for l in lib]
    asm=j({"assumption":"1","name":"core.source_currency","by":"sample@example.com","role":"associate","at":AT,"statement":"Current versions.","covers":{"documents":["record"],"sources":[src]}})
    root=j({"trust_root":"1","authority":{"id":"rehearsal","kind":"rehearsal"},"issued_at":AT,"approvers":[{"by":"rehearsal","namespace":"*","role":"rehearsal"}],"records":[*so,asm]})
    ir=j({"ir":"1","document_type":"isda-sample.csa-record@0.1.0","producer":{"name":"isda-sample","version":"0.1.0"},"claims":claims})
    m={"mathlex_bundle":"1","as_of":"2026-12-25","purpose":"draft","documents":[{"id":"record","file":addb(doc.encode()),"media_type":"text/plain","type":"isda-sample.csa-record@0.1.0","ir":ir}],
       "sources":[{"hash":src,"class":"agreement","media_type":"text/plain","layer":{"of":canonical.content_address(open(pdf,'rb').read()),"method":{"engine":"pdftotext","version":"poppler","settings":"-layout, whitespace collapsed"}}}],
       "library":lib,"signoffs":so,"assumptions":[asm],"attestations":[],"trust_root":root}
    w=Path(tempfile.mkdtemp()); (w/'blobs').mkdir(); (w/'bundle.json').write_bytes(canonical.dumps(m))
    for a,b in blobs.items(): (w/'blobs'/a[7:]).write_bytes(b)
    r=check(w)
    if r.verdict is None: print(js,[x.message for x in r.failures][:5]); raise SystemExit
    v=json.loads(canonical.dumps(r.verdict))
    if v['failures']: print(v['failures'][:2])
    return v['documents'][0] if v['documents'] else None,skipped,{c['id']:c for c in claims}
tot=collections.Counter(); skip=0
for js in sorted(glob.glob(D+'/*/*/*.json')):
    if 'euroclear' in js: continue
    doc,sk,cl=one(js); skip+=len(sk); n=os.path.basename(js)[:-5]
    for c in doc['certificates']:
        tot[c['level']]+=1
        if c['failures']: print(f"{n:28}{c['claim']:28} data={str(c['value']):<12} pdf={cl[c['claim']]['evidence']['quote']!r}  [{c['failures'][0]['code']}] {c['failures'][0].get('found')}")
    if sk: print(f"{n:28}  not read: {', '.join(sk)}")
print(dict(tot),'not read',skip)
