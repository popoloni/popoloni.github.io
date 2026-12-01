#!/usr/bin/env python3
"""Regenerate static catalogues and the NDSE2 companion from the current audited atlas.
Python 3.10+, standard library only. No network or new research is performed by this builder.
"""
from __future__ import annotations
import argparse, collections, csv, hashlib, html, io, json, os, re, shutil, unicodedata, zipfile
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from build_ndse2_pages import BookCompanion, book_cover, publication_fields
from practice_links_ui import PracticeLinksUI

SOURCE=Path(__file__).resolve().parent
ROOT=SOURCE.parent
C=json.loads((SOURCE/'site_config.json').read_text(encoding='utf-8'))
PUBLICATIONS=json.loads((ROOT/C['book_publications_json']).read_text(encoding='utf-8')) if C.get('book_publications_json') else {}
PUBLICATIONS_BY_VOLUME={book['volume_id']:book for book in PUBLICATIONS.get('books',[])}
BOOK_SERIES=PUBLICATIONS.get('series') or C.get('book_series',{})
ATLAS_SOURCE=SOURCE/C.get('atlas_source','atlas_v13_current.html')
GRAPH_JSON=C.get('graph_json','data/graph/knowledge_graph_v13.json')
GRAPH_GRAPHML=C.get('graph_graphml','data/graph/knowledge_graph_v13.graphml')
BASE=ATLAS_SOURCE.read_text(encoding='utf-8')
D=json.loads(re.search(r'<script id="graph-data" type="application/json">(.*?)</script>',BASE,re.S).group(1))
BY={n['id']:n for n in D['nodes']}
COLS={c['code']:c for c in C['collections']}
SOURCES=[n for n in D['nodes'] if n.get('collection') in COLS]
CITABLE_RECORDS=[n for n in SOURCES if n.get('collection')!='PAT']
PRACTICES=[n for n in D['nodes'] if n['kind']=='practice_descriptor']
OCCURRENCES=[n for n in D['nodes'] if n['kind']=='practice_occurrence']
FAMILIES=[n for n in D['nodes'] if n['kind']=='practice_family']
BOOKS=[n for n in D['nodes'] if n['kind']=='published_book']
COUNTS=collections.Counter(n.get('collection') for n in SOURCES)
EXTERNAL_COUNT=sum(COUNTS[k] for k in ('W','O','P','F'))
REVIEWED_CHAPTERS=[n for n in SOURCES if n.get('collection')=='R']
REVIEWED_VOLUMES={v for n in REVIEWED_CHAPTERS for v in n['volumes']}
BOOK_REVIEW=C.get('book_revision_json','source/book_chapter_review.json')
EDITION_REVIEW=json.loads((ROOT/BOOK_REVIEW).read_text(encoding='utf-8')) if C.get('book_revision_json') else {}
EDITION_SOURCES={b['volume']:b for b in EDITION_REVIEW.get('books',[])}
DECEMBER_REVIEW_PATH=C.get('december_review_json','')
DECEMBER_REVIEW=json.loads((ROOT/DECEMBER_REVIEW_PATH).read_text(encoding='utf-8')) if DECEMBER_REVIEW_PATH else {}
EDITION_CORRECTION_PATH=C.get('edition_correction_json','')
EDITION_CORRECTION=json.loads((ROOT/EDITION_CORRECTION_PATH).read_text(encoding='utf-8')) if EDITION_CORRECTION_PATH else {}
NODE_ALIASES=EDITION_CORRECTION.get('node_aliases',{})
VOLUME_ALIASES=EDITION_CORRECTION.get('volume_aliases',{})
ARCHIVED_BOOKS={n['attributes']['volume_id']:n for n in D['nodes'] if n['kind']=='archived_book_edition'}
BOOK_VOLUME_IDS={n.get('attributes',{}).get('volume_id') for n in BOOKS}
VOLUMES=[g for g in D['volumes'] if g['id'] in BOOK_VOLUME_IDS]
EARLIER_VOLUME_IDS={v for n in SOURCES if n.get('collection')=='B' for v in n.get('volumes',[])}
EARLIER_VOLUMES=[g for g in D['volumes'] if g['id'] in EARLIER_VOLUME_IDS]
BOOK_METADATA=C.get('book_json','source/ndse2_book.json')
NDSE2=BookCompanion(ROOT/BOOK_METADATA,required='N' in COLS,metadata_link=BOOK_METADATA,
 collection_path='catalogues/'+COLS.get('N',{}).get('slug','ndse2')+'.html',
 publication=PUBLICATIONS_BY_VOLUME.get('V06'),replacement_aliases=NODE_ALIASES)
RELEASE_NOTES=C.get('release_notes','UPDATE_20261018.html')
DECEMBER_RELEASE_NOTES=C.get('december_release_notes','UPDATE_v13_7_20261201.html') if EDITION_CORRECTION else RELEASE_NOTES
RESEARCH_AUDIT=C.get('research_audit','data/updates/source_review_20261018.json')
SOURCE_REVIEW_DATE=DECEMBER_REVIEW.get('review_date',C.get('practitioner_update',{}).get('date',C['graph_snapshot']))
POLIMI_UPDATE=C.get('polimi_update',{})
NAMES={n['id']:n['label'] for n in D['nodes']}
NAMES.update({g['id']:g['label'] for k in ['themes','chapters','topics','volumes'] for g in D[k]})
ADJ=collections.defaultdict(list)
for e in D['edges']:
 s=D['nodes'][e['source']]['id'];t=D['nodes'][e['target']]['id'];ADJ[s].append((t,e,'out'))
 if s!=t:ADJ[t].append((s,e,'in'))
PRACTICE_LINKS=PracticeLinksUI(D,C)
PAGES=[]
def esc(x):return html.escape(str(x if x is not None else ''),quote=True)
def slug(x):
 s=unicodedata.normalize('NFKD',x).encode('ascii','ignore').decode().lower()
 return re.sub(r'[^a-z0-9]+','-',s).strip('-')
def rel(current,target):
 # target is a site-root-relative filename, possibly with query/fragment
 p,sep,f=target.partition('#');p,sepq,q=p.partition('?')
 out=os.path.relpath(p,os.path.dirname(current) or '.').replace(os.sep,'/')
 return out+('?' + q if sepq else '')+('#'+f if sep else '')
def link(current,target,label,cls='',external=False):
 href=target if external else rel(current,target)
 return f'<a href="{esc(href)}"'+(f' class="{esc(cls)}"' if cls else '')+(' target="_blank" rel="noopener noreferrer"' if external else '')+f'>{label}</a>'
def safeurl(u):
 try:return u if urlsplit(u).scheme in ('http','https') and urlsplit(u).netloc else ''
 except:return ''
def atlasurl(**params):return 'swe_knowledge_graph.html'+('?' + urlencode(params) if params else '')
def collection_file(code):return f'catalogues/{COLS[code]["slug"]}.html'
def record_file(n):
 if n.get('collection') in COLS:return collection_file(n['collection'])+'#'+quote(n['id'],safe='')
 if n['kind'] in ('published_book','archived_book_edition','author_volume'):
  g=next((g for g in D['volumes'] if g['id']==n.get('attributes',{}).get('volume_id')),None)
  if g:return groupfile('volumes',g)
 if n['id'].startswith('WORK:') and any(e['relation']=='BOOK_EDITION_OF_WORK' for _,e,_ in ADJ[n['id']]):return 'catalogues/volumes.html#'+quote(n['id'],safe='')
 if n['kind'] in ('book_mission','book_appendix'):
  return groupfile('volumes',{'id':n['attributes']['volume_id']})+'#'+quote(n['id'],safe='')
 if n['kind']=='topic':return groupfile('topics',n)
 if n['kind']=='theme':return groupfile('streams',n)
 if n['kind']=='practice_descriptor':return 'catalogues/practices.html#'+quote(n['id'],safe='')
 if n['kind']=='practice_occurrence':return 'catalogues/occurrences.html#'+quote(n['id'],safe='')
 if n['kind']=='practice_family':return atlasurl(collection='PAT',context='practices',grouping='family',node=n['id'])
 return atlasurl(node=n['id'])
def groupfile(kind,g):
 return 'catalogues/'+kind+'/'+(g['id'].split(':')[-1].lower() if kind=='chapters' else g['id'].lower() if kind=='volumes' else slug(g['label']))+'.html'
def named_group_link(page,gid,kind):
 groups=D[{'streams':'themes','chapters':'chapters','topics':'topics','volumes':'volumes'}[kind]]
 g=next((g for g in groups if g['id']==gid),None)
 return link(page,groupfile(kind,g),esc((f'Chapter {g["n"]}: ' if kind=='chapters' else '')+g['label'])) if g else esc(gid)
def jsjson(obj):return json.dumps(obj,ensure_ascii=False).replace('<','\\u003c').replace('&','\\u0026')
LOGO='<svg viewBox="0 0 28 28" fill="none" aria-hidden="true"><path d="M5 5L23 7L18 23L5 5L4 20L23 7" stroke="currentColor" opacity=".75"/><g fill="currentColor"><circle cx="5" cy="5" r="3"/><circle cx="23" cy="7" r="3"/><circle cx="18" cy="23" r="3"/><circle cx="4" cy="20" r="2.5"/></g></svg>'
BOOK_CSS='''
:root{--r:#2e626e}.book-feature.without-art{display:block}.chapter-connections{margin:18px 0}.chapter-connections li{margin-bottom:.5em}.chapter-connections h3{font-size:1em;margin:14px 0 6px}.chapter-volume{font-size:.9em}.book-listing.edition-cover-card .book-cover img{max-height:180px;margin-bottom:14px}
/* Book artwork and storefront links. Generated by source/build_site.py. */
.book-feature{display:grid;grid-template-columns:minmax(150px,235px) minmax(0,1fr);gap:34px;align-items:center;background:#fff;border:1px solid var(--line);border-radius:12px;padding:30px}
.book-feature-copy{min-width:0}.book-feature h2{font-size:29px;line-height:1.2;max-width:750px}.book-feature .eyebrow{margin-bottom:12px}.book-feature p{font-size:14px;line-height:1.75}.book-feature .book-subtitle{font-size:17px;color:var(--muted)}.book-feature .book-author{font-size:12px;color:var(--muted)}.book-feature .note{font-size:12px}
.book-cover{margin:0;text-align:center;min-width:0}.book-cover-link{display:block;border-radius:4px}.book-cover img{display:block;max-width:100%;width:auto;height:auto;max-height:370px;object-fit:contain;margin:0 auto}.book-cover figcaption{font-size:11px;color:var(--muted);line-height:1.6;margin-top:12px}.book-feature .actions{margin:22px 0 15px}.book-reference-links{display:flex;gap:10px 20px;flex-wrap:wrap;font-size:12px}.series-feature .book-cover img{max-height:250px}.book-feature .book-reference-links+p{margin-top:15px}
.book-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.book-listing{display:flex;flex-direction:column;min-width:0;background:#fff;border:1px solid var(--line);border-radius:9px;padding:23px}.book-listing h3{font-size:19px;line-height:1.4;margin:10px 0}.book-listing h3 a{color:var(--ink);text-decoration:none}.book-listing h3 a:hover{text-decoration:underline}.book-listing p{font-size:13px;line-height:1.7;color:var(--muted)}.book-listing .book-record-count{font-size:12px;margin-top:auto}.book-listing .actions{margin:18px 0 12px}.book-listing .book-reference-links{margin:0}.book-listing .pill{align-self:flex-start}.book-current{display:grid;grid-template-columns:minmax(130px,180px) minmax(0,1fr);gap:26px;align-items:center}.book-current .book-cover img{max-height:270px}.book-listing .book-copy{min-width:0}
#book-volumes,#chapter-guides{scroll-margin-top:24px}.book-section-intro{font-size:14px;color:var(--muted);max-width:850px}
.book-picker{border:1px solid var(--line);background:#fff;border-radius:8px;padding:16px 20px;margin:20px 0}.book-picker>summary{cursor:pointer;font-size:14px;font-weight:600;color:var(--accent)}.book-picker ul{list-style:none;padding:0;margin:15px 0 0}.book-picker li{display:flex;gap:12px 24px;justify-content:space-between;align-items:baseline;padding:12px 0;border-top:1px solid var(--line);font-size:13px}.book-picker .book-purchase-link{flex:none;font-weight:600}.book-picker .pill{margin-right:8px}
@media(max-width:760px){.book-feature{grid-template-columns:170px minmax(0,1fr);gap:23px;padding:24px}.book-feature h2{font-size:25px}.book-feature .book-subtitle{font-size:15px}.book-grid{grid-template-columns:1fr}}
@media(max-width:560px){.book-feature,.book-current{grid-template-columns:1fr;gap:24px;padding:22px}.book-feature .book-cover{max-width:210px;margin:0 auto}.series-feature .book-cover{max-width:245px}.book-current .book-cover{max-width:170px;margin:0 auto}.book-feature h2{font-size:26px}.book-feature .actions,.book-listing .actions{align-items:stretch}.book-feature .actions .button{flex:1 1 190px}.book-reference-links{row-gap:12px}.book-listing{padding:20px}.book-feature .book-cover img{max-height:315px}.book-picker li{flex-direction:column;gap:8px}}
@media print{.book-feature,.book-listing{break-inside:avoid;box-shadow:none}.book-cover img{max-height:240px}.book-reference-links{display:none}}
'''
def page(path,title,body,description='',active='Catalogues',wide=False):
 nav_items=[('Atlas','swe_knowledge_graph.html'),('Catalogues','catalogues/index.html')]
 nav_items.append(('Books','catalogues/volumes.html'))
 if 'N' in COLS:nav_items.append(('NDSE2',collection_file('N')))
 nav_items.extend([('About','about.html'),('Downloads','downloads.html')])
 nav=''.join(link(path,t,esc(l)) if active!=l else f'<a aria-current="page" href="{esc(rel(path,t))}">{esc(l)}</a>' for l,t in nav_items)
 practice_css=('<link rel="stylesheet" href="'+esc(rel(path,'assets/practice-links.css'))+'">') if PRACTICE_LINKS.enabled else ''
 s=f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><meta name="author" content="Enrico Papalini"><meta name="description" content="{esc(description)}"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(description)}"><meta property="og:type" content="website"><title>{esc(title)} · Knowledge Atlas</title><link rel="stylesheet" href="{esc(rel(path,'assets/site.css'))}"><link rel="stylesheet" href="{esc(rel(path,'assets/books.css'))}">{practice_css}<script src="{esc(rel(path,'assets/catalogues.js'))}" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header class="site-head"><div class="nav">{link(path,'index.html',LOGO+'<span><small>AI & Software Engineering</small><strong>Knowledge Atlas</strong></span>','brand')}<nav class="nav-links" aria-label="Main navigation">{nav}</nav></div></header><main id="main" class="wrap {'wide' if wide else ''}">{body}</main><footer class="site-foot"><div class="foot-inner"><p>Independent atlas by Enrico Papalini · Site v{C['site_version']} · Graph snapshot {C['graph_snapshot']}<br>Source collections identify provenance, not evidence quality.</p><p>{link(path,'attribution.html','Credits &amp; evidence boundaries')} · {link(path,RELEASE_NOTES,'What changed')} · {link(path,'verification/report.html','Build checks')}</p></div></footer></body></html>'''
 p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8');PAGES.append(path)
def heading(title,kicker='Static catalogues',description=''):
 return f'<p class="eyebrow">{esc(kicker)}</p><h1>{esc(title)}</h1>'+ (f'<p class="intro">{esc(description)}</p>' if description else '')
def collection_nav(path,code=None):
 return '<nav class="collection-nav" aria-label="Atlas collections">'+''.join(f'<a href="{esc(rel(path,collection_file(c)))}"'+(' aria-current="page"' if c==code else '')+f'>{esc(c)} · {esc(v["short"])}</a>' for c,v in COLS.items())+'</nav>'
def filter_bar(path,count,groups=None,field='streams',group_title='Stream',practice_mode=None):
 opts=''
 if groups:opts=f'<label>{esc(group_title)}<select name="group"><option value="">All</option>'+''.join(f'<option value="{esc(g["id"])}">{esc(g["label"])}</option>' for g in groups)+'</select></label>'
 extra=PRACTICE_LINKS.filter_options(practice_mode) if practice_mode else ''
 return f'<form class="catalogue-toolbar" data-catalogue-filter data-group-field="{esc(field)}"><label class="search-field">Find a record<input type="search" name="q" placeholder="Search ID, title, author, summary or caveat" autocomplete="off"></label>{opts}{extra}<button type="button" data-clear>Clear filters</button></form><noscript><p class="caution">All entries are available below without JavaScript. Use your browser’s Find command to search.</p></noscript><p id="resultCount" class="result-count" role="status" aria-live="polite">{count:,} records shown</p><div id="emptyState" class="empty-state" hidden>No matching records. Clear the search or choose another group.</div>'
def fmt_meta(a,keys):
 vals=[]
 for key,title in keys:
  v=a.get(key)
  if key=='publication_status' and isinstance(v,str):
   v={'peer_reviewed_publication':'Peer-reviewed publication','accepted_manuscript':'Accepted manuscript','preprint':'Preprint','working_paper':'Working paper','research_report':'Research report','magazine_opinion':'Magazine opinion','published_practitioner_article':'Published practitioner article'}.get(v,v.replace('_',' '))
  if v not in (None,'',[],{}):vals.append(f'<dt>{esc(title)}</dt><dd>{esc(v if not isinstance(v,(dict,list)) else json.dumps(v,ensure_ascii=False))}</dd>')
 return '<dl class="metadata">'+''.join(vals)+'</dl>' if vals else ''
def chapter_label(n):
 a=n.get('attributes',{})
 if n.get('collection')=='R':
  return f"{a.get('volume_title') or n['volumes'][0]} · Chapter {a['chapter_number']} · {n['label']}"
 return n['label']

# Outgoing and incoming headings follow the direction and meaning of each link.
BOOK_RELATION_LABELS={
 'BOOK_CHAPTER_TOPIC':('Topics covered','Book chapters covering this topic'),
 'BOOK_COVERS_TOPIC':('Topics across the book','Books covering this topic'),
 'BOOK_CHAPTER_STREAM':('Thematic streams','Book chapters in this stream'),
 'BOOK_RELATED_READING':('Read alongside these chapters','Read alongside these chapters'),
 'BOOK_CHAPTER_PRACTICE':('Related practices','Book chapters on this practice'),
 'BOOK_CITES_CHAPTER':('Chapter references','Referenced from'),
 'BOOK_CITES_VOLUME':('Books cited','Cited in'),
 'BOOK_CHAPTER_COMPANION_READING':('Companion reading','Read alongside these chapters'),
 'BOOK_CHAPTER_PREPARES_MISSION':('Missions this chapter prepares','Chapters that prepare this mission'),
 'BOOK_PREFACE_RELATES_VOLUME':('Books discussed in the preface','Discussed in another book’s preface'),
 'BOOK_EDITION_SUCCESSOR':('Current edition','Earlier edition'),
 'BOOK_EXTENDS_VOLUME':('Earlier volumes this book builds on','Books that build on this volume'),
 'BOOK_EXTENDS_WORK':('Earlier work named in this book','Books that build on this work'),
 'BOOK_EDITION_OF_WORK':('Work shared by these editions','Editions of this work'),
 'HISTORICAL_CHAPTER_COUNTERPART':('Earlier treatment in the self-published edition','Related chapter in the Packt edition'),
}
SOURCE_RELATION_LABELS={
 'SOURCE_RECOMMENDED_FOR_CHAPTER':('Editorial reading for these chapters','Editorial reading suggestions'),
 'SOURCE_COMPARISON':('Editorial source comparisons','Editorial source comparisons'),
 'SOURCE_RECOMMENDS_READING':('Further reading linked by this source','Recommended reading in these sources'),
 'SOURCE_REUSES_REPORTED_CASE':('Case reporting reused from','Reporting reused by'),
 'SOURCE_REUSES_DATASET':('Dataset reused from','Studies reusing this dataset'),
 'SOURCE_SHARED_REPORTING':('Shared reporting','Shared reporting'),
 'SOURCE_EXTENDS_DISCUSSION':('Earlier discussions developed further','Follow-up discussion'),
 'SOURCE_UPDATES_REPORTING':('Earlier reporting updated','Follow-up reporting'),
}
CONNECTION_LABELS={**BOOK_RELATION_LABELS,**SOURCE_RELATION_LABELS}

def book_connections(path,node_id,relations=None):
 groups=collections.defaultdict(list)
 for other_id,edge,direction in ADJ[node_id]:
  relation=edge['relation']
  if relation not in CONNECTION_LABELS or (relations is not None and relation not in relations):continue
  other=BY[other_id]
  attributes=edge.get('attributes',{})
  heading=CONNECTION_LABELS[relation][direction=='in']
  line=link(path,record_file(other),esc(chapter_label(other)))
  reason=attributes.get('rationale') or edge.get('rationale','')
  if reason:line+=' · '+esc(reason)
  loc=attributes.get('source_locator','')
  if loc and loc!=reason:line+='<br><small>'+esc(loc)+'</small>'
  dependency_scope=attributes.get('dependency_scope','')
  if dependency_scope and dependency_scope!=reason:line+='<br><small>Relationship scope: '+esc(dependency_scope)+'</small>'
  groups[heading].append(line)
 if not groups:return ''
 return '<div class="chapter-connections">'+''.join('<h3>'+esc(h)+'</h3><ul>'+''.join('<li>'+v+'</li>' for v in rows)+'</ul>' for h,rows in groups.items())+'</div>'

def volume_supplements(path,volume_id):
 nodes=[n for n in D['nodes'] if n['kind'] in ('book_mission','book_appendix') and n['attributes']['volume_id']==volume_id]
 if not nodes:return ''
 result=''
 for kind,heading in [('book_mission','Missions'),('book_appendix','Appendices')]:
  items=[n for n in nodes if n['kind']==kind]
  if not items:continue
  result+='<section class="section"><h2>'+heading+'</h2>'
  for n in sorted(items,key=lambda n:int(n['attributes'].get('print_page') or 0)):
   result+='<article class="group-item" id="'+esc(n['id'])+'"><h3>'+link(path,record_file(n),esc(n['label']))+'</h3>'
   if n.get('summary'):result+='<p>'+esc(n['summary'])+'</p>'
   if n['attributes'].get('source_locator'):result+='<p class="micro">'+esc(n['attributes']['source_locator'])+'</p>'
   result+=book_connections(path,n['id'])+'</article>'
  result+='</section>'
 return result

def reviewed_book_navigation(path):
 books=[b for b in BOOKS if b['attributes']['volume_id'] in REVIEWED_VOLUMES]
 if not books:return ''
 return '<p>'+ ' · '.join(link(path,record_file(b),esc(b['attributes'].get('title') or b['label'])) for b in books)+'</p>'

def retired_route_anchors(path,prefix):
 """Keep old bookmarks useful without adding retired records to a catalogue."""
 aliases=[(old,target) for old,target in NODE_ALIASES.items() if old.startswith(prefix)]
 if not aliases:return ''
 out='<details class="section retired-routes"><summary>Bookmarks from earlier releases</summary><p>These identifiers were retired when the loop book was replaced by the Packt edition. The links open current reading destinations; they do not assert identical wording or transfer published citations.</p><ul>'
 for old,target in aliases:
  if target not in BY:raise ValueError('Retired route points to an absent node: '+old+' → '+target)
  out+='<li id="'+esc(old)+'">'+esc(old)+' → '+link(path,record_file(BY[target]),esc(chapter_label(BY[target])))+'</li>'
 return out+'</ul></details>'

def build_retired_volume_routes():
 for old,current in VOLUME_ALIASES.items():
  book=next((book for book in BOOKS if book['attributes']['volume_id']==current),None)
  if not book:raise ValueError('Retired volume points to an absent book: '+old+' → '+current)
  path=groupfile('volumes',{'id':old})
  body=heading('This book record has moved','Updated edition','The current loop-engineering book in this Atlas is the Packt edition. Follow the link to its publication details, six chapters, topics and related reading.')
  body+='<p>'+link(path,record_file(book),esc(book['attributes'].get('title') or book['label']),'button primary')+'</p><p>'+link(path,RELEASE_NOTES,'Read the edition correction')+'</p>'
  for old_id,target in NODE_ALIASES.items():
   if old_id.startswith('PUB:') and target==book['id']:
    body+='<span id="'+esc(old_id)+'" aria-hidden="true"></span>'
  page(path,'Current loop-engineering edition',body,'A compatibility route to the current Packt edition; the earlier book is no longer an Atlas record.')

def record(n,path):
 if n['kind']=='practice_descriptor':return practice_record(n,path)
 c=n.get('collection');a=n.get('attributes',{});col=COLS.get(c,{})
 tone=f'var(--{c.lower()})' if c in COLS else 'var(--accent)'
 dat=' '.join(f'data-{key}=\'{esc(json.dumps(n.get(key,[]),ensure_ascii=False))}\'' for key in ['streams','topics','volumes','mapped','actual'])
 dat+=PRACTICE_LINKS.attributes(n)
 # Collection data are displayed as recorded. Never promote an inferred outcome or fill in a missing author.
 byline=n.get('authors') or a.get('authors') or a.get('author') or ''
 date=n.get('year') or a.get('publication_date') or a.get('year') or ''
 info=' · '.join(esc(x) for x in [byline,str(date)] if x)
 updated=a.get('updated_date') or a.get('revision_date')
 if updated and str(updated)!=str(date):
  update_label='Publisher metadata updated' if a.get('updated_date_is_metadata_only') else 'Updated'
  info+=f' · {update_label} {esc(updated)}'
 evidence=a.get('reviewed_evidence_class') or a.get('evidence_class') or ''
 summary=n.get('summary') or a.get('contribution') or a.get('summary') or a.get('required_revision') or a.get('purpose') or ''
 limit=n.get('limitation') or a.get('limitation') or ''
 title=n['label'];anchor=quote(n['id'],safe='')
 pills=f'<span class="pill">{esc(col.get("short",n["kind"].replace("_"," ")))}</span>'
 if n.get('printed'):pills+='<span class="pill">In the published NDSE2 bibliography</span>'
 if a.get('access_status') and not isinstance(a.get('evidence_review'),dict):pills+=f'<span class="pill">{esc(a["access_status"].replace("_"," "))}</span>'
 if c in {'W','O','P','F'} and isinstance(a.get('evidence_review'),dict):
  access_label={'full_public':'Primary text checked','metadata_only':'Abstract / metadata checked','restricted_preview':'Restricted primary preview','bibliography_only':'Bibliography only'}.get(a['evidence_review'].get('access'),'Source review recorded')
  pills+=f'<span class="pill">{esc(access_label)}</span>'
 top=f'<div class="record-top"><span class="code">{esc(n["id"])}</span>{pills}</div><h2><a href="#{anchor}">{esc(title)}</a></h2>'+ (f'<p class="byline">{info}</p>' if info else '')
 if c=='N' and a.get('title_it'):top+=f'<p class="byline" lang="it">{esc(a["title_it"])}</p>'
 if c=='R':
  top+='<p class="chapter-volume">'+named_group_link(path,a['volume_id'],'volumes')+' · Chapter '+esc(a['chapter_number'])+'</p>'
  if a.get('source_locator'):top+='<p class="micro">'+esc(a['source_locator'])+'</p>'
 if summary:top+=f'<p class="summary">{esc(summary)}</p>'
 if n.get('streams'):top+='<div class="tags">'+''.join(named_group_link(path,g,'streams') for g in n['streams'])+'</div>'
 more=''
 if limit:more+=f'<div class="caution"><strong>Evidence boundary</strong>{esc(limit)}</div>'
 if a.get('summary') and a['summary']!=summary:more+=f'<p><strong>Recorded summary.</strong> {esc(a["summary"])}</p>'
 if a.get('main_findings'):more+=f'<p><strong>Reported findings / argument.</strong> {esc(a["main_findings"])}</p>'
 if evidence:more+=f'<p><strong>Source type, as recorded:</strong> {esc(evidence)}</p>'
 if c in {'W','O','P','F'} and isinstance(a.get('evidence_review'),dict):
  ev=a['evidence_review']
  more+='<section class="source-review"><h3>Current source check</h3><p>'+esc(ev.get('scope',''))+'</p>'
  more+=fmt_meta(a,[('publication_status','Publication status'),('publication_venue','Venue'),('publication_source_version','Inspected source version'),('publication_date','Publication date'),('publication_citation_year','Publisher citation year'),('doi','DOI'),('source_review_scope','Review depth'),('correction_note','Correction or qualification'),('historical_evidence_class_note','Earlier classification')])
  if safeurl(ev.get('url','')):more+='<p>'+link(path,ev['url'],'Open the inspected primary source ↗',external=True)+' <span class="micro">Checked '+esc(ev.get('reviewed_on',''))+'</span></p>'
  if a.get('source_review_notes'):more+='<ul class="compact-list">'+''.join('<li>'+esc(x)+'</li>' for x in a['source_review_notes'])+'</ul>'
  if safeurl(a.get('discovery_url','')):more+='<p class="micro">Discovered through '+link(path,a['discovery_url'],'the SEPolimi bulletin' if c=='W' else 'the publisher’s source index',external=True)+'. Topic, chapter and cross-study links are independent editorial mappings.</p>'
  more+='</section>'
 if a.get('manual_use'):more+=f'<p><strong>Editorial use.</strong> {esc(a["manual_use"])}</p>'
 if c=='W':more+='<p class="micro">Author names can be lead-author fields, not complete bylines. Follow the recorded source for the full citation. An index URL is labelled as an index, not silently replaced by an unverified primary-paper link.</p>'
 if c=='B':
  v=a.get('volume_id');more+='<p><strong>Parent volume:</strong> '+(named_group_link(path,v,'volumes') if v else 'Not recorded')+'</p>'
 if c=='N':
  chapter=NDSE2.chapter(n['id'])
  if chapter:
   more+=NDSE2.chapter_content(chapter,path,link,BY,record_file,include_summary=False,include_evidence=False)
   top+='<p>'+link(path,NDSE2.chapter_path(chapter),'Chapter guide and cited sources →','card-link')+'</p>'
 if n['kind']=='practice_descriptor':
  more+=fmt_meta(a,[('required_revision','Recorded revision'),('disposition','Editorial disposition'),('family','Practice family'),('status','Record status')])
  for occ in parsejson(a.get('occurrences','[]')):
   oid='OCC:'+occ
   if oid in BY:more+='<p>Historical occurrence: '+link(path,record_file(BY[oid]),esc(occ)+' — '+esc(BY[oid]['label']))+'</p>'
 more+=fmt_meta(a,[('source_scope','Collection scope'),('publication_status','Publication status'),('source_version_note','Source version'),('source_locator','Inspected passage'),('verification_scope','Inspection scope'),('source_review_scope','Review scope'),('review_scope','Mapping scope'),('access_note','Access note'),('source_path','Original source path'),('source_file','Original source file'),('source_line','Start line'),('source_end_line','End line'),('source_sha256','Original SHA-256'),('provenance','Provenance')])
 if safeurl(a.get('latest_version_url','')):more+='<p>'+link(path,a['latest_version_url'],'Read the expanded source version ↗',external=True)+'</p>'
 if c in COLS and c not in {'N','PAT','R'}:
  actual=n.get('actual',[]);mapped=n.get('mapped',[])
  more+='<div class="mapping"><h3>Cited in published NDSE2 chapters</h3>'+ ('<br>'.join(named_group_link(path,x,'chapters') for x in actual) if actual else '<span class="muted">No literal chapter citation recorded in the published edition.</span>')
  more+='<h3>Editorial chapter mappings</h3>'+ ('<br>'.join(named_group_link(path,x,'chapters') for x in mapped) if mapped else '<span class="muted">None recorded.</span>')+'<p class="micro">Editorial reading suggestions can extend beyond the published citations. Chapter guides show the outline and traceable source references.</p></div>'
 if c!='R' and n.get('topics'):more+='<p><strong>Topics.</strong> '+' · '.join(named_group_link(path,g,'topics') for g in n['topics'])+'</p>'
 source_conn=[(BY[other],e,direction) for other,e,direction in ADJ[n['id']] if e.get('family')!='practice' and e['relation'] not in CONNECTION_LABELS and e['relation']!='BOOK_CHAPTER_OF' and (BY[other].get('collection') in COLS or (n['kind']=='practice_occurrence' and BY[other]['kind']=='practice_descriptor'))]
 if source_conn:
  more+=f'<details><summary>{len(source_conn)} recorded source relationships</summary><ul class="compact-list">'
  for other,e,direction in source_conn:
   more+='<li>'+('→ ' if direction=='out' else '← ')+link(path,record_file(other),esc(other['id'])+' · '+esc(other['label']))+f'<br><span class="micro">{esc(e["relation"])} · edge {esc(e["id"])} · key {esc(e["key"])}</span></li>'
  more+='</ul><p class="micro">These retain the graph’s exact relation labels. A connection is not automatically a causal claim or an independent replication.</p></details>'
 more+='<details><summary>All preserved graph attributes</summary><pre>'+esc(json.dumps(a,ensure_ascii=False,indent=2))+'</pre></details>'
 href=safeurl(n.get('url',''));actions=[]
 if href:
  lab='Open recorded index ↗' if href.startswith('https://www.sepolimi.com/p/se-ai-bibliography') else ('Open recorded book resource ↗' if c=='B' else 'Open recorded source ↗')
  actions.append(link(path,href,lab,external=True))
 args={'node':n['id']}
 if c in COLS:args={'collection':c,**args}
 elif n['kind']=='practice_occurrence':args={'collection':'PAT','context':'practices','grouping':'family',**args}
 actions.append(link(path,atlasurl(**args),'View in atlas →'))
 actions.append(link(path,record_file(n),'Permanent entry link'))
 practice_section=PRACTICE_LINKS.source_section(n,path,link,record_file)
 return f'<article class="record" id="{esc(n["id"])}" data-record {dat} style="--tone:{tone}">{top}{book_connections(path,n["id"])}{practice_section}<details><summary>Evidence, context &amp; provenance</summary>{more}</details><div class="record-links">'+''.join(actions)+'</div></article>'
def parsejson(x):
 try:return json.loads(x) if isinstance(x,str) else x
 except:return []

def practice_family_id(n):
 families=n.get('families',[])
 if families:return families[0]
 family=n.get('attributes',{}).get('family','')
 return family if family.startswith('FAMILY:') else 'FAMILY:'+family if family else ''

def practice_list(title,values,ordered=False):
 if not values:return ''
 tag='ol' if ordered else 'ul'
 return f'<section class="practice-section"><h3>{esc(title)}</h3><{tag}>'+''.join('<li>'+esc(v)+'</li>' for v in values)+f'</{tag}></section>'

def practice_record(n,path):
 """Render operational guidance without turning a descriptor into a cited article."""
 a=n.get('attributes',{});p=a.get('practice',{});family=practice_family_id(n)
 family_node=BY.get(family,{})
 family_name=a.get('family_name') or family_node.get('label') or family
 dat=' '.join(f'data-{key}=\'{esc(json.dumps(n.get(key,[]),ensure_ascii=False))}\'' for key in ['streams','topics','volumes','mapped','actual'])
 dat+=f' data-families=\'{esc(json.dumps([family] if family else []))}\''
 dat+=PRACTICE_LINKS.attributes(n)
 top=f'<div class="record-top"><span class="code">{esc(n["id"])}</span><span class="pill">PAT · Practices</span><span class="pill">English guidance</span></div>'
 top+=f'<h2><a href="#{quote(n["id"],safe="")}">{esc(n["label"])}</a></h2>'
 top+=f'<p class="practice-family"><strong>Family.</strong> '+link(path,'catalogues/practices.html#family-'+family.split(':')[-1],esc(family_name))+'</p>'
 if n.get('summary'):top+=f'<p class="summary">{esc(n["summary"])}</p>'
 detail=''
 if p.get('purpose'):detail+=f'<section class="practice-section"><h3>Purpose</h3><p>{esc(p["purpose"])}</p></section>'
 detail+='<div class="practice-grid">'+practice_list('When to use it',p.get('when_to_use',[]))+practice_list('When to avoid it',p.get('when_not_to_use',[]))+'</div>'
 detail+=practice_list('Before you start',p.get('prerequisites',[]))
 detail+=practice_list('How to apply it',p.get('steps',[]),ordered=True)
 if p.get('example'):
  example=re.sub(r'^Illustrative example:\s*','',p['example'],flags=re.I)
  detail+=f'<section class="practice-example"><h3>Illustrative example</h3><p>{esc(example)}</p></section>'
 detail+='<div class="practice-grid">'+practice_list('What to check',p.get('verification',[]))+practice_list('Expected outputs',p.get('outputs',[]))+'</div>'
 detail+=practice_list('Risks and failure modes',p.get('risks',[]))
 chapters=[r for r in p.get('chapter_references',[]) if r.get('id') in BY]
 if chapters:
  detail+='<section class="practice-section"><h3>Read with the published NDSE2 chapters</h3><ul>'
  for ref in chapters:
   detail+='<li>'+link(path,record_file(BY[ref['id']]),esc(ref.get('title') or BY[ref['id']]['label']))+(' <span class="micro">— '+esc(ref['role'])+'</span>' if ref.get('role') else '')+'</li>'
  detail+='</ul><p class="micro">These are editorial reading guides. A practice descriptor does not represent a literal source citation or an independent study.</p></section>'
 related=[BY[rid] for rid in p.get('related_practices',[]) if rid in BY and BY[rid]['kind']=='practice_descriptor' and rid!=n['id']]
 if related:
  detail+='<section class="practice-section"><h3>Related practices</h3><ul>'+''.join('<li>'+link(path,record_file(other),esc(other['id'])+' · '+esc(other['label']))+'</li>' for other in related)+'</ul><p class="micro">Suggested companion techniques for comparison or combination; these links do not assert validated effectiveness.</p></section>'
 if p.get('editorial_note'):detail+=f'<p class="practice-editorial-note"><strong>Editorial scope.</strong> {esc(p["editorial_note"])}</p>'
 operational='<details class="practice-details"><summary>Apply this practice: steps, example and verification</summary>'+detail+'</details>'
 limit=f'<div class="caution"><strong>Limits and evidence</strong>{esc(n.get("limitation",""))}</div>' if n.get('limitation') else ''
 provenance='<p class="note">The English guide expands the reconciled practice record. The example illustrates a possible application; it is not a reported experiment or an observed result. Historical occurrences trace the idea through the author’s books.</p>'
 provenance+=fmt_meta(a,[('required_revision','Editorial qualification'),('family_name','Practice family'),('practice_scope','Practice scope'),('source_scope','Source scope'),('source_version_note','Source version'),('source_locator','Source locator'),('source_path','Original source path'),('source_file','Original source file'),('source_line','Start line'),('source_end_line','End line'),('source_sha256','Original SHA-256'),('provenance','Provenance')])
 occs=[]
 for raw in parsejson(a.get('occurrences','[]')):
  oid=raw if raw.startswith('OCC:') else 'OCC:'+raw
  if oid in BY:occs.append(BY[oid])
 if occs:
  provenance+='<h3>Historical occurrences</h3><ul class="compact-list">'+''.join('<li>'+link(path,record_file(o),esc(o['id'])+' · '+esc(o['label']))+'</li>' for o in occs)+'</ul>'
 if n.get('streams'):provenance+='<p><strong>Editorial stream mappings.</strong> '+' · '.join(named_group_link(path,g,'streams') for g in n['streams'])+'</p>'
 if n.get('topics'):provenance+='<p><strong>Topics.</strong> '+' · '.join(named_group_link(path,g,'topics') for g in n['topics'])+'</p>'
 if a.get('historical_structural_chapters'):provenance+='<p><strong>Historical catalogue locators.</strong> '+esc(', '.join(a['historical_structural_chapters']))+'<br><span class="micro">Retained structural IDs from the earlier catalogue; these are not literal citations in the current NDSE2 edition.</span></p>'
 provenance+='<details><summary>Complete graph attributes and retained history</summary><pre>'+esc(json.dumps(a,ensure_ascii=False,indent=2))+'</pre></details>'
 graph_link=atlasurl(practice=n['id']) if PRACTICE_LINKS.enabled else atlasurl(collection='PAT',grouping='family',node=n['id'])
 actions=link(path,graph_link,'View practice and sources in atlas →' if PRACTICE_LINKS.enabled else 'View in atlas →')+link(path,record_file(n),'Permanent entry link')
 source_section=PRACTICE_LINKS.practice_section(n,path,link,record_file)
 return f'<article class="record practice-record" id="{esc(n["id"])}" data-record {dat} style="--tone:var(--pat)">{top}{book_connections(path,n["id"])}{source_section}{operational}{limit}<details class="practice-provenance"><summary>Sources, scope and historical provenance</summary>{provenance}</details><div class="record-links">{actions}</div></article>'

def practice_family_overview(path):
 out=f'<details class="practice-family-overview"><summary><h2 id="practice-families-heading">Explore {len(FAMILIES)} practice families</h2></summary><p class="note">Choose a family to focus the catalogue, then open a practice for its procedure, example and checks. All entries remain readable without JavaScript.</p><div class="practice-family-grid">'
 for family in FAMILIES:
  records=[n for n in PRACTICES if practice_family_id(n)==family['id']]
  first=records[0]['id'] if records else ''
  purpose=family.get('summary') or family.get('attributes',{}).get('purpose','')
  out+=f'<article class="practice-family-card" id="family-{esc(family["id"].split(":")[-1])}"><div class="card-top"><span class="code">{esc(family["id"].split(":")[-1])}</span><span class="pill">{len(records)} practices</span></div><h3>{esc(family["label"])}</h3><p>{esc(purpose)}</p>'
  if records:out+=f'<a class="card-link" href="#{quote(first,safe="")}" data-family-filter="{esc(family["id"])}">Explore this family →</a>'
  out+='</article>'
 return out+'</div></details>'

def build_practice_catalogue():
 path='catalogues/practices.html';c=COLS.get('PAT',{})
 title=c.get('title','Software Engineering Practices')
 desc=c.get('description',f'{len(PRACTICES)} English practice guides organized into {len(FAMILIES)} families, with practical steps, examples, checks, limits and traceable origins.')
 body='<div class="crumbs">'+link(path,'index.html','Home')+' / '+link(path,'catalogues/index.html','Catalogues')+' / Practices</div>'
 body+=heading(title,f'PAT collection · {len(PRACTICES)} practices · {len(FAMILIES)} families',desc)+collection_nav(path,'PAT')
 body+='<p class="note">Each practice is an editorial engineering guide. Select a technique that addresses an observed need, adapt it to the available authority and environment, and use its verification criteria to judge the local result. Related techniques and repeated historical occurrences do not establish independent evidence of effectiveness.</p>'
 graph_link=atlasurl(practice='all') if PRACTICE_LINKS.enabled else atlasurl(collection='PAT',grouping='family')
 body+='<div class="actions">'+link(path,graph_link,'Explore practice connections' if PRACTICE_LINKS.enabled else 'Explore the Practices collection','button primary')+link(path,'data/catalogues/practices.json','Complete JSON catalogue','button')+link(path,'data/catalogues/practices.csv','Detailed CSV catalogue','button')+link(path,'catalogues/occurrences.html','Historical occurrences','button')+'</div>'
 body+=PRACTICE_LINKS.coverage_section(path,link)
 body+=practice_family_overview(path)
 body+='<section id="practice-catalogue-records" aria-label="Practice guides">'+filter_bar(path,len(PRACTICES),FAMILIES,'families','Practice family',practice_mode='practice')+'<div class="records">'+''.join(practice_record(n,path) for n in PRACTICES)+'</div></section>'
 page(path,title,body,desc)

def build_practice_map():
 if not PRACTICE_LINKS.enabled:return
 path='catalogues/practice-map.html'
 body='<div class="crumbs">'+link(path,'index.html','Home')+' / '+link(path,'catalogues/practices.html','Practices')+' / Corpus classification</div>'
 body+=heading('Source-to-practice classification','Reviewed reading map','Review decisions cover the W, O, P, F, B, N and R collections. Each classified record has a rationale or an explicit scope decision.')
 body+=PRACTICE_LINKS.coverage_section(path,link)
 body+=filter_bar(path,len(PRACTICE_LINKS.sources),practice_mode='coverage')+PRACTICE_LINKS.coverage_records(path,link,record_file)
 page(path,'Source-to-practice classification',body,'Reviewed source-to-practice relationships and explicit scope decisions for the collections in the practice review.')
def write_dataset(name,records):
 obj={'meta':{'source':ATLAS_SOURCE.name,'snapshot':C['graph_snapshot'],'site_version':C['site_version'],'count':len(records),'note':'Materialized view of the current audited graph; complete node fields retained. Source inspection and publication status are recorded per item. The builder performs no new empirical validation.'},'records':records}
 ids={n['id'] for n in records}
 editorial=[{'source':D['nodes'][e['source']]['id'],'target':D['nodes'][e['target']]['id'],'relation':e['relation'],'family':e.get('family',''),'attributes':e.get('attributes',{})} for e in D['edges'] if e['relation'] in SOURCE_RELATION_LABELS and (D['nodes'][e['source']]['id'] in ids or D['nodes'][e['target']]['id'] in ids)]
 if editorial:obj['editorial_relationships']=editorial
 if any(n.get('collection')=='R' for n in records) or name=='published-books':
  obj['reviewed_book_relationships']=[{'source':D['nodes'][e['source']]['id'],'target':D['nodes'][e['target']]['id'],'relation':e['relation'],'rationale':e.get('attributes',{}).get('rationale',''),'source_locator':e.get('attributes',{}).get('source_locator','')} for e in D['edges'] if (e['relation'] in BOOK_RELATION_LABELS or e['relation'] in ('BOOK_CHAPTER_OF','BOOK_SUPPLEMENT_OF','SOURCE_RECOMMENDED_FOR_CHAPTER')) and (D['nodes'][e['source']]['id'] in ids or D['nodes'][e['target']]['id'] in ids)]
 if PRACTICE_LINKS.enabled:obj['practice_relationships']=PRACTICE_LINKS.export_relationships(records)
 p=ROOT/f'data/catalogues/{name}.json';p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 keys=['id','title','authors_as_recorded','date_as_recorded','collection','kind','summary','limitation','recorded_url','streams','topics','actual_chapter_citations','editorial_chapter_mappings','source_path','source_sha256','title_it','publication_date','updated_date','publication_status','parent_volume']
 practice_keys=['practice_family','practice_family_name','practice_language','purpose','when_to_use','when_not_to_use','prerequisites','steps','example','verification','outputs','risks','related_practices','editorial_note','chapter_references','historical_structural_chapters']
 if any(n['kind']=='practice_descriptor' for n in records):keys+=practice_keys
 if any(n.get('collection')=='R' for n in records):keys+=['chapter_number','source_locator']
 if PRACTICE_LINKS.enabled:keys+=['practice_ids','practice_source_ids','practice_relation_types','practice_review_status']
 with (ROOT/f'data/catalogues/{name}.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
  for n in records:
   a=n.get('attributes',{});row=dict(zip(keys,[n['id'],n['label'],n.get('authors',''),n.get('year',''),n.get('collection',''),n['kind'],n.get('summary',''),n.get('limitation',''),n.get('url',''),'; '.join(n.get('streams',[])),'; '.join(n.get('topics',[])),'; '.join(n.get('actual',[])),'; '.join(n.get('mapped',[])),a.get('source_path',a.get('source_file','')),a.get('source_sha256',''),a.get('title_it',''),a.get('publication_date',''),a.get('updated_date',a.get('revision_date','')),a.get('publication_status',''),a.get('volume_id','')]))
   if n.get('collection')=='R':row.update(chapter_number=a['chapter_number'],source_locator=a.get('source_locator',''))
   if n['kind']=='practice_descriptor':
    practice=a.get('practice',{})
    row.update(practice_family=practice_family_id(n),practice_family_name=a.get('family_name',''),practice_language=practice.get('language',''))
    for key in ['purpose','when_to_use','when_not_to_use','prerequisites','steps','example','verification','outputs','risks','related_practices','editorial_note']:
     value=practice.get(key,'')
     row[key]='\n'.join(f'{i+1}. {v}' for i,v in enumerate(value)) if isinstance(value,list) else value
    row['chapter_references']='\n'.join(' · '.join(str(ref.get(k,'')) for k in ['id','title','role']) for ref in practice.get('chapter_references',[]))
    row['historical_structural_chapters']='; '.join(a.get('historical_structural_chapters',[]))
   if PRACTICE_LINKS.enabled:row.update(PRACTICE_LINKS.csv_fields(n))
   # Protect spreadsheet users against formula interpretation; JSON is byte-faithful semantically.
   for k,v in row.items():
    if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')):row[k]="'"+v
   w.writerow(row)
def collection_card(c,path):
 count=sum(n.get('collection')==c['code'] for n in SOURCES);tone=f'var(--{c["code"].lower()})'
 return f'<article class="collection-card" style="--tone:{tone}"><div class="card-top"><span class="code">{c["code"]} COLLECTION</span><span class="pill">{count} records</span></div><h3>'+link(path,collection_file(c['code']),esc(c['title']))+f'</h3><p>{esc(c["description"])}</p>'+link(path,collection_file(c['code']),'Read catalogue →','card-link')+'</article>'
def profile(path,big=False):
 return f'<section class="profile {"bio-big" if big else ""}"><img src="{esc(rel(path,"assets/enrico-papalini.jpg"))}" width="155" height="157" alt="Author photograph of Enrico Papalini from his published author biography" loading="lazy"><div><p class="eyebrow">About the author</p><h2>Enrico Papalini</h2><p>{esc(C["bio"])}</p><p class="micro">{esc(C["bio_note"])}</p>'+link(path,'about.html','About this project →','card-link')+'</div></section>'
def ack(path):
 current=''
 if DECEMBER_REVIEW:
  additions=collections.Counter(n['collection'] for n in DECEMBER_REVIEW.get('added',[]))
  current='<p><strong>Current source update · '+esc(SOURCE_REVIEW_DATE)+':</strong> '+str(additions['W'])+' SEPolimi-discovered research additions and '+str(additions['P'])+' Pragmatic Engineer additions, with '+str(len(DECEMBER_REVIEW.get('revised',[])))+' existing records updated. '+link(path,DECEMBER_RELEASE_NOTES,'Review the additions, corrections and source-access limits')+'. The W catalogue now contains '+str(COUNTS['W'])+' records and the P catalogue '+str(COUNTS['P'])+'.</p>'
 elif POLIMI_UPDATE:
  current=f'<p><strong>SEPolimi source review · {esc(POLIMI_UPDATE.get("date",C["graph_snapshot"]))}:</strong> {len(POLIMI_UPDATE.get("added_ids",[]))} additions and {len(POLIMI_UPDATE.get("revised_ids",[]))} revised records in that review. The current W catalogue contains {COUNTS["W"]} records. '+link(path,POLIMI_UPDATE.get('release_notes',RELEASE_NOTES),'Read the SEPolimi update and source-check scope')+'. Independent annotations identify the inspected primary material and its access limits.</p>'
 if C.get('practitioner_update'):
  update=C['practitioner_update']
  current+='<p><strong>'+('Earlier practitioner source review' if DECEMBER_REVIEW else 'Practitioner source review')+':</strong> Osmani, The Pragmatic Engineer and Martin Fowler’s website checked through '+esc(update['date'])+'. '+link(path,update.get('release_notes',RELEASE_NOTES),'Read that review’s articles, decisions and access limits')+'.</p>'
 if EDITION_CORRECTION:
  current+='<p><strong>Book editions · Atlas v'+esc(C['site_version'])+':</strong> The Packt volume is the current loop-engineering book. Its six chapters and the twelve chapters of the published ESA book connect to topics, practices and reading across the Atlas. '+link(path,RELEASE_NOTES,'Review the edition correction')+'.</p>'
 if PRACTICE_LINKS.enabled:
  coverage=PRACTICE_LINKS.coverage()
  current+='<p><strong>Practice connections:</strong> '+str(coverage['mapped_source_count'])+' source records have reviewed links to '+str(coverage['linked_practice_count'])+' practices. '+link(path,'catalogues/practices.html','Explore practices and their sources')+' · '+link(path,'catalogues/practice-map.html','Inspect the full classification and scope decisions')+'.</p>'
 return '<aside class="ack"><p><strong>Built on the work of Software Engineering @ PoliMi.</strong> The starting bibliography was curated by <strong>Alfonso Fuggetta, Damian Andrew Tamburri and Alessandro Margara</strong>: 193 works across nine streams in the 8 October 2026 snapshot. The collection, original classification and annotations are their contribution; the independent atlas and editorial extensions are Enrico Papalini’s.</p>'+current+'<p>'+link(path,'https://www.sepolimi.com/p/se-ai-annotated-bibliography','Read the original bibliography ↗',external=True)+' · '+link(path,'attribution.html','Full credits and evidence boundaries')+'</p></aside>'
def grouped_sources(path,records,kind=None):
 by=collections.defaultdict(list)
 for n in records:by[n.get('collection')].append(n)
 text=''
 for c in COLS:
  if not by[c]:continue
  text+=f'<section class="section"><h2>{esc(COLS[c]["title"])} <span class="pill">{len(by[c])}</span></h2><ul class="compact-list">'
  for n in by[c]:text+='<li>'+link(path,record_file(n),f'<span class="mono">{esc(n["id"])}</span> — {esc(n["label"])}')+(f'<br><span class="micro">{esc(n.get("authors",""))} · {esc(n.get("year",""))}</span>' if n.get('authors') else '')+'</li>'
  text+='</ul></section>'
 contextual=[n for n in records if n.get('collection') not in COLS]
 if contextual:
  text+='<section class="section"><h2>Book and contextual references</h2><ul class="compact-list">'
  for n in contextual:text+='<li>'+link(path,record_file(n),esc(n['id'])+' · '+esc(n['label']))+'</li>'
  text+='</ul></section>'
 return text or '<p>No source membership recorded in this view.</p>'
def actual_sources_for_chapter(group):
 chapter=NDSE2.chapter(group['id'])
 if chapter:
  return [BY[sid] for sid in NDSE2.cited_ids(chapter) if sid in BY and BY[sid].get('collection') not in {'N','PAT'}]
 return [n for n in CITABLE_RECORDS if n.get('collection')!='N' and group['id'] in n.get('actual',[])]

def book_attributes(book):
 # Storefront updates never replace titles, ISBNs or chapter/citation metadata.
 attributes=dict(book.get('attributes',{}))
 publication=PUBLICATIONS_BY_VOLUME.get(attributes.get('volume_id'),{})
 if publication.get('node_id') and publication['node_id']!=book['id']:
  raise ValueError(f'Publication overlay node does not match volume: {book["id"]}')
 attributes.update(publication_fields(publication))
 return attributes

def book_actions(path,book,*,include_details=False):
 attributes=book_attributes(book);actions=''
 publisher=safeurl(attributes.get('publisher_url',''))
 if publisher:actions+=link(path,publisher,'View the publisher’s edition ↗','button primary',external=True)
 destination=safeurl(attributes.get('amazon_url',''))
 if destination and destination!=publisher:actions+=link(path,destination,'View this book on Amazon.com ↗','button primary',external=True)
 if include_details:actions+=link(path,record_file(book),'Chapter and source catalogue','button')
 result='<div class="actions">'+actions+'</div>' if actions else ''
 companion=safeurl(attributes.get('companion_url',''))
 if not companion and attributes.get('url_role')=='author_companion':companion=safeurl(book.get('url',''))
 if companion:result+='<div class="book-reference-links">'+link(path,companion,'Open the author’s companion ↗',external=True)+'</div>'
 return result

def series_presentation(path):
 if not BOOK_SERIES:return ''
 result='<section class="section book-feature series-feature">'
 result+=book_cover(path,link,BOOK_SERIES,caption='Series artwork · Non-Deterministic books by Enrico Papalini')
 result+='<div class="book-feature-copy"><p class="eyebrow">Non-Deterministic · Book series</p>'
 result+=f'<h2>{esc(BOOK_SERIES.get("title","The Non-Deterministic series"))}</h2>'
 result+='<p>The Non-Deterministic series covers software engineering, spec-driven development and autonomous coding agents. The book catalogue also includes the separately published Packt volume on loops.</p>'
 result+='<div class="actions">'
 if safeurl(BOOK_SERIES.get('amazon_url','')):
  result+=link(path,BOOK_SERIES['amazon_url'],'View the series on Amazon.com ↗','button primary',external=True)
 result+=link(path,'catalogues/volumes.html#book-volumes','Browse individual books','button')
 result+='</div></div></section>'
 return result

def book_listing(path,book,display,count_text):
 attributes=book_attributes(book);current=attributes.get('volume_id')==NDSE2.volume_id
 reviewed=attributes['volume_id'] in REVIEWED_VOLUMES
 result='<article class="book-listing'+(' book-current' if current else ' edition-cover-card' if reviewed else '')+'">'
 if current or reviewed:result+=book_cover(path,link,attributes)
 result+='<div class="book-copy">' if current else ''
 result+='<span class="pill">'+('Current NDSE2 edition' if current else ('Reviewed chapters' if attributes['volume_id'] in REVIEWED_VOLUMES else 'Earlier volume')+' · '+esc(attributes['volume_id']))+'</span>'
 result+='<h3>'+link(path,record_file(book),esc(attributes.get('title') or display))+'</h3>'
 if attributes.get('subtitle'):result+=f'<p>{esc(attributes["subtitle"])}</p>'
 result+=f'<p class="book-record-count">{esc(count_text)}</p>'
 result+=book_actions(path,book,include_details=True)
 result+=('</div>' if current else '')+'</article>'
 return result

def book_picker(path):
 result='<details class="book-picker"><summary>Find an individual book · '+str(len(BOOKS))+' volumes</summary><ul>'
 for book in sorted(BOOKS,key=lambda n:n.get('attributes',{}).get('volume_id','')):
  attributes=book_attributes(book);volume=attributes.get('volume_id','')
  label=attributes.get('title') or book['label']
  if volume=='V03':label+=' · Enterprise Edition'
  result+='<li><span><span class="pill">'+esc(volume)+'</span>'+link(path,record_file(book),esc(label))+'</span>'
  publisher=safeurl(attributes.get('publisher_url',''))
  if publisher:result+=link(path,publisher,'Publisher’s edition ↗','book-purchase-link',external=True)
  destination=safeurl(attributes.get('amazon_url',''))
  if destination and destination!=publisher:result+=link(path,destination,'View book on Amazon.com ↗','book-purchase-link',external=True)
  result+='</li>'
 return result+'</ul></details>'

def volume_presentation(path,book):
 attributes=book_attributes(book);current=attributes.get('volume_id')==NDSE2.volume_id
 individual_cover=bool(attributes.get('cover_image'))
 reviewed=attributes['volume_id'] in REVIEWED_VOLUMES
 artwork=attributes if individual_cover or reviewed else BOOK_SERIES
 caption=('Non-Deterministic Software Engineering · Second Edition' if current else attributes.get('title','Book cover')) if individual_cover else 'Series artwork · Non-Deterministic books by Enrico Papalini'
 result='<section class="section book-feature'+(' without-art' if not artwork.get('cover_image') else '')+(' ndse2-feature' if current else '')+'">'
 result+=book_cover(path,link,artwork,caption=caption)
 result+='<div class="book-feature-copy"><p class="eyebrow">'+('NDSE2 · Published second edition' if current else esc(attributes['volume_id'])+(' · Book and chapters' if reviewed else ' · Earlier volume'))+'</p>'
 result+=f'<h2>{esc(attributes.get("title") or book["label"])}</h2>'
 if attributes.get('subtitle'):result+=f'<p class="book-subtitle">{esc(attributes["subtitle"])}</p>'
 if attributes.get('author'):result+=f'<p class="book-author">By {esc(attributes["author"])}</p>'
 result+=book_actions(path,book)
 if reviewed:result+='<p>'+link(path,collection_file('R'),'Browse the chapter records and topic mappings →','card-link')+'</p>'
 elif not current:result+='<p class="note">This volume is part of the earlier-book collection. Its chapter and file records remain available below.</p>'
 else:result+='<p>'+link(path,'catalogues/ndse2.html#chapter-guides','Explore the published NDSE2 chapter guides →','card-link')+'</p>'
 result+='</div></section>'
 return result

def build_group_pages():
 for kind,payloadkey,title in [
  ('streams','themes','Thematic streams'),('topics','topics','Editorial topics'),
  ('chapters','chapters','NDSE2 chapter guides and sources'),('volumes','volumes','Published books')]:
  groups=VOLUMES+[g for g in D['volumes'] if g['id'] in ARCHIVED_BOOKS] if kind=='volumes' else D[payloadkey]
  index=f'catalogues/{kind}.html';cards='';current_book_cards='';reviewed_book_cards='';earlier_book_cards=''
  for g in groups:
   path=groupfile(kind,g)
   chapter=NDSE2.chapter(g['id']) if kind=='chapters' else None
   if kind=='chapters':
    actual=actual_sources_for_chapter(g)
    mapped=[n for n in SOURCES if n.get('collection')!='N' and g['id'] in n.get('mapped',[])]
    records=mapped
   elif kind=='volumes':
    records=[n for n in SOURCES if n.get('collection') in {'B','N','R'} and g['id'] in n.get('volumes',[])]
   else:
    records=[n for n in SOURCES if g['id'] in n.get(kind,[])]
   display=(f'Chapter {g["n"]}: ' if kind=='chapters' else '')+(chapter['title'] if chapter else g['label'])
   if kind=='volumes' and g['id']=='V03':
    display='Non-Deterministic Spec-Driven Development — Enterprise / second edition'
   if kind=='chapters':
    count_text=f'{len(actual)} cited atlas references · {len(mapped)} editorial reading mappings'
   elif kind=='volumes':
    count_text=f'{len(records)} chapter or file records'
    if g['id'] in REVIEWED_VOLUMES:count_text=f'{len(records)} reviewed chapters'
    elif g['id']==NDSE2.volume_id:count_text+=' · NDSE2 edition'
   else:
    count_text=f'{len(records)} mapped records'
   book=next((n for n in BOOKS if n.get('attributes',{}).get('volume_id')==g['id']),None) if kind=='volumes' else None
   if book:
    card=book_listing(index,book,display,count_text)
    if g['id']==NDSE2.volume_id:current_book_cards+=card
    elif g['id'] in REVIEWED_VOLUMES:reviewed_book_cards+=card
    else:earlier_book_cards+=card
   cards+='<article class="group-item"><h3>'+link(index,path,esc(display))+'</h3>'
   if chapter and chapter.get('title_it'):
    cards+=f'<p lang="it">{esc(chapter["title_it"])}</p>'
   cards+=f'<p>{esc(count_text)}</p></article>'
   descriptions={
    'streams':'Current source memberships across the atlas. A source can address more than one stream.',
    'topics':'Editorial topic mappings connect related questions across sources and book chapters.',
    'chapters':'A guide to the published second edition, with literal citations separated from wider editorial reading suggestions.',
    'volumes':'Publication details and chapter records. Follow a chapter to explore its topics and related reading.'}
   desc=descriptions[kind]
   b='<div class="crumbs">'+link(path,'catalogues/index.html','Catalogues')+' / '+link(path,index,esc(title))+'</div>'+heading(display,g['id'],desc)
   grouping={'streams':'theme','topics':'topic','chapters':'chapter','volumes':'volume'}[kind]
   codes=','.join(c for c in ('B','N','R') if c in COLS) if kind=='volumes' else ','.join(COLS)
   b+='<div class="actions">'+link(path,atlasurl(collection=codes,grouping=grouping,group=g['id']),'Open this group in the atlas','button primary')
   if chapter:
    b+=link(path,record_file(BY[chapter['id']]),'Chapter catalogue entry','button')
   b+='</div>'
   if kind=='volumes':
    if book:b+=volume_presentation(path,book)
    if g['id'] in ARCHIVED_BOOKS:
     old=ARCHIVED_BOOKS[g['id']]
     b+='<section class="section" id="'+esc(old['id'])+'"><h2>Historical edition</h2><p>The original self-published volume remains available here for existing source records and citations.</p>'+book_connections(path,old['id'])+'</section>'
    elif g['id']=='V05' and 'V05-H' in ARCHIVED_BOOKS:
     b+='<p class="note">'+link(path,record_file(ARCHIVED_BOOKS['V05-H']),'Earlier self-published edition and archived chapter records')+'</p>'
    if g['id']==NDSE2.volume_id and NDSE2.chapters:
     b+=NDSE2.edition_metadata(path,link)
     b+='<p>'+link(path,collection_file('N'),'NDSE2 · published second edition →','card-link')+'</p>'
    else:
     if book:
      b+=fmt_meta(book['attributes'],[('title','Published title'),('subtitle','Subtitle'),('year','Year'),('edition_number','Edition'),('publication_date','First publication'),('production_revision','Production revision'),('production_revision_date','Production revision date'),('isbn','ISBN, as recorded'),('isbn_7x10','ISBN · 7 × 10 print edition'),('publisher','Publisher'),('metadata_source','Publication sources checked'),('metadata_verification','Metadata basis')])
   if kind=='chapters':
    if chapter:
     b+='<section class="section"><h2>Chapter guide</h2>'+NDSE2.chapter_content(chapter,path,link,BY,record_file,include_evidence=False)+'</section>'
    b+='<section class="section"><h2>Cited in the published chapter</h2>'
    b+=f'<p class="note">{len(actual)} linked atlas references from literal citations in the English and Italian editions. General bibliography membership and identifier-index entries are counted separately.</p>'
    b+=grouped_sources(path,actual)+'</section>'
    if chapter:
     b+=NDSE2.citation_evidence(chapter,path,link,BY,record_file)
    b+='<section class="section"><h2>Editorial reading mappings</h2><p class="note">Broader topical suggestions can overlap the cited sources. A mapping does not add a citation to the published edition or establish that a practice is effective.</p>'+grouped_sources(path,mapped)+'</section>'
    if chapter and chapter['id'] in BY:b+=book_connections(path,chapter['id'])
   elif kind in ('topics','streams'):
    if kind=='topics' and BY.get(g['id'],{}).get('summary'):b+='<p class="book-section-intro">'+esc(BY[g['id']]['summary'])+'</p>'
    b+=book_connections(path,g['id'],{'BOOK_CHAPTER_TOPIC','BOOK_COVERS_TOPIC','BOOK_CHAPTER_STREAM'})
    shown={other for other,e,_ in ADJ[g['id']] if e['relation'] in ('BOOK_CHAPTER_TOPIC','BOOK_CHAPTER_STREAM')}
    other_records=[n for n in records if n['id'] not in shown]
    if other_records:b+=grouped_sources(path,other_records)
   elif kind=='volumes' and g['id'] in REVIEWED_VOLUMES:
    evidence=EDITION_SOURCES.get(g['id'],{})
    if evidence:
     b+='<p>'+esc(evidence.get('summary',''))+'</p><p class="note">'+esc(evidence.get('scope',''))+' '+esc(evidence.get('print_locator_note',''))+'</p>'
    b+='<section class="section"><h2>Contents</h2><ol>'
    for n in sorted(records,key=lambda item:int(item['attributes']['chapter_number'])):
     folio=n['attributes'].get('print_page')
     b+='<li>'+link(path,record_file(n),esc(n['label']))+(' · p. '+esc(folio) if folio else '')+'<p>'+esc(n.get('summary',''))+'</p></li>'
    b+='</ol></section>'+volume_supplements(path,g['id'])
   else:b+=grouped_sources(path,records)
   if kind=='volumes' and book:b+=book_connections(path,book['id'])
   page(path,display,b,desc)
  descriptions={
   'streams':f'{len(D["themes"])} streams connect the original SE@PoliMi organization with the atlas’s additional collection mappings.',
   'topics':f'{len(D["topics"])} editorial topics help follow engineering questions through the current graph.',
   'chapters':f'{len(D["chapters"])} chapter guides for the published NDSE2 edition, with English and Italian titles, learning goals, outlines and traceable references.',
   'volumes':f'{len(VOLUMES)} books with publication details, chapter records and links to related topics.'}
  desc=descriptions[kind]
  body=heading(title,'Browse by group',desc)
  if kind=='volumes':
   body+='<section class="section" id="book-volumes"><h2>Books with reviewed chapters</h2><div class="book-grid">'+reviewed_book_cards+'</div></section>'
   body+='<section class="section"><h2>Non-Deterministic Software Engineering, second edition</h2>'+current_book_cards+'</section>'
   body+='<section class="section"><h2>Earlier books</h2><div class="book-grid">'+earlier_book_cards+'</div></section>'+series_presentation(index)
   for vid,old in ARCHIVED_BOOKS.items():body+='<p>'+link(index,record_file(old),'Historical edition · '+esc(old['label']))+'</p>'
   for work in D['nodes']:
    if not work['id'].startswith('WORK:') or not any(e['relation']=='BOOK_EDITION_OF_WORK' for _,e,_ in ADJ[work['id']]):continue
    body+='<section class="section" id="'+esc(work['id'])+'"><h2>'+esc(work['label'])+'</h2><p>'+esc(work.get('summary') or 'This work-level entry is used when a source names a book without identifying its edition.')+'</p>'+book_connections(index,work['id'])+'</section>'
  elif kind=='chapters':
   body+='<p>'+link(index,collection_file('R'),'Chapter guides for the Packt and ESA books →')+'</p>' if REVIEWED_CHAPTERS else ''
   body+='<div class="group-columns">'+cards+'</div>'
  else:body+='<div class="group-columns">'+cards+'</div>'
  page(index,title,body,desc)

def build_landing_pages():
 path='index.html'
 hero='<section class="hero"><div>'+heading(C['title'],'A navigable evidence collection','Explore the research, practitioner writing and engineering ideas behind AI-assisted software development. Follow connections to their sources and read the limits of each claim.')
 hero+='<div class="actions">'+link(path,'swe_knowledge_graph.html','Open the interactive atlas →','button primary')+link(path,'catalogues/index.html','Browse the catalogues','button')
 if 'N' in COLS:
  hero+=link(path,collection_file('N'),'NDSE2 · published second edition','button')
 if 'R' in COLS:hero+=link(path,collection_file('R'),'Packt and ESA chapters','button')
 hero+=f'</div><p class="micro">Starts with the current {COUNTS["W"]}-record PoliMi research collection. Select the other collections to expand the view.</p></div>'
 hero+='<figure class="hero-visual">'+link(path,'swe_knowledge_graph.html',f'<img src="{esc(rel(path,"assets/atlas-preview.webp"))}" width="1280" height="800" alt="Knowledge Atlas with its original PoliMi starting collection">')+'<figcaption>Preview of the original collection. Open the atlas to explore the current source records.</figcaption></figure></section>'
 counts='<div class="count-strip">'+''.join(f'<div><b>{n:,}</b><span>{esc(label)}</span></div>' for n,label in [
  (EXTERNAL_COUNT,'External source records'),(COUNTS['B'],'Historical book records'),(COUNTS['N']+COUNTS['R'],'Published chapter guides'),(len(PRACTICES),'Practice guides')])+'</div>'
 paths=[
  ('streams',f'{len(D["themes"])} thematic streams','The original research organization, with additional source mappings.'),
  ('topics',f'{len(D["topics"])} editorial topics','Follow an engineering question across source collections.'),
  ('volumes',f'{len(VOLUMES)} published books','Browse publications and follow the table of contents into each book.'),
  ('chapters',f'{len(D["chapters"])} NDSE2 chapter guides','Read chapter outlines and separate printed citations from suggested reading.')]
 grids='<div class="path-grid">'+''.join('<article class="path-card"><h3>'+link(path,f'catalogues/{name}.html',esc(title))+'</h3><p>'+esc(desc)+'</p></article>' for name,title,desc in paths)+'</div>'
 body=hero+counts+NDSE2.introduction(path,link,heading=True)+ack(path)
 body+='<section class="section"><div class="section-head"><h2>Browse the Atlas collections</h2>'+link(path,'catalogues/index.html','All catalogues →')+'</div><div class="card-grid">'+''.join(collection_card(c,path) for c in C['collections'])+'</div></section>'
 body+='<section class="section"><h2>Follow another route</h2>'+grids+'</section>'+profile(path)
 page(path,C['title'],body,f'Explore {len(COLS)} Atlas collections, English practice guides, an interactive graph and the published NDSE2 chapter guides.',active='')
 page('knowledge-atlas.html',C['title'],body,'Project landing page, also suitable when preserving a separate existing homepage.',active='')
 path='catalogues/index.html'
 extra=paths+[
  ('occurrences','Historical occurrences',f'{len(OCCURRENCES)} occurrences in earlier books, preserving conceptual genealogy.')]
 body=heading('Atlas catalogues',f'{len(COLS)} collections · one knowledge map','Read the source records, published chapters and English practice guides. All entries are present in static HTML, with search, filters, data downloads and permanent links.')+ack(path)
 body+='<div class="card-grid">'+''.join(collection_card(c,path) for c in C['collections'])+'</div>'
 body+='<section class="section"><h2>Additional catalogue views</h2><div class="path-grid">'+''.join('<article class="path-card"><h3>'+link(path,f'catalogues/{name}.html',esc(title))+'</h3><p>'+esc(desc)+'</p></article>' for name,title,desc in extra)+'</div></section>'
 page(path,'Atlas catalogues',body,'Static source catalogues, published book chapters, English practice guides and evidence provenance.')

def build_about_page():
 path='about.html'
 labels=', '.join(COLS)
 body=heading('About this project','Independent work by Enrico Papalini','A companion for asking better questions about AI and software engineering, built around source provenance.')+profile(path,True)
 body+=f"""<div class="prose"><h2>Why an atlas?</h2><p>The project connects research records, practitioner publications and the engineering questions explored in the author’s books, including the <em>Non-Deterministic</em> series and Packt’s volume on loop engineering. The interactive atlas exposes relationships; the catalogues make each record accessible as an ordinary web page.</p><h2>What the labels mean</h2><p>{esc(labels)} identify collections and their provenance. Papers, interviews, conceptual essays, book chapters and small experiments retain their distinct source types. Records show access restrictions, caveats and the scope of source inspection.</p><h2>The published second edition</h2><p>NDSE2 is represented by {COUNTS['N']} chapter records. Guides include English and Italian titles, learning goals, outlines and source references. {esc(NDSE2.publication_note())} Publication details are shown only when supplied in the edition metadata.</p><p>"""
 body+=link(path,'catalogues/ndse2.html','NDSE2 · published second edition →')+'</p>'
 body+='<h2>Biography and photograph</h2><p>The biography and author photograph come from author-supplied publication materials. The original source and page locators are retained in the provenance record. The photograph was extracted, resized and saved locally for this project.</p><p>'+link(path,'source/author_provenance.json','Photo and biography provenance')+'</p><p>Connect through '+link(path,'https://github.com/popoloni','GitHub',external=True)+' or explore the '+link(path,'https://www.amazon.com/dp/B0GHCXPBRM','Non-Deterministic series',external=True)+'.</p></div>'+ack(path)
 page(path,'About Enrico Papalini and the project',body,'Author biography and the purpose of the independent Knowledge Atlas.',active='About')

def build_attribution():
 path='attribution.html'
 f_printed=sum(bool(n.get('printed')) for n in SOURCES if n.get('collection')=='F')
 body=heading('Credits & provenance','Attribution is part of the model','The starting bibliography, source authors, editorial additions and evidence boundaries.')
 body+=f"""<div class="prose"><h2>The starting collection: Software Engineering @ PoliMi</h2><p><em>The SE &amp; AI Annotated Bibliography</em> was curated by <strong>Alfonso Fuggetta, Damian Andrew Tamburri and Alessandro Margara</strong>, Software Engineering @ PoliMi. The retained original snapshot contains 193 works, dated 8 October 2026 and published on 9 October. Credit for the original collection, classification and annotations belongs to the curators.</p><p><a href="https://www.sepolimi.com/p/se-ai-annotated-bibliography" target="_blank" rel="noopener noreferrer">Original annotated bibliography ↗</a></p><h2>Independent editorial additions</h2><p>Enrico Papalini developed the graph, interface, independent summaries, cross-source comparisons, practice genealogy and book mappings with AI assistance. These are separate from the curators’ original work. No endorsement by Polimi, the source authors or their institutions is implied.</p><h2>Practitioner collections</h2><p>The Osmani collection credits Addy Osmani. The Pragmatic Engineer collection preserves named authors, interview participants and guest contributors. Publisher affiliation is not a substitute for an article byline.</p><p>The Fowler website collection contains {COUNTS['F']} records. It preserves the original <a href="https://martinfowler.com/articles/exploring-gen-ai.html" target="_blank" rel="noopener noreferrer">Exploring Generative AI</a> series and explicitly labels the retained adjacent website articles. Individual bylines remain attached to each article; Birgitta Böckeler’s contribution as writer and editor is acknowledged. Hosting on martinfowler.com does not establish Martin Fowler authorship or Thoughtworks endorsement.</p><h2>Books and published citations</h2><p>The {COUNTS['B']} B records describe chapters and informative files in {len(EARLIER_VOLUMES)} historical book editions. The {COUNTS['R']} R records identify chapters of the Packt and ESA books. The {COUNTS['N']} N records describe the published second edition of <em>Non-Deterministic Software Engineering</em>. Its guides trace literal citations in the English and Italian chapter sources separately from general bibliography membership and the identifier index. {f_printed} Fowler records occur in the published bibliography; newly suggested reading is labelled according to its actual status.</p><p>The {len(PRACTICES)} practice descriptors and {len(OCCURRENCES)} historical occurrences record conceptual genealogy. Repeated discussion of an idea is not independent empirical support.</p><h2>Evidence and access boundaries</h2><p>This release combines the retained historical graph with the documented {esc(SOURCE_REVIEW_DATE)} source refresh and the published-book citation extraction. Inspection scope and access limitations are recorded per source. The builder reproduces those audited records; it does not execute studies, replicate statistical analyses or perform a production pilot. W records can contain lead-author-only metadata; consult the original publication for full bibliographic details.</p><p>The current graph contains {len(D['nodes']):,} nodes, {len(D['edges']):,} keyed relationships and {len(D['relations']):,} relation types. The original PoliMi starting collection remains available. Retired book identifiers have explicit replacement routes documented in the current edition review. Literal source citations, source-published links and editorial mappings have distinct meanings.</p><p>"""
 body+=link(path,RESEARCH_AUDIT,'Read the source-review audit')+' · '+link(path,RELEASE_NOTES,'Read the update notes')+'</p>'
 body+='<h2>Rights and redistribution</h2><p>The inherited attribution record notes the SE@PoliMi publication’s stated CC BY-NC-ND 4.0 terms unless otherwise noted. Third-party works retain their own terms. This package contains metadata, concise paraphrases, chapter guides and provenance records. It grants no new rights to full articles, subscriber material, figures or datasets.</p><p>No blanket licence is assigned to every source in the atlas. The author photograph is supplied for this project. Complete third-party articles and complete book manuscripts are not distributed in the website package.</p></div>'
 page(path,'Credits, provenance and evidence boundaries',body,'Credits to the original curators and source authors, with evidence and access boundaries.')
 text=f"""# Attribution and provenance

The starting collection is **The SE & AI Annotated Bibliography**, curated by **Alfonso Fuggetta, Damian Andrew Tamburri and Alessandro Margara**, **Software Engineering @ PoliMi**: https://www.sepolimi.com/p/se-ai-annotated-bibliography. Its original snapshot contains 193 works (8 October 2026; published 9 October).

The original collection, classification and annotations belong to the curators. The atlas, interface, independent summaries, additional collections, editorial mappings and book genealogy are Enrico Papalini’s independent work with AI assistance. No institutional endorsement is implied.

Addy Osmani and all credited contributors to The Pragmatic Engineer retain their individual authorship. The Fowler website collection preserves article bylines and Birgitta Böckeler’s editorial contribution to [Exploring Generative AI](https://martinfowler.com/articles/exploring-gen-ai.html). Adjacent website articles added in this refresh are explicitly labelled.

The current release combines the historical graph with the documented {SOURCE_REVIEW_DATE} source refresh and published NDSE2 citation extraction. Source inspection does not amount to causal validation or independent replication. The {COUNTS['N']} N records are published-book chapter guides, not independent research studies. The {COUNTS['B']} B records preserve earlier-book genealogy.

The inherited rights notice records SE@PoliMi’s stated CC BY-NC-ND 4.0 terms unless otherwise noted. No blanket licence for third-party content is granted. Full external manuscripts, subscriber article bodies and complete book texts are not bundled. See [the full notice](attribution.html), [source-review audit]({RESEARCH_AUDIT}) and [update notes]({RELEASE_NOTES}).
"""
 (ROOT/'ATTRIBUTION.md').write_text(text,encoding='utf-8')

def build_downloads():
 path='downloads.html';rows=''
 datasets=[(COLS[c]['slug'],COLS[c]['title']) for c in COLS]+[
  ('all-sources',f'All {len(CITABLE_RECORDS)} source and chapter records'),
  ('occurrences',f'{len(OCCURRENCES)} practice occurrences'),
  ('practice-families',f'{len(FAMILIES)} practice families'),
  ('published-books',f'{len(BOOKS)} published book records')]
 for name,title in datasets:
  rows+='<tr><th scope="row">'+esc(title)+'</th><td>'+link(path,f'data/catalogues/{name}.json','JSON')+'</td><td>'+link(path,f'data/catalogues/{name}.csv','CSV')+'</td></tr>'
 body=heading('Download the data','Static files · no API required','Current catalogues and graph exports represent the same audited release. JSON retains complete records; CSV provides a compact tabular view.')
 body+='<div class="table-wrap"><table><caption>Current catalogue exports</caption><thead><tr><th scope="col">Catalogue</th><th scope="col">Complete records</th><th scope="col">Tabular export</th></tr></thead><tbody>'+rows+'</tbody></table></div>'
 body+='<section class="section"><h2>The current complete graph</h2><div class="actions">'+link(path,GRAPH_GRAPHML,'Current GraphML','button')+link(path,GRAPH_JSON,'Current graph JSON','button')+link(path,'data/catalogue-data.zip','All current catalogue data (ZIP)','button primary')+'</div>'
 body+=f'<p class="note">Graph v{esc(C["graph_version"])} · {esc(C["graph_snapshot"])} · {len(D["nodes"]):,} nodes · {len(D["edges"]):,} keyed relationships · {len(D["relations"]):,} relation types.</p></section>'
 if PRACTICE_LINKS.enabled:
  body+='<section class="section"><h2>Reviewed source-to-practice relationships</h2><p>These exports retain every relationship rationale, primary reading classification and explicit scope decision. They are an editorial reading layer, not new manuscript citations or independent evidence of practice effectiveness.</p><div class="actions">'+link(path,'data/practice_links.json','Relationship data and rationales','button')+link(path,'data/practice_coverage.json','Coverage and scope decisions','button')+link(path,'catalogues/practice-map.html','Read the complete classification','button primary')+'</div></section>'
 if REVIEWED_CHAPTERS:
  body+='<section class="section"><h2>Books, chapters and topics</h2>'+reviewed_book_navigation(path)+'<p>'+link(path,BOOK_REVIEW,'Edition sources, chapter locators and editorial mappings')+' · '+link(path,collection_file('R'),'Browse the chapter catalogue')+'</p></section>'
 body+='<section class="section"><h2>Published NDSE2 evidence and this update</h2><ul class="compact-list">'
 for target,label in [(BOOK_METADATA,'Edition metadata, chapter structure and citation provenance'),(RESEARCH_AUDIT,'Source-review audit'),(RELEASE_NOTES,'What changed in this release')]:
  body+='<li>'+link(path,target,label)+'</li>'
 for suffix,label in [('json','NDSE2 sections and references (JSON)'),('csv','NDSE2 sections and references (CSV)')]:
  target=f'data/catalogues/ndse2-sections.{suffix}'
  if (ROOT/target).exists():body+='<li>'+link(path,target,label)+'</li>'
 body+='</ul></section>'
 body+='<section class="section"><h2>Historical graph and catalogue files</h2><p class="note">These files retain their original version names and wording. Use the current graph above for the refreshed atlas. Relative links inside historical Markdown can refer to the original book archive.</p><ul class="compact-list">'
 for historical in sorted((ROOT/'data/graph').glob('knowledge_graph_*')):
  target=historical.relative_to(ROOT).as_posix()
  if historical.is_file() and historical.suffix in ('.json','.graphml') and target not in (GRAPH_JSON,GRAPH_GRAPHML):
   body+='<li>'+link(path,target,'Historical '+esc(historical.name))+'</li>'
 for item in sorted((ROOT/'data/originals').glob('*')):
  if item.is_file():body+='<li>'+link(path,item.relative_to(ROOT).as_posix(),esc(item.name))+f' <span class="micro">({item.stat().st_size/1024:.0f} KB)</span></li>'
 body+='</ul></section><section class="section"><h2>Project files</h2><ul class="compact-list">'
 for target,label in [
  ('README.md','Project README'),('DEPLOYMENT.md','Deployment instructions'),('ATTRIBUTION.md','Attribution'),
  ('source/build_site.py','Catalogue builder'),('source/build_ndse2_pages.py','NDSE2 companion renderer'),
  ('source/book_publications.json','Book publication links and cover registry'),
  ('source/PUBLICATION_UPDATES.md','Historical book links and artwork update guide'),
  ('source/update_publications.py','Historical six-volume publication adapter'),
  ('source/site_config.json','Project configuration'),('source/author_provenance.json','Photo and biography provenance'),
  ('verification/report.html','Website validation report'),('SHA256SUMS.txt','Package integrity manifest')]:
  body+='<li>'+link(path,target,label)+'</li>'
 body+='</ul></section>'
 page(path,'Downloads',body,'Current graph exports, static catalogues, published-book evidence, historical files and build sources.',active='Downloads')

def write_readme_and_deployment():
 rows='\n'.join(f'| {c["code"]} | [{c["title"]}]({collection_file(c["code"])}) | {COUNTS[c["code"]]} |' for c in C['collections'])
 current_migration=''
 edition_note='Older self-published loop records remain in the historical catalogue for existing citations.'
 stability_note='Source IDs and established links remain stable.'
 if EDITION_CORRECTION:
  edition_note=f"The Packt publication is the sole current loop-engineering edition. Retired identifiers resolve through explicit replacement routes; the old edition is absent from current records and graph exports. The [edition correction review]({EDITION_CORRECTION_PATH}) records the removal, replacement mappings and ESA verification."
  stability_note='Retained source IDs remain stable. Retired edition identifiers have explicit replacement routes.'
  current_migration=f"""## Rebuild Atlas v{C['site_version']}

[AGGIORNARE_v13_7_1.md](AGGIORNARE_v13_7_1.md) explains how to apply the complete package or the cumulative delta from **v13.6**. Both include the December source update and this edition correction.

Run the reviewed migrations from the complete package root against a clean copy of the pinned v13.6 baseline:

```sh
python -B source/automation/update_december.py --baseline /path/to/clean-v13.6 --destination .
python -B source/automation/update_edition_1371.py --destination .
python -B source/build_site.py
python -B source/check_1371_navigation.py --baseline /path/to/clean-v13.6 --report verification/edition_1371_navigation.json
```

The December migration materializes the reviewed research and practitioner additions. The edition correction then removes the superseded loop edition, redirects retired reading routes to the reviewed Packt destinations and verifies ESA's published-book record. Historical citations are not relabelled as literal Packt citations. Python Playwright and Chromium are required for browser checks; `--browser /path/to/chromium` selects an explicit executable.

Review [the current verification record](verification/edition_1371_release.json) and [the edition decisions]({EDITION_CORRECTION_PATH}) before publication. Frozen reports for earlier releases describe those releases only.

"""
 elif DECEMBER_REVIEW:
  current_migration=f"""## Rebuild this December release

This v{C['site_version']} package is built by the named December migration in [DECEMBER_UPDATE.md](source/automation/DECEMBER_UPDATE.md). [AGGIORNARE_v13_7.md](AGGIORNARE_v13_7.md) explains how to apply the complete package or the delta to the published repository.

To replay the reviewed changes, run from the complete package root with a clean copy of the pinned v13.6 baseline:

```sh
python -B source/automation/update_december.py --baseline /path/to/clean-v13.6 --destination .
python -B source/build_site.py
python -B source/check_december_navigation.py --baseline /path/to/clean-v13.6 --report verification/december_navigation.json
```

The migration uses the frozen December review inputs and preserves the existing book editions and literal citations. Its navigation checks use Python Playwright and Chromium; `--browser /path/to/chromium` selects an explicit executable. Review the current [verification record](verification/december_release.json) and migration guide before packaging or publishing.

"""
 readme=f"""# {C['title']}

An independent, source-traceable map of research and practitioner writing about AI-assisted software development, by **Enrico Papalini**. The graph and static catalogues connect publications, topics, engineering practices and book chapters while retaining their evidence limits.

**[Open the published atlas]({C['canonical_atlas']})** · **[Local atlas](swe_knowledge_graph.html)** · **[Catalogues](catalogues/index.html)** · **[NDSE2 · published second edition](catalogues/ndse2.html)** · **[Downloads](downloads.html)** · **[Update notes]({RELEASE_NOTES})**

## The starting collection

The foundation is **[The SE & AI Annotated Bibliography](https://www.sepolimi.com/p/se-ai-annotated-bibliography)**, curated by **Alfonso Fuggetta, Damian Andrew Tamburri and Alessandro Margara**, **Software Engineering @ PoliMi**. Its original 8 October 2026 snapshot contains 193 works. The original classification and annotations are the curators’ contribution. This independent atlas and its editorial extensions do not imply institutional endorsement.

The atlas opens with the current **{COUNTS['W']}-record PoliMi collection**. Additional collections, context and relationship controls are available through the interface. {stability_note} The [current release notes]({RELEASE_NOTES}) identify additions, corrections, publication status, and the depth of primary-source checks.

## Current catalogues

| ID | Collection | Records |
|---|---|---:|
{rows}

Also browse **[{len(D['themes'])} streams](catalogues/streams.html)**, **[{len(D['topics'])} topics](catalogues/topics.html)**, **[{len(VOLUMES)} published books](catalogues/volumes.html)**, **[{len(D['chapters'])} NDSE2 chapter guides](catalogues/chapters.html)**, **[{len(PRACTICES)} practice descriptors](catalogues/practices.html)** and **[{len(OCCURRENCES)} historical occurrences](catalogues/occurrences.html)**. Static entries work without JavaScript; optional filters improve navigation.

## Published NDSE2 second edition

{NDSE2.publication_note()} ISBN and first-publication date are displayed only if supplied in the edition metadata.

The **{COUNTS['N']} chapter records** contain concise English summaries, Italian titles, learning goals, outlines and source links. Literal citations from the English and Italian chapter files are distinguished from bibliography membership, the identifier index and broader editorial reading mappings. The full manuscripts are not included in the website.

[Read the chapter guides](catalogues/ndse2.html) · [Edition and extraction provenance]({BOOK_METADATA}) · [Source-review audit]({RESEARCH_AUDIT})

## Reviewed book chapters

[Browse the {COUNTS['R']} Packt and ESA chapter records]({collection_file('R') if 'R' in COLS else 'catalogues/volumes.html'}). Each record identifies its parent volume and topics. Related-reading links explain the connection between chapters. The [edition review]({BOOK_REVIEW}) records the sources used. {edition_note}

## Book editions and destinations

The [publication registry](source/book_publications.json) keeps series and individual-book destinations together with the paths, descriptions and original dimensions of the supplied artwork in `assets/books/`. This presentation overlay is retained during future article and manuscript rebuilds; bibliographic titles, ISBNs and chapter citations remain in their own source metadata.

To render the current edition records and artwork, run from the site root:

```sh
python source/build_site.py
```

The renderer uses the current graph and publication registry. The [publication update guide](source/PUBLICATION_UPDATES.md) documents the historical six-volume adapter for the earlier snapshot.

## Authorship and evidence

The Fowler collection credits each article’s actual author and acknowledges **Birgitta Böckeler** as contributor and editor of [Exploring Generative AI](https://martinfowler.com/articles/exploring-gen-ai.html). Its adjacent website additions are labelled separately. The Pragmatic Engineer catalogue preserves guest and interview roles. Collection membership does not establish peer review, causal support or independent replication.

## About Enrico Papalini

<img src="assets/enrico-papalini.jpg" alt="Enrico Papalini — author photograph" width="140">

{C['bio']}

Photo and biography are adapted from author-supplied publication materials, with the original source retained in [Photo provenance](source/author_provenance.json). [About the project](about.html) · [GitHub](https://github.com/popoloni). This project expresses the author’s views, not those of his employers or cited institutions.

## Publish or update the static site

Copy the package contents to the configured Pages publishing folder, preserving relative paths and `.nojekyll`. The homepage is `index.html`; the interactive atlas remains `swe_knowledge_graph.html`. A `knowledge-atlas.html` entrypoint is also supplied. A delta package contains only files to add or overwrite and is applied to the existing site using the same relative paths.

No server application, API key, framework or CDN is required. See [DEPLOYMENT.md](DEPLOYMENT.md) for local preview and the complete update procedure.

{current_migration}## {'Routine future updates' if DECEMBER_REVIEW else 'Repeat the update'}

Use `python source/automation/atlas_cli.py` with the sequence **prepare → discover → build → check → package** for routine O/P/F source updates. `prepare` requires the exact full ZIP confirmed as the currently published site and freezes its SHA-256. Complete the generated `review.json` after checking discovered source candidates, then build from those reviewed inputs. Book metadata remains unchanged unless a reviewed manuscript revision is supplied explicitly.

For a SEPolimi W-collection update, use the explicit reviewed migration described in [POLIMI_UPDATE.txt](source/automation/POLIMI_UPDATE.txt). It preserves the original W IDs and historical keyed edges while adding reviewed records and current classifications; routine O/P/F discovery does not update W records.

Source-to-practice classifications use the separate edge-only review in [PRACTICE_LINKS_UPDATE.txt](source/automation/PRACTICE_LINKS_UPDATE.txt). Its retained-annotation evidence, rationale and review disposition are explicit for every source. [Explore the classification](catalogues/practice-map.html) or [download the relationships](data/practice_links.json). The relationships do not modify source text, practice guidance or manuscript citations.

`check` performs independent structural verification, real-browser checks and repeatable rebuilds. `package` creates the full archive and a delta containing only file additions or overwrites, and proves that baseline plus delta equals the full package. Neither command publishes to GitHub. [Commands, dependencies and book-update steps](DEPLOYMENT.md).

**Graph v{C['graph_version']} · {C['graph_snapshot']}**. **Website v{C['site_version']} · {C['build_date']}**. The current graph contains **{len(D['nodes']):,} nodes**, **{len(D['edges']):,} keyed relationships** and **{len(D['relations']):,} relation types**. Retained earlier graph exports remain labelled as historical.

[Credits and boundaries](attribution.html) · [Validation report](verification/report.html)
"""
 (ROOT/'README.md').write_text(readme,encoding='utf-8')
 deployment=f"""# Publish or update this static site

## Apply the package

Copy the extracted files to the folder already configured as the GitHub Pages publishing source. Preserve all relative paths and `.nojekyll`. The extracted `index.html` must be directly inside that folder.

For a **full package**, use the complete site tree. For a **delta package**, add or overwrite only the included files at their existing relative paths. Follow the accompanying delta instructions for the baseline and file list.

The homepage is `index.html`; the interactive atlas is `swe_knowledge_graph.html`. If an unrelated homepage must be retained, use `knowledge-atlas.html` as the project entrypoint. Local links work at a user-site root or within a project subdirectory.

## Preview locally

Static catalogue contents remain readable with JavaScript disabled. To preview normal browser navigation, run from the site folder:

```sh
python -m http.server 8000
```

Open `http://localhost:8000/`. External source links still follow the publisher’s access conditions.

{current_migration}## {'Routine future Atlas updates' if DECEMBER_REVIEW else 'Repeat an Atlas update'}

Start from the **exact complete ZIP currently published**, or an archive of an explicit published repository commit whose content has been checked against the live site. Record the repository, full commit SHA, archive hash and comparison evidence before starting. The updater freezes the ZIP hash and file inventory, then works on an isolated copy. A previous delta or an unverified moving-branch snapshot is not an update baseline.

Run these commands from a complete package that contains `source/automation/`. Choose a fresh run directory outside the site and replace the path, date and release placeholders with this update’s values:

```sh
python source/automation/atlas_cli.py prepare --baseline /path/to/published-complete.zip --run /path/to/atlas-update --date YYYY-MM-DD --release NEXT_VERSION
python source/automation/atlas_cli.py discover --run /path/to/atlas-update
```

Discovery collects public publisher metadata and flags candidate additions or revisions. Review `/path/to/atlas-update/review.json`: resolve each candidate, retain actual bylines and original versus revision dates, identify access restrictions, and record source evidence before marking editorial review complete. Orosz blog and Deepdives remain in scope; The Pulse title-prefix and podcast exclusions remain in force. Canonical duplicates are revised under the existing ID; accepted additions receive new IDs. The discovery step does not create verified summaries or book citations.

After that source review is complete:

```sh
python source/automation/atlas_cli.py build --run /path/to/atlas-update
python source/automation/atlas_cli.py check --run /path/to/atlas-update --browser /path/to/chromium --playwright /path/to/node_modules/playwright
python source/automation/atlas_cli.py package --run /path/to/atlas-update --output /path/to/packages
```

Python 3.10+ uses only its standard library for graph updates, site rendering, structural checks and packaging. Real browser verification additionally requires Node.js, the Playwright package and a Chromium-family executable. The `--browser` and `--playwright` overrides can be omitted if those dependencies are discoverable in the environment. A missing browser is reported as an incomplete check and prevents packaging; it is not a successful browser result.

The `check` command validates current pages, anchors, exact graph exports, stable IDs and historical keyed edges, literal book citations, and the preserved original starting view. It exercises every relation switch and the catalogues in a real local browser, then compares two rebuilds from the same frozen inputs. Verification records are bound to the current artifact’s file hashes. If reviewed inputs or candidate files change, build and check again before packaging.

The `package` command calculates the delta by SHA-256 comparison of actual file contents against the frozen published ZIP. The delta includes only added or changed paths. Applying that delta to a fresh extraction of the original ZIP must reconstruct the complete package exactly. No file deletion is permitted by this copy-only procedure. An update with no approved changes is recorded as such instead of manufacturing a new release.

## Update the book only when its sources change

Leave `book_policy` as `unchanged` for article-only updates. Current chapter citations and bibliography flags remain derived from the retained manuscript metadata. New article mappings are editorial reading suggestions unless the supplied book actually cites them.

For a new final bilingual manuscript, `extract-book` can prepare a metadata draft for review. Use `source/automation/atlas_cli.py extract-book --help` for its required source paths. Review the extracted titles, summaries, goals and citation evidence, set `book_policy` to `reconcile`, and pass `--book /path/to/reviewed-book.json` to `build`. Chapter or section identity changes require an explicit migration and are blocked by the routine update workflow.

## Update publication links or supplied covers

Keep book destinations and artwork metadata in `source/book_publications.json`, configured through `book_publications_json` in `source/site_config.json`. Store the original local cover and series images in `assets/books/` and retain their original proportions. The registry records the individual product destinations separately from the series page and author companion links.

Render the reviewed registry and current graph from the site root:

```sh
python source/build_site.py
```

Edition changes require updating the canonical graph records, chapter locators and reviewed relationships together. The v13.2 publication adapter replays the old six-volume snapshot. Use the current book review at `{BOOK_REVIEW}` as the basis for future edition updates.

See [source/PUBLICATION_UPDATES.md](source/PUBLICATION_UPDATES.md) for the registry fields and publication-update procedure.

## Render the frozen website without refreshing sources

```sh
python source/build_site.py
```

This command rebuilds the static catalogues from the current configured template `source/{ATLAS_SOURCE.name}`, `source/site_config.json` and `{BOOK_METADATA}`. It does not discover articles, alter the graph, run verification or create a new approved package. The reusable `build` command above also performs this rendering step after applying the reviewed graph update.

Current graph downloads are `{GRAPH_JSON}` and `{GRAPH_GRAPHML}`. Earlier exports remain historical artifacts. Release notes are `{RELEASE_NOTES}` and the source audit is `{RESEARCH_AUDIT}`. Use the existing GitHub Pages publishing workflow after reviewing the resulting full or delta package.

"""
 (ROOT/'DEPLOYMENT.md').write_text(deployment,encoding='utf-8')

def build_book_release():
 """Render the release notes from current graph membership and reviewed edges."""
 if not REVIEWED_CHAPTERS or not C.get('book_revision_json'):return
 if RELEASE_NOTES!=C.get('book_release_notes','UPDATE_v13_6_20261123.html'):return
 path=RELEASE_NOTES
 body=heading('Book and chapter update',f"Atlas v{C['site_version']} · {C['build_date']}",'Follow the books from their tables of contents to the engineering topics each chapter covers.')
 for volume in VOLUMES:
  if volume['id'] not in REVIEWED_VOLUMES:continue
  book=next(b for b in BOOKS if b['attributes']['volume_id']==volume['id'])
  title=book['attributes'].get('title') or book['label']
  chapters=sorted((n for n in REVIEWED_CHAPTERS if volume['id'] in n['volumes']),key=lambda n:int(n['attributes']['chapter_number']))
  body+='<section class="section"><h2>'+link(path,record_file(book),esc(title))+'</h2><p>'+str(len(chapters))+' chapters · '+link(path,record_file(book),'Publication details and table of contents')+'</p><ol>'
  for n in chapters:body+='<li>'+link(path,record_file(n),esc(n['label']))+'</li>'
  body+='</ol></section>'
 body+='<section class="section"><h2>How to read the connections</h2><p>A chapter belongs to a specific edition. Topic links describe the material a chapter covers. Related-reading links explain why two chapters are worth reading together. A direct citation in NDSE2 remains attached to the edition that was cited.</p>'
 if 'V05-H' in ARCHIVED_BOOKS:
  body+='<p>The self-published loop book and its original source identifiers remain available for historical citations. '+link(path,record_file(ARCHIVED_BOOKS['V05-H']),'Read the historical edition record')+'.</p>'
 additions=EDITION_REVIEW.get('new_topics',[])
 if additions:
  body+='<h3>New topics</h3><dl>'
  for t in additions:body+='<dt>'+link(path,groupfile('topics',t),esc(t['label']))+'</dt><dd>'+esc(t.get('definition',''))+'</dd>'
  body+='</dl>'
 topic_nodes=[n for n in D['nodes'] if n.get('kind')=='topic' and n.get('id') in {v for c in REVIEWED_CHAPTERS for v in c.get('topics',[])}]
 body+='<h3>Topics covered by the two books</h3><ul>'+''.join('<li>'+link(path,record_file(t),esc(t['label']))+'</li>' for t in sorted(topic_nodes,key=lambda t:t['label']))+'</ul></section>'
 body+='<div class="actions">'+link(path,BOOK_REVIEW,'Review sources and mapping rationales','button')+link(path,'verification/report.html','Release checks','button')+link(path,'downloads.html','Downloads','button')+'</div>'
 page(path,'Book and chapter update',body)
 path='verification/report.html'
 body=heading('Release verification',f"Atlas v{C['site_version']} · {C['build_date']}",'Inspect the checks for this book and chapter revision.')
 body+='<p>'+link(path,'verification/book_release.json','Open the verification results for this release','button primary')+'</p><p>'+link(path,RELEASE_NOTES,'Read the changes to books, chapters and topics')+' · '+link(path,BOOK_REVIEW,'Inspect the edition sources and chapter mappings')+'</p>'
 body+='<section class="section"><h2>Earlier verification</h2><p>The structure, browser and reproducibility logs below belong to the v13.5 practice-links release.</p><ul>'
 for name in ('structure','browser','reproducibility'):
  body+='<li>'+link(path,'verification/automation_'+name+'.json','v13.5 '+name+' checks')+'</li>'
 body+='</ul></section>'
 page(path,'Release verification',body)

def build_december_release():
 """Present the reviewed source delta without changing historical book notes."""
 if not DECEMBER_REVIEW:return
 if EDITION_CORRECTION:return # Preserve the frozen v13.7 notes; the current correction has its own page.
 if str(DECEMBER_REVIEW['release'])!=str(C['site_version']):
  raise ValueError('December review release does not match the site configuration')
 added=DECEMBER_REVIEW.get('added',[])
 revised=DECEMBER_REVIEW.get('revised',[])
 excluded=DECEMBER_REVIEW.get('excluded',[])
 added_counts=collections.Counter(item['collection'] for item in added)
 revised_counts=collections.Counter(item['collection'] for item in revised)
 coverage=DECEMBER_REVIEW.get('coverage',{})
 path=RELEASE_NOTES
 body=heading('December source update',f"Atlas v{C['site_version']} · {SOURCE_REVIEW_DATE}",'New research and practitioner reading, connected to the existing topics, practices and book chapters.')
 body+='<p>'+str(len(added))+' source records added · '+str(len(revised))+' existing records updated · '+str(len(DECEMBER_REVIEW.get('relations_added',[])))+' editorial relationships added.</p>'
 body+='<section class="section"><h2>Review scope</h2><div class="table-wrap"><table><thead><tr><th>Collection</th><th>Added</th><th>Updated</th><th>Current records</th></tr></thead><tbody>'
 for code in ('W','P'):
  body+='<tr><th>'+link(path,collection_file(code),esc(COLS[code]['title']))+'</th><td>'+str(added_counts[code])+'</td><td>'+str(revised_counts[code])+'</td><td>'+str(COUNTS[code])+'</td></tr>'
 body+='</tbody></table></div>'
 polimi=coverage.get('polimi',{})
 if polimi:
  body+='<h3>Software Engineering @ PoliMi</h3><p>'
  if safeurl(polimi.get('url','')):body+=link(path,polimi['url'],'December bulletin ↗',external=True)+'. '
  if polimi.get('publication_date'):body+='Bulletin publication date: '+esc(polimi['publication_date'])+'. '
  if polimi.get('coverage_start') and polimi.get('coverage_end'):body+='The bulletin’s coverage window is '+esc(polimi['coverage_start'])+' to '+esc(polimi['coverage_end'])+'. '
  body+='The bulletin is the discovery source; individual records identify the primary material inspected and distinguish new entries from revised existing works.</p>'
 pragmatic=coverage.get('pragmatic',{})
 if pragmatic:
  body+='<h3>The Pragmatic Engineer</h3><p>'
  if safeurl(pragmatic.get('url','')):body+=link(path,pragmatic['url'],'Publisher’s source index ↗',external=True)+'. '
  if pragmatic.get('previous_review_date'):body+='The review resumes after '+esc(pragmatic['previous_review_date'])+'. '
  body+='Written articles retain their actual bylines. The Pulse and podcast exclusions remain in force; preview access is distinguished from access to a complete article.</p>'
 body+='<p>Source access and review depth vary by record. Editorial connections explain relevance and comparison; they add reading paths without changing the books’ published citations. Earlier Osmani and Fowler review dates remain attached to those retained records.</p></section>'

 def review_item(item,*,revision=False):
  sid=item['id']
  if sid not in BY:raise ValueError('Release review refers to an absent record: '+sid)
  result='<li><strong>'+link(path,record_file(BY[sid]),esc(sid+' · '+item.get('title',BY[sid]['label'])))+'</strong>'
  description=item.get('reason') if revision else item.get('summary')
  if description:result+='<p>'+esc(description)+'</p>'
  ev=item.get('evidence_review') or {}
  scope=ev.get('scope') or ev.get('review_scope') or ''
  access=ev.get('access_state') or ev.get('access') or ''
  if scope or access:
   result+='<p class="micro">'+(('<strong>'+esc(access.replace('_',' '))+'.</strong> ') if access else '')+esc(scope)+'</p>'
  primary=safeurl(ev.get('primary_url') or ev.get('url') or item.get('url',''))
  if primary:result+='<p class="micro">'+link(path,primary,'Inspected source ↗',external=True)+'</p>'
  return result+'</li>'

 for code in ('W','P'):
  items=[item for item in added if item['collection']==code]
  if items:
   body+='<section class="section"><h2>Added to '+esc(COLS[code]['title'])+'</h2><ul class="compact-list">'+''.join(review_item(item) for item in items)+'</ul></section>'
 if revised:
  body+='<section class="section"><h2>Corrections and revised records</h2><ul class="compact-list">'+''.join(review_item(item,revision=True) for item in revised)+'</ul><p>The review file retains the field-level changes alongside their reasons.</p></section>'
 topics=DECEMBER_REVIEW.get('topics_added',[])
 if topics:
  body+='<section class="section"><h2>New topics</h2><dl>'
  for topic in topics:
   body+='<dt>'+link(path,groupfile('topics',topic),esc(topic['label']))+'</dt><dd>'+esc(topic.get('definition',''))+'</dd>'
  body+='</dl></section>'
 relationships=collections.Counter(item['relation'] for item in DECEMBER_REVIEW.get('relations_added',[]))
 body+='<section class="section"><h2>Connected reading</h2><p>Each new record links to its thematic streams and topics. Where the source supports a specific mechanism, its practice classification explains the match; other records retain an explicit scope decision. Chapter recommendations and source comparisons carry an individual rationale.</p><ul>'
 for relation,count in sorted(relationships.items()):
  body+='<li>'+esc(relation)+' · '+str(count)+' relationships</li>'
 body+='</ul><p>'+link(path,'catalogues/reviewed-chapters.html','Packt and ESA chapters')+' · '+link(path,'catalogues/ndse2.html','NDSE2 chapter guides')+' · '+link(path,'catalogues/practice-map.html','Source-to-practice classification')+'</p></section>'
 if excluded:
  body+='<section class="section"><h2>Items excluded from this update</h2><p>These are discovery decisions, retained so that omissions and duplicate checks can be reviewed.</p><details><summary>'+str(len(excluded))+' recorded decisions</summary><ul class="compact-list">'
  for item in excluded:
   title=esc(item.get('title') or item.get('url',''))
   destination=safeurl(item.get('url',''))
   body+='<li><strong>'+(link(path,destination,title,external=True) if destination else title)+'</strong><p>'+esc(item.get('reason',''))+'</p></li>'
  body+='</ul></details></section>'
 body+='<div class="actions">'+link(path,DECEMBER_REVIEW_PATH,'Review decisions and relationship rationales','button')+link(path,'verification/report.html','Current release checks','button')+link(path,'downloads.html','Downloads','button')+'</div>'
 page(path,'December source update',body)

 path='verification/report.html'
 audit=C.get('release_verification_json','verification/december_release.json')
 body=heading('Release verification',f"Atlas v{C['site_version']} · {C['build_date']}",'Current release checks and separately labelled historical verification records.')
 body+='<p>'+link(path,audit,'Open the current release verification record','button primary')+'</p><p>'+link(path,RELEASE_NOTES,'Read the source additions and corrections')+' · '+link(path,DECEMBER_REVIEW_PATH,'Inspect source review decisions and editorial relationships')+'</p>'
 body+='<section class="section"><h2>Earlier verification</h2><p>The following reports document their named releases. Their dates and findings are preserved separately from the current source update.</p><ul>'
 body+='<li>'+link(path,'verification/book_release.json','v13.6 book and chapter checks')+' · '+link(path,C.get('book_release_notes','UPDATE_v13_6_20261123.html'),'v13.6 book and chapter release notes')+'</li>'
 for name in ('structure','browser','reproducibility'):
  body+='<li>'+link(path,'verification/automation_'+name+'.json','v13.5 '+name+' checks')+'</li>'
 body+='</ul></section>'
 page(path,'Release verification',body)

def build_edition_correction_release():
 """Make the edition correction and cumulative source update independently reviewable."""
 if not EDITION_CORRECTION:return
 if str(EDITION_CORRECTION['release'])!=str(C['site_version']):
  raise ValueError('Edition correction release does not match the site configuration')
 if ARCHIVED_BOOKS:raise ValueError('The corrected release must not retain an archived loop book')
 path=RELEASE_NOTES
 body=heading('Current book editions and source update',f"Atlas v{C['site_version']} · {C['build_date']}",'The Packt loop-engineering edition replaces the self-published book in the current knowledge base. The published ESA book and all December source additions remain connected to the Atlas.')
 body+='<section class="section"><h2>One current loop-engineering book</h2><p>The Packt edition is represented once, with its own six chapter records. The superseded edition and its ten file and chapter records have been retired from current catalogues and graph exports. Replacement routes keep earlier bookmarks useful without creating duplicate book entities.</p><p>Chapter recommendations, practice links and topic mappings identify the current Packt chapter they refer to. An editorial replacement route does not turn a citation to a different edition into a literal citation to the Packt book.</p></section>'
 for node_id in ('PUB:PACKT','PUB:ESA'):
  book=BY[node_id];volume=book['attributes']['volume_id']
  chapters=sorted((n for n in REVIEWED_CHAPTERS if volume in n['volumes']),key=lambda n:int(n['attributes']['chapter_number']))
  body+='<section class="section"><h2>'+link(path,record_file(book),esc(book['attributes'].get('title') or book['label']))+'</h2>'+book_actions(path,book)
  body+='<p>'+str(len(chapters))+' chapter records, connected to their book, topics and related reading.</p><ol>'
  for chapter in chapters:body+='<li>'+link(path,record_file(chapter),esc(chapter['label']))+'</li>'
  body+='</ol>'
  if node_id=='PUB:ESA':
   evidence=EDITION_CORRECTION.get('esa_verification',{})
   missions=sum(n['kind']=='book_mission' and n.get('attributes',{}).get('volume_id')==volume for n in D['nodes'])
   appendices=sum(n['kind']=='book_appendix' and n.get('attributes',{}).get('volume_id')==volume for n in D['nodes'])
   body+='<p>The published ESA record was verified against the final English PDF and EPUB, production revision '+esc(evidence.get('production_revision',''))+'. The '+str(len(chapters))+' chapters, '+str(missions)+' missions and '+str(appendices)+' appendices retain their verified titles and printed page locators. First publication: '+esc(evidence.get('publication_date',''))+'; production revision: '+esc(evidence.get('production_revision_date',''))+'. The book remains the first edition.</p>'
  body+='</section>'
 added=DECEMBER_REVIEW.get('added',[])
 additions=collections.Counter(item['collection'] for item in added)
 body+='<section class="section"><h2>December additions included</h2><p>This complete release and the cumulative delta from v13.6 retain all '+str(len(added))+' additions: '+str(additions['W'])+' research records discovered through SEPolimi and '+str(additions['P'])+' Pragmatic Engineer records. The '+str(len(DECEMBER_REVIEW.get('revised',[])))+' corrections to existing sources are also included.</p><p>'+link(path,DECEMBER_RELEASE_NOTES,'Read the December source review and access limits')+' · '+link(path,DECEMBER_REVIEW_PATH,'Inspect every source and relationship decision')+'</p></section>'
 body+='<section class="section"><h2>Review and publication</h2><p>The edition review records retired identifiers, replacement destinations, affected relationships and the verification of ESA. Frozen notes and reports retain their original release labels.</p><ul>'
 for target,label in [(EDITION_CORRECTION_PATH,'Edition correction and ESA verification'),('AGGIORNARE_v13_7_1.md','Apply the full package or the cumulative v13.6 delta'),('verification/report.html','Current release verification'),('downloads.html','Current graph and catalogue exports')]:
  body+='<li>'+link(path,target,label)+'</li>'
 body+='</ul></section>'
 page(path,'Atlas v'+C['site_version']+' · current book editions',body)
 path='verification/report.html'
 audit=C.get('release_verification_json','verification/edition_1371_release.json')
 body=heading('Release verification',f"Atlas v{C['site_version']} · {C['build_date']}",'Current book-edition, source, navigation and cumulative-delta checks.')
 body+='<p>'+link(path,audit,'Open the current release verification record','button primary')+'</p><p>'+link(path,RELEASE_NOTES,'Read this edition correction')+' · '+link(path,EDITION_CORRECTION_PATH,'Inspect the reviewed replacement decisions')+'</p>'
 body+='<section class="section"><h2>Detailed checks for this release</h2><ul>'
 for target,label in [('verification/edition_1371_navigation.json','Current graphs, catalogues, navigation and browser checks'),('verification/edition_1371_independent.json','Independent graph and source audit'),('verification/edition_1371_packaging.json','Clean rebuild and cumulative package checks')]:
  body+='<li>'+link(path,target,label)+'</li>'
 body+='</ul></section>'
 body+='<section class="section"><h2>Earlier verification</h2><p>These reports describe earlier releases and are retained as an audit trail. Their historical edition counts do not describe the current graph.</p><ul>'
 for target,label in [('verification/december_release.json','v13.7 December source update'),('verification/book_release.json','v13.6 book and chapter update'),('verification/automation_structure.json','v13.5 structural checks'),('verification/automation_browser.json','v13.5 browser checks'),('verification/automation_reproducibility.json','v13.5 reproducibility checks')]:
  body+='<li>'+link(path,target,label)+'</li>'
 body+='</ul></section>'
 page(path,'Release verification',body)

def build():
 # The graph engine is supplied by the audited current source; add only static-site navigation.
 PAGES.clear()
 (ROOT/'assets').mkdir(parents=True,exist_ok=True)
 (ROOT/'assets/books.css').write_text(BOOK_CSS,encoding='utf-8')
 patch='const atlasRetiredNodeAliases='+jsjson(NODE_ALIASES)+';\nconst atlasRetiredVolumeAliases='+jsjson(VOLUME_ALIASES)+';\n'+(SOURCE/'atlas_navigation_patch.js').read_text(encoding='utf-8')
 marker='buildControls();boardSize();rebuild();'
 patch_start='// ATLAS_STATIC_NAVIGATION_BEGIN'
 patch_end='// ATLAS_STATIC_NAVIGATION_END'
 if (patch_start in BASE) != (patch_end in BASE):
  raise ValueError('Current atlas contains an incomplete static-navigation block')
 if patch_start in BASE:
  block=re.compile(re.escape(patch_start)+r'.*?'+re.escape(patch_end),re.S)
  modified=block.sub(lambda _:patch_start+'\n'+patch.rstrip()+'\n'+patch_end,BASE,count=1)
 elif re.search(r'window\.atlasOpenCatalogueView\s*=\s*applyCatalogueURL',BASE) and re.search(r'const\s+catalogueFiles\s*=',BASE):
  # Legacy delivered templates already contain the navigation layer without
  # explicit block delimiters. Keeping it avoids duplicate const declarations.
  modified=BASE
 else:
  if marker not in BASE:raise ValueError('Current atlas is missing the expected navigation insertion point')
  modified=BASE.replace(marker,marker+'\n'+patch_start+'\n'+patch.rstrip()+'\n'+patch_end,1)
 nav='<a href="catalogues/index.html" id="siteCataloguesLink" title="Browse static catalogues" aria-label="Browse static catalogues" style="display:inline-flex;gap:6px;align-items:center;padding:7px;border:1px solid #dce3e9;border-radius:7px;color:#245e70;text-decoration:none;font-size:11px"><svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 3h6l1 2 1-2h6v14h-6l-1 1-1-1H3zM10 5v13" stroke="currentColor" stroke-width="1.4"/></svg><span class="desktop">Catalogues</span></a>'
 if not re.search(r'\bid=["\']siteCataloguesLink["\']',modified):
  modified=modified.replace('<div class="top-actions">','<div class="top-actions">'+nav,1)
 (ROOT/'swe_knowledge_graph.html').write_text(modified,encoding='utf-8')
 (ROOT/'data/catalogues').mkdir(parents=True,exist_ok=True)
 PRACTICE_LINKS.write_outputs(ROOT)
 for code,c in COLS.items():write_dataset(c['slug'],[n for n in SOURCES if n['collection']==code])
 for name,records in [('all-sources',CITABLE_RECORDS),('practices',PRACTICES),('occurrences',OCCURRENCES),('practice-families',FAMILIES),('published-books',BOOKS)]:
  write_dataset(name,records)
 for code,c in COLS.items():
  if code=='PAT':continue
  path=collection_file(code);records=[n for n in SOURCES if n['collection']==code]
  if code=='N':records.sort(key=lambda n:int(n.get('attributes',{}).get('chapter_number') or n['id'].split('C')[-1]))
  body='<div class="crumbs">'+link(path,'index.html','Home')+' / '+link(path,'catalogues/index.html','Catalogues')+' / '+esc(c['short'])+'</div>'
  body+=heading(c['title'],f'{code} collection · {len(records)} records',c['description'])+collection_nav(path,code)
  if code=='R':
   records.sort(key=lambda n:(n['attributes']['volume_id'],int(n['attributes']['chapter_number'])))
   body+=reviewed_book_navigation(path)+'<p>'+link(path,BOOK_REVIEW,'Edition references and chapter mapping decisions')+'</p>'
  if code=='W':body+=ack(path)
  if code=='F':
   printed=sum(bool(n.get('printed')) for n in records)
   body+='<p class="note">The collection follows the host website, with each article’s actual byline. The original Exploring Generative AI series credits Birgitta Böckeler as contributor and editor; adjacent website articles are labelled individually. '
   body+=f'{printed} records are included in the published NDSE2 bibliography. Literal chapter citations and later editorial suggestions remain distinct.</p>'
  if code=='N':body+=NDSE2.introduction(path,link)
  if code=='B':body+=series_presentation(path)+book_picker(path)
  body+='<div class="actions">'+link(path,atlasurl(collection=code),'Explore this collection in the atlas','button primary')+link(path,f'data/catalogues/{c["slug"]}.json','JSON catalogue','button')+link(path,f'data/catalogues/{c["slug"]}.csv','CSV catalogue','button')+'</div>'
  if code=='B':body+='<p>'+link(path,'catalogues/volumes.html',f'Browse all {len(VOLUMES)} current book records →')+'</p>'
  toolbar=filter_bar(path,len(records),[g for g in VOLUMES if g['id'] in REVIEWED_VOLUMES],'volumes','Book') if code=='R' else filter_bar(path,len(records),D['themes'],practice_mode='source')
  body+=toolbar+'<div class="records"'+(' id="chapter-guides"' if code=='N' else '')+'>'+''.join(record(n,path) for n in records)+'</div>'
  if code=='B':body+=retired_route_anchors(path,'B')
  page(path,c['title'],body,c['description'],active='NDSE2' if code=='N' else 'Catalogues')
 build_practice_catalogue()
 build_practice_map()
 for name,title,records,desc in [
  ('occurrences','Historical practice occurrences',OCCURRENCES,f'{len(OCCURRENCES)} source occurrences across {len(EARLIER_VOLUMES)} earlier volumes. These trace where practices were discussed.')]:
  path=f'catalogues/{name}.html'
  body=heading(title,'Series practice catalogue',desc)+'<div class="actions">'+link(path,'catalogues/practices.html','Descriptors','button')+link(path,'catalogues/occurrences.html','Occurrences','button')+link(path,f'data/catalogues/{name}.json','JSON','button')+link(path,f'data/catalogues/{name}.csv','CSV','button')+'</div>'
  body+=filter_bar(path,len(records),EARLIER_VOLUMES if name=='occurrences' else None,'volumes','Volume')+'<div class="records">'+''.join(record(n,path) for n in records)+'</div>'
  if name=='occurrences':body+=retired_route_anchors(path,'OCC:')
  page(path,title,body,desc)
 build_group_pages()
 build_retired_volume_routes()
 build_landing_pages()
 build_about_page()
 build_attribution()
 build_downloads()
 write_readme_and_deployment()
 build_book_release()
 build_december_release()
 build_edition_correction_release()
 date=tuple(int(part) for part in C['build_date'][:10].split('-'))+(0,0,0)
 with zipfile.ZipFile(ROOT/'data/catalogue-data.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
  extra_data=[ROOT/'data/practice_links.json',ROOT/'data/practice_coverage.json'] if PRACTICE_LINKS.enabled else []
  if C.get('book_revision_json'):
   info=zipfile.ZipInfo('books/'+Path(BOOK_REVIEW).name,date_time=date);info.external_attr=0o644<<16
   archive.writestr(info,(ROOT/BOOK_REVIEW).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
  if DECEMBER_REVIEW:
   info=zipfile.ZipInfo('reviews/'+Path(DECEMBER_REVIEW_PATH).name,date_time=date);info.external_attr=0o644<<16
   archive.writestr(info,(ROOT/DECEMBER_REVIEW_PATH).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
  if EDITION_CORRECTION:
   info=zipfile.ZipInfo('reviews/'+Path(EDITION_CORRECTION_PATH).name,date_time=date);info.external_attr=0o644<<16
   archive.writestr(info,(ROOT/EDITION_CORRECTION_PATH).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
  for item in sorted(list((ROOT/'data/catalogues').glob('*'))+list((ROOT/'data/originals').glob('*'))+extra_data):
   if not item.is_file():continue
   info=zipfile.ZipInfo(item.relative_to(ROOT/'data').as_posix(),date_time=date)
   info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
   archive.writestr(info,item.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
 (SOURCE/'page_inventory.json').write_text(json.dumps(sorted(set(PAGES+['swe_knowledge_graph.html'])),indent=2)+'\n',encoding='utf-8')
 summary={
  'site_version':C['site_version'],'graph_snapshot':C['graph_snapshot'],'graph_source':ATLAS_SOURCE.name,
  'graph_nodes':len(D['nodes']),'graph_edges':len(D['edges']),'graph_relation_types':len(D['relations']),
  'collection_counts':dict(COUNTS),'source_counts':{k:v for k,v in COUNTS.items() if k!='PAT'},
  'static_source_records':len(CITABLE_RECORDS),'static_collection_records':len(SOURCES),'practice_records':len(PRACTICES),'external_source_records':EXTERNAL_COUNT,
  'practice_descriptors':len(PRACTICES),'practice_occurrences':len(OCCURRENCES),
  'published_books':len(BOOKS),'reviewed_book_chapters':len(REVIEWED_CHAPTERS),'archived_book_editions':len(ARCHIVED_BOOKS),'ndse2_chapters':len(NDSE2.chapters),
  'group_pages':{'streams':len(D['themes']),'topics':len(D['topics']),'chapters':len(D['chapters']),'volumes':len(VOLUMES)},
  'html_pages_built':len(PAGES)+1,'graph_payload_unchanged':True,
  'graph_payload_matches_current_source':True,'new_empirical_verification':False}
 (SOURCE/'build_summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
 print(f'Built {len(PAGES)+1} HTML pages, {len(CITABLE_RECORDS)} source/chapter records, {len(PRACTICES)} practices and {len(NDSE2.chapters)} NDSE2 guides from {ATLAS_SOURCE.name}.')

if __name__=='__main__':build()
