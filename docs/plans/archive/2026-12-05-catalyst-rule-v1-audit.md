# Catalyst rule version 1 and its audit labels (2026-12-05)

**Status:** EVIDENCE, complete for version 1, not a registration. This is the frozen first version of the special situations catalyst rule and the 200 hand labels that measure it. The result, the false-positive shapes and the limits are in `docs/ideas/biotech-net-cash-runway.md`, section 6b. A revised rule is audited on a fresh sample and is never tuned on these labels.
**Written by:** indicagent-61, 2026-12-05, on lead indicagent-e2's brief.

## 1. Population, sample and label

- Filings: every 8-K of the biotech set (SIC 2834, 2836 and 8731) in the held years 2010 to 2012 and 2020 to 2026, read from the local Massive reference capture of 2026-11-26 (`data/massive/reference/filings_8k_text/20261126` under the repository root, not in git): 72,904 filings, 37,565 with a section of an admitted item, 13,510 hit by at least one class.
- Sample: seed 61. 25 hits per class drawn from that class's hits, then 50 from the conditioned filings with no hit. That gives 200 rows over 199 filings; one filing hit by two classes was drawn twice (once under each).
- Label: 1 when the filing reports a real event of the class the rule assigned; 0 otherwise. For an unhit filing (class `none`), 1 means a real event of an admitted class was missed.
- One labeller, who also wrote the rule, not blind to the class, reading about 340 characters around the match rather than the full filing. No second labeller and no agreement figure.

## 2. The rule, as run (verbatim)

The section split is the `Item N.NN` heading; a section ends at the next item heading.

```python
import json,re,random,collections
ITEMS={"1.01","3.01","3.02","7.01","8.01"}
CAUTION=re.compile(r"(?i)(forward[- ]looking statements?|cautionary (note|statement)|safe harbor)")
RULES={
 "result":r"(?i)\b(top-?line|primary endpoint|statistically significant|interim (data|results|analysis)|phase\s*(1|2|3|i{1,3})\b[^.]{0,80}\b(results?|data|trial|study)\b[^.]{0,60}(announc|report|met|did not)|(announc|report)\w*[^.]{0,60}\bphase\s*(1|2|3|i{1,3})\b[^.]{0,80}(results?|data))",
 "regulatory":r"(?i)(complete response letter|\bCRL\b|FDA[^.]{0,80}(approv|accept\w* (the|its)? ?(NDA|BLA|filing)|clinical hold|grant\w*|clear\w*)|(approv\w*|accept\w*)[^.]{0,60}(NDA|BLA|IND)\b|breakthrough therapy|fast track|orphan drug designation|PDUFA)",
 "scheduled":r"(?i)(PDUFA[^.]{0,100}(date|goal)|target action date|anticipate\w*[^.]{0,60}(topline|top-line|readout|data)[^.]{0,60}(first|second|third|fourth|1H|2H|Q[1-4]|quarter|half|20\d\d))",
 "financing":r"(?i)(underwrit\w+ (public )?offering|registered direct|private placement|at-the-market|securities purchase agreement|pricing of[^.]{0,30}offering|gross proceeds)",
 "partnership":r"(?i)((license|licensing|collaboration|partnership|option) (and [a-z]+ )?agreement|exclusive licen[sc]e|upfront payment|milestone payments?)",
 "restructuring":r"(?i)(reduction in (force|workforce)|strategic alternatives|wind[- ]?down|dissolution|delist\w*|going concern|reverse (stock )?split|bankruptcy|chapter 11)",
}
HEAD=re.compile(r"(?i)\bItem\s+(\d\.\d{2})\b")
def conditioned(t):
    parts=HEAD.split(t); out=[]
    for i in range(1,len(parts)-1,2):
        if parts[i] in ITEMS:
            body=parts[i+1]; m=CAUTION.search(body)
            out.append(body[:m.start()] if m else body)
    return " ".join(out)
def classes(t):
    c=conditioned(t); return {k:re.search(r,c) for k,r in RULES.items() if re.search(r,c)}, c
if __name__=="__main__":
    d=json.load(open("aud_all.json")); random.seed(61)
    pool=collections.defaultdict(list); nonhit=[]; withitems=0
    for i,(sym,fd,ft,acc,t) in enumerate(d):
        cl,c=classes(t)
        if c.strip(): withitems+=1
        for k in cl: pool[k].append(i)
        if c.strip() and not cl: nonhit.append(i)
    print("filings",len(d),"with a conditioned item section",withitems,"hits by class",{k:len(v) for k,v in pool.items()},"non-hit conditioned",len(nonhit))
    sample=[]
    for k in RULES: 
        for i in random.sample(pool[k],min(25,len(pool[k]))): sample.append((k,i))
    for i in random.sample(nonhit,50): sample.append(("NONE",i))
    json.dump(sample,open("aud_sample.json","w")); print(len(sample))
```

The population scan (`bio_all.csv` is the biotech set with CIK and symbol):

```python
import gzip,json,os
import pandas as pd
R="/home/bg/dev/indicagent/data/massive/reference/filings_8k_text/20261126"
b=pd.read_csv("bio_all.csv",dtype=str); ciks=dict(zip(b.cik.dropna(),b.sym[b.cik.notna()]))
out=[]
for n in sorted(os.listdir(R)):
    y=n[:4]
    if not (("2010"<=y<="2012") or y>="2020"): continue
    try: res=json.loads(gzip.open(f"{R}/{n}").read()).get("results") or []
    except Exception: continue
    for x in res:
        if x.get("cik") in ciks:
            out.append((ciks[x["cik"]],x["filing_date"],x.get("form_type"),x.get("accession_number"),x.get("items_text") or ""))
json.dump(out,open("aud_all.json","w")); print(len(out),len({o[0] for o in out}))
```

## 3. Labels

Columns: sample position, class the rule assigned, accession number, symbol, filing date, label, the text the rule matched.

```tsv
0	result	0001104659-26-021801	RYTM	2026-03-02	1	Primary endpoint
1	result	0001628280-22-010063	ARDX	2022-04-25	1	statistically significant
2	result	0001104659-22-100245	ELOX	2022-09-15	1	topline
3	result	0001193805-24-000022	IMUX	2024-01-05	0	topline
4	result	0001437749-23-029310	TZAC	2023-10-30	1	topline
5	result	0001193125-24-002888	ALLO	2024-01-05	0	primary endpoint
6	result	0001157523-12-003189	LCTX	2012-06-04	0	primary endpoint
7	result	0001493152-26-013785	TELO	2026-03-31	0	primary endpoint
8	result	0001193125-24-172762	BIOR	2024-07-01	1	topline
9	result	0001193125-24-203889	WHWK	2024-08-21	1	interim analysis
10	result	0001564590-20-041092	OVID	2020-08-25	1	topline
11	result	0001104659-25-027444	ALMS	2025-03-25	0	topline
12	result	0001619856-25-000065	CRBU	2025-11-03	1	announced results from its ongoing ANTLER phase 1 clinical trial evaluating vispa-cel in 2L LBCL patients, including the first data
13	result	0001962918-24-000018	SLRN	2024-03-11	1	Top-line
14	result	0001587221-22-000003	ZSAN	2022-01-05	1	announced the publication of Phase 1 clinical trial data
15	result	0001193125-24-086609	AMLX	2024-04-04	0	topline
16	result	0001104659-10-054455	VVUS	2010-10-29	1	Top-line
17	result	0001437749-26-018318	GNPX	2026-05-26	1	statistically significant
18	result	0001437749-20-025430	BCDA	2020-12-16	1	interim data
19	result	0001694665-22-000033	EVLO	2022-02-07	1	statistically significant
20	result	0001724521-24-000096	RCUS	2024-05-23	1	interim analysis
21	result	0001019687-12-001917	PPHM	2012-05-21	1	top-line
22	result	0001558370-25-009139	MTVA	2025-07-09	0	Top-line
23	result	0001739614-21-000096	INBXV	2021-10-12	1	interim results
24	result	0001193125-21-221419	LABP	2021-07-22	0	announce that Phase 2 data
25	regulatory	0001213900-25-099752	HLSQ	2025-10-17	1	FDA") had placed a clinical hold
26	regulatory	0001104659-22-085188	RIGL	2022-08-02	0	FDA withdraws the approv
27	regulatory	0001171843-21-006439	CYTK	2021-09-13	0	FDA approv
28	regulatory	0001193125-21-287391	SPRO	2021-09-30	0	FDA approv
29	regulatory	0001193125-25-273292	MTSR	2025-11-10	0	FDA Approv
30	regulatory	0001104659-26-115723	UTHR	2026-10-14	0	FDA approv
31	regulatory	0001564590-22-006704	OMED	2022-02-24	0	FDA-approv
32	regulatory	0001493152-23-001067	RTTR	2023-01-10	1	FDA) has granted
33	regulatory	0001553350-21-001182	SCPX	2021-12-21	0	FDA approv
34	regulatory	0000950170-24-114839	TORC	2024-10-16	1	FDA Clearance
35	regulatory	0001564590-22-020824	TXMD	2022-05-20	1	FDA approv
36	regulatory	0001104659-26-003121	FBIO	2026-01-13	1	FDA") approv
37	regulatory	0001087294-26-000055	CPIX	2026-07-13	0	FDA-approv
38	regulatory	0001493152-24-044514	ABEO	2024-11-12	1	Acceptance of BLA
39	regulatory	0001104659-24-121616	REPL	2024-11-21	1	FDA has granted
40	regulatory	0001595585-20-000118	TCDA	2020-08-24	1	complete response letter
41	regulatory	0001193125-26-109511	ALDX	2026-03-17	1	Complete Response Letter
42	regulatory	0001193125-25-180890	IVVD	2025-08-14	1	FDA on Rapid Pathway to Full Approv
43	regulatory	0001493152-24-041702	MIRA	2024-10-21	0	FDA-Approv
44	regulatory	0001193125-21-105632	ACAD	2021-04-05	1	complete response letter
45	regulatory	0001437749-22-027698	ZVRA	2022-11-18	1	FDA") granted
46	regulatory	0001628280-22-025148	AUPH	2022-09-19	1	FDA) approv
47	regulatory	0001193125-21-050038	ZSAN	2021-02-22	1	Complete Response Letter
48	regulatory	0001193125-20-033281	DCPH	2020-02-12	0	accepted our NDA
49	regulatory	0001193125-20-215346	LGNDV	2020-08-11	0	FDA publication, Approv
50	scheduled	0001193125-20-051105	ZGNX	2020-02-27	1	PDUFA") target action date
51	scheduled	0001140361-25-003266	INSM	2025-02-06	1	target action date
52	scheduled	0001689548-26-000069	PRAX	2026-06-29	1	PDUFA target action date
53	scheduled	0001193125-11-231096	CORT	2011-08-24	1	PDUFA) goal date
54	scheduled	0001171843-25-004091	BCRX	2025-06-25	1	PDUFA") goal date
55	scheduled	0001104659-20-105660	VCEL	2020-09-16	1	PDUFA (Prescription Drug User Fee Act) date
56	scheduled	0001860782-24-000011	TSVT	2024-02-05	0	anticipate that the ODAC will review data related to the second
57	scheduled	0001193125-10-275844	OREX	2010-12-08	1	PDUFA") action date
58	scheduled	0001564590-22-022637	OPXA	2022-06-07	1	PDUFA Target Action Date
59	scheduled	0001193125-20-240118	TOCA	2020-09-04	0	PDUFA, the FDA has 10 months from the filing date
60	scheduled	0001104659-20-004918	ICPT	2020-01-17	1	PDUFA") target action date
61	scheduled	0001479290-23-000006	RVNC	2023-01-09	1	PDUFA) date
62	scheduled	0001493152-22-002162	MTNB	2022-01-25	1	anticipates data from a third program in 2022
63	scheduled	0001104659-25-002839	CARM	2025-01-13	1	anticipates reporting initial data from the Phase 1 clinical trial in the fourth quarter of 2025
64	scheduled	0001140361-12-004945	WINT	2012-02-02	1	PDUFA Date) as its target action date
65	scheduled	0001171843-22-003762	CYTK	2022-05-17	1	PDUFA) target action date
66	scheduled	0001564590-21-007302	SCYX	2021-02-23	1	PDUFA) action date
67	scheduled	0001104659-26-120915	QURE	2026-11-02	1	PDUFA") target action date
68	scheduled	0001213900-24-023483	CTXR	2024-03-18	1	PDUFA) target action date
69	scheduled	0001293971-22-000004	BLUEV	2022-01-18	1	PDUFA goal date
70	scheduled	0001193125-26-430997	CLYM	2026-10-26	1	anticipates additional data from the PrisMN Phase 2 trial in 2027
71	scheduled	0001193125-21-330139	TCDA	2021-11-15	1	anticipates reporting topline results from the VALOR-CKD trial in the third quarter of 2022
72	scheduled	0001104659-11-043154	INCY	2011-08-03	1	PDUFA) date
73	scheduled	0001493152-25-017931	CING	2025-10-14	1	PDUFA") target action date
74	scheduled	0001193125-23-032941	CLVS	2023-02-13	1	PDUFA date
75	financing	0000950170-23-002189	LBPH	2023-02-08	1	gross proceeds
76	financing	0001140361-25-000337	SNTI	2025-01-06	1	securities purchase agreement
77	financing	0001213900-24-090153	CVKD	2024-10-24	1	gross proceeds
78	financing	0001104659-21-136567	CYRX	2021-11-10	1	pricing of its offering
79	financing	0001193125-20-309598	RETA	2020-12-03	1	underwritten public offering
80	financing	0001437749-20-003170	GNPX	2020-02-20	1	Securities Purchase Agreement
81	financing	0001193125-24-215939	IONS	2024-09-09	1	underwritten public offering
82	financing	0001193125-25-284609	IONS	2025-11-17	1	pricing of the Offering
83	financing	0001654954-20-007820	GRDX	2020-07-20	1	Private Placement
84	financing	0001493152-23-032245	SNCA	2023-09-11	1	Securities Purchase Agreement
85	financing	0000950103-25-013103	ADCT	2025-10-14	1	securities purchase agreement
86	financing	0000950170-24-123466	ASMB	2024-11-07	1	at-the-market
87	financing	0001193125-11-092808	SGMO	2011-04-11	1	pricing of the Offering
88	financing	0001193125-24-170599	CLYM	2024-06-27	1	Securities Purchase Agreement
89	financing	0001599298-22-000015	SMMT	2022-01-25	1	gross proceeds
90	financing	0001104659-24-069131	MBIO	2024-06-06	1	gross proceeds
91	financing	0001104659-21-035891	RACA	2021-03-15	1	Private Placement
92	financing	0001193125-25-317577	IMVT	2025-12-12	1	underwritten offering
93	financing	0001437749-25-027975	MBRX	2025-08-29	1	gross proceeds
94	financing	0001104659-25-062095	HYPD	2025-06-24	1	Securities Purchase Agreement
95	financing	0001213900-20-007353	RKTO	2020-03-25	1	underwritten public offering
96	financing	0001494650-20-000107	OPTN	2020-08-18	1	pricing of the Offering
97	financing	0001104659-22-010814	ZURA	2022-02-02	1	private placement
98	financing	0001193125-21-209282	SVRA	2021-07-07	1	gross proceeds
99	financing	0001193125-20-298237	ONCT	2020-11-19	1	gross proceeds
100	partnership	0001193125-10-284551	ARWR	2010-12-20	1	Milestone payments
101	partnership	0001654954-24-001923	TENX	2024-02-20	1	License Agreement
102	partnership	0001564590-21-061135	SNDX	2021-12-23	0	Collaboration and License Agreement
103	partnership	0001193125-21-177693	AMGN	2021-06-01	1	License and Collaboration Agreement
104	partnership	0001213900-22-020426	ALLR	2022-04-18	1	License Agreement
105	partnership	0001193125-26-458377	LCTX	2026-11-12	1	Exclusive License
106	partnership	0001213900-25-018135	ORMP	2025-02-27	1	License Agreement
107	partnership	0001610618-24-000050	CDTX	2024-04-24	0	License Agreement
108	partnership	0001438533-23-000002	TVTX	2023-02-17	0	Milestone Payment
109	partnership	0000950170-25-111319	LCTX	2025-08-26	1	collaboration agreement
110	partnership	0001193125-12-388034	PRTK	2012-09-11	0	Collaboration Agreement
111	partnership	0001401914-22-000022	DARE	2022-03-31	1	exclusive license
112	partnership	0001615219-22-000003	DCOY	2022-01-13	1	Collaboration Agreement
113	partnership	0000914475-21-000009	NBIX	2021-02-02	1	Collaboration and License Agreement
114	partnership	0001564590-20-018489	PRNB	2020-04-24	0	license agreement
115	partnership	0000886163-20-000129	LGNDV	2020-12-03	0	collaboration agreement
116	partnership	0001558370-24-004249	XLO	2024-03-28	1	exclusive license
117	partnership	0001104659-25-027444	ALMS	2025-03-25	1	collaboration and license agreement
118	partnership	0001193125-20-277495	RGNX	2020-10-27	1	milestone payment
119	partnership	0001193125-23-000222	TXMD	2023-01-03	0	License Agreement
120	partnership	0001654954-20-010790	PTN	2020-10-02	1	License Agreement
121	partnership	0001213900-22-041858	SLGC	2022-07-27	0	milestone payments
122	partnership	0001104659-20-003255	AXSM	2020-01-13	1	License Agreement
123	partnership	0001193125-20-298226	VTRS	2020-11-19	0	License Agreement
124	partnership	0001104659-20-105266	NVAX	2020-09-15	1	license agreement
125	restructuring	0001104659-24-108078	CARM	2024-10-11	1	Delisting
126	restructuring	0001493152-21-029697	SER	2021-11-23	1	Delisting
127	restructuring	0001104659-22-028725	PWUP	2022-03-01	0	dissolution
128	restructuring	0001558370-22-018209	MBIO	2022-11-25	1	delisted
129	restructuring	0001493152-26-015602	LACQ	2026-04-08	0	reverse stock split
130	restructuring	0001467154-20-000156	NOVN	2020-11-04	1	Delisting
131	restructuring	0001104659-25-051326	OPTN	2025-05-21	1	Delisting
132	restructuring	0001493152-23-039584	IBO	2023-11-06	0	dissolution
133	restructuring	0001999371-25-007625	TNXP	2025-06-11	0	reverse stock split
134	restructuring	0001372514-23-000107	KPRX	2023-07-20	1	Delisting
135	restructuring	0001664710-25-000057	KROS	2025-06-09	1	strategic alternatives
136	restructuring	0001493152-25-025159	PTIX	2025-11-26	1	Delisting
137	restructuring	0001493152-24-044346	RTTR	2024-11-08	1	reverse stock split
138	restructuring	0001193125-26-430507	TCRT	2026-10-23	1	delisting
139	restructuring	0001683168-20-003619	XBIO	2020-10-30	1	Delisting
140	restructuring	0001157523-20-000871	SER	2020-06-05	1	Delisting
141	restructuring	0001104659-22-062782	ACUR	2022-05-19	0	bankruptcy
142	restructuring	0001104659-26-082926	ESPR	2026-07-13	1	Delisting
143	restructuring	0001493152-24-023471	ORGS	2024-06-11	1	Delisting
144	restructuring	0001193125-26-133247	ITRM	2026-03-31	1	Delisting
145	restructuring	0001595585-23-000029	TCDA	2023-03-24	1	Chapter 11
146	restructuring	0001140361-26-018716	GYRE	2026-05-04	0	dissolution
147	restructuring	0001558370-22-009523	MBIO	2022-05-31	1	Delisting
148	restructuring	0001558370-20-000060	CBIO	2020-01-07	0	bankruptcy
149	restructuring	0001104659-20-065467	TMBR	2020-05-22	1	Reverse Stock Split
150	none	0001558370-24-000019	DWTX	2024-01-03	0	
151	none	0001104659-22-101560	TBPH	2022-09-20	0	
152	none	0001493152-23-027122	PCSA	2023-08-08	0	
153	none	0001558370-22-010449	CAPR	2022-06-29	0	
154	none	0001493152-26-012683	BIAF	2026-03-25	0	
155	none	0001193125-24-200256	IVVD	2024-08-14	0	
156	none	0001104659-21-149134	INVA	2021-12-13	0	
157	none	0001493152-23-046489	BFRG	2023-12-29	0	
158	none	0001104659-26-058332	MTVA	2026-05-11	0	
159	none	0001171843-22-000175	GBT	2022-01-10	0	
160	none	0001564590-20-021242	FATE	2020-05-05	0	
161	none	0001104659-24-132257	MRNS	2024-12-30	0	
162	none	0000950170-21-005140	TORC	2021-12-10	1	
163	none	0001104659-25-106669	TPIV	2025-11-05	0	
164	none	0001104659-24-086114	ANVS	2024-08-06	0	
165	none	0001213900-25-068740	SILO	2025-07-29	0	
166	none	0001193125-26-009829	MREO	2026-01-12	0	
167	none	0001564590-20-024688	VTVT	2020-05-12	1	
168	none	0001104659-25-091066	REPL	2025-09-18	0	
169	none	0001104659-22-099446	RUBY	2022-09-13	1	
170	none	0001558370-22-005322	BPTH	2022-04-12	0	
171	none	0001493152-20-024447	GHSI	2020-12-29	0	
172	none	0001437749-26-021833	VXRT	2026-06-26	0	
173	none	0001193125-25-001809	AGIO	2025-01-06	1	
174	none	0001564590-20-053584	ORTX	2020-11-12	0	
175	none	0001664710-21-000048	KROS	2021-08-02	0	
176	none	0001493152-25-005802	HEB	2025-02-11	0	
177	none	0001104659-23-064192	INVA	2023-05-24	0	
178	none	0001193125-20-031413	ZSAN	2020-02-11	0	
179	none	0001193125-20-199192	MRNA	2020-07-27	0	
180	none	0001453687-24-000055	RNAC	2024-04-09	0	
181	none	0001193125-20-175564	RVMD	2020-06-22	0	
182	none	0001104659-24-025262	ABBV	2024-02-20	0	
183	none	0001193125-26-213239	ARTV	2026-05-08	0	
184	none	0001564590-21-057277	LENZ	2021-11-16	0	
185	none	0001104659-23-104073	EGRX	2023-09-27	0	
186	none	0001193125-20-021690	LACQ	2020-01-31	0	
187	none	0001651308-24-000164	ONC	2024-12-10	1	
188	none	0001493152-26-005453	CNTN	2026-02-06	0	
189	none	0000950170-25-046176	KYTX	2025-03-27	1	
190	none	0001689548-22-000124	PRAX	2022-11-09	0	
191	none	0001628280-20-000355	BLCM	2020-01-15	0	
192	none	0001641172-25-014445	PWUP	2025-06-10	0	
193	none	0000950170-23-000771	NEPT	2023-01-13	1	
194	none	0001493152-24-014616	TELO	2024-04-15	0	
195	none	0001493152-24-004153	BURG	2024-01-29	0	
196	none	0001618835-21-000258	NEOT	2021-12-09	0	
197	none	0001564590-21-011608	DRRX	2021-03-09	0	
198	none	0001437749-21-001863	CATX	2021-02-03	0	
199	none	0001493152-22-034318	NMAD	2022-12-02	0	
```

## 4. Totals

| Class | Correct | Precision |
|---|---|---|
| result | 17 of 25 = 0.68 |
| regulatory | 14 of 25 = 0.56 |
| scheduled | 23 of 25 = 0.92 |
| financing | 25 of 25 = 1.00 |
| partnership | 16 of 25 = 0.64 |
| restructuring | 18 of 25 = 0.72 |

Unhit conditioned filings that carry a real event of an admitted class: 7 of 50.
