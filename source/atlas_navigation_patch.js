// Static catalogue navigation. Retired IDs are compatibility routes, not graph records.
const catalogueFiles={W:'polimi',O:'osmani',P:'pragmatic-engineer',F:'fowler',B:'books',N:'ndse2',R:'reviewed-chapters',PAT:'practices'};
let atlasRetiredRoute=null;
const originalNodeDetails=renderNodeDetails;
renderNodeDetails=function(n,resetScroll=true){
 originalNodeDetails(n,resetScroll);
 const slug=catalogueFiles[n.r.collection] || (n.r.kind==='practice_descriptor'?'practices':n.r.kind==='practice_occurrence'?'occurrences':null);
 if(slug){
  const a=document.createElement('a');
  a.className='external-link';
  a.textContent=n.r.collection==='N'?'Read published chapter guide':n.r.collection==='PAT'?'Read the complete practice guide':'Read static catalogue entry';
  a.href='catalogues/'+slug+'.html#'+encodeURIComponent(n.id);
  $('inspectorBody').appendChild(a);
 }
 if(['published_book','archived_book_edition','author_volume','book_appendix','book_mission'].includes(n.r.kind) && n.r.attributes.volume_id){
  const a=document.createElement('a');
  a.className='external-link';a.textContent='Open this edition in the book catalogue';
  const anchor=['book_appendix','book_mission'].includes(n.r.kind)?'#'+encodeURIComponent(n.id):'';
  a.href='catalogues/volumes/'+n.r.attributes.volume_id.toLowerCase()+'.html'+anchor;
  $('inspectorBody').appendChild(a);
 }
 if(n.r.collection==='R'){
  const a=document.createElement('a');
  a.className='external-link';
  a.textContent=n.r.attributes.volume_title+' · Chapter '+n.r.attributes.chapter_number+' · p. '+n.r.attributes.print_page;
  a.href='catalogues/volumes/'+n.r.attributes.volume_id.toLowerCase()+'.html';
  $('inspectorBody').appendChild(a);
 }
 const ch=D.chapters.find(c=>c.id===n.id||c.record_id===n.id||c.id===n.r.attributes.chapter_hub);
 if(ch){
  const a=document.createElement('a');
  a.className='external-link';
  a.textContent='Chapter '+ch.n+' · outline and exact source citations';
  a.href='catalogues/chapters/c'+String(ch.n).padStart(2,'0')+'.html';
  $('inspectorBody').appendChild(a);
 }
 if(n.r.attributes.title_it){
  const p=document.createElement('p');
  p.className='micro';p.lang='it';p.textContent='Italiano: '+n.r.attributes.title_it;
  $('inspectorBody').appendChild(p);
 }
 if(n.r.attributes.updated_date){
  const p=document.createElement('p');p.className='micro';
  p.textContent='Latest revision: '+n.r.attributes.updated_date+' · original publication: '+n.r.attributes.publication_date;
  $('inspectorBody').appendChild(p);
 }
 if(n.r.attributes.latest_version_url){
  const u=safeURL(n.r.attributes.latest_version_url);
  if(u){const a=document.createElement('a');a.className='external-link';a.href=u;a.target='_blank';a.rel='noopener noreferrer';a.textContent='Read the superseding expanded article';$('inspectorBody').appendChild(a);}
 }
 if(atlasRetiredRoute?.target===n.id){
  const note=document.createElement('p');note.className='micro';note.dataset.retiredRoute=atlasRetiredRoute.source;
  note.textContent='This identifier was retired. The selected record is its current reading destination; the replacement is editorial and does not transfer a published citation.';
  $('inspectorBody').appendChild(note);
 }
};
function applyCatalogueURL(search=location.search){
 const urlParams=new URLSearchParams(search);
 if(['collection','node','group','grouping','chapterBasis','context'].some(k=>urlParams.has(k))){
  const validCollections=(urlParams.get('collection')||'').split(',').filter(c=>Object.hasOwn(catalogueFiles,c));
  if(validCollections.length)S.collections=new Set(validCollections);
  const grouping=urlParams.get('grouping');
  if(['theme','chapter','topic','volume','family','collection','none'].includes(grouping))S.grouping=grouping;
  else if(validCollections.length===1&&validCollections[0]==='PAT')S.grouping='family';
  const basis=urlParams.get('chapterBasis');
  if(['mapped','actual'].includes(basis))S.chapterBasis=basis;
  const requestedGroup=urlParams.get('group');
  const group=atlasRetiredVolumeAliases[requestedGroup] || requestedGroup;
  const groupLists={theme:allThemeIDs,chapter:allChapterIDs,topic:allTopicIDs,volume:allVolumeIDs,family:allFamilyIDs};
  const groupKeys={theme:'themeFilters',chapter:'chapterFilters',topic:'topicFilters',volume:'volumeFilters',family:'familyFilters'};
  if(groupLists[S.grouping]?.includes(group))S[groupKeys[S.grouping]]=new Set([group]);
  const contexts=(urlParams.get('context')||'').split(',').filter(c=>D.nodeGroups.some(g=>g.id===c));
  if(contexts.length)S.context=new Set(contexts);
  const requestedNode=urlParams.get('node');
  const resolvedNode=atlasRetiredNodeAliases[requestedNode] || requestedNode;
  const n=byID.get(resolvedNode);
  atlasRetiredRoute=requestedNode!==resolvedNode?{source:requestedNode,target:resolvedNode}:null;
  // Legacy v13 practice URLs omitted their collection. Upgrade those links to
  // the dedicated practice view without leaving the original W corpus active.
  if(n?.r.collection==='PAT'&&!validCollections.length){S.collections=new Set(['PAT']);S.context=new Set();if(!grouping)S.grouping='family';}
  if(n){if(n.r.collection)S.collections.add(n.r.collection);else S.context.add(n.r.category);}
  rebuild({run:false});
  if(n){if(!visibleSet.has(n.i))revealNode(n);else selectNode(n,true);}
 }
}
window.atlasOpenCatalogueView=applyCatalogueURL;
applyCatalogueURL();
