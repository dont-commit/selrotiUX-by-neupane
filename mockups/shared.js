const names={home:'Home',workspace:'Workspace',battery:'Battery',memory:'Memory',storage:'Storage'}
const colors={workspace:'var(--coral)',battery:'var(--amber)',memory:'var(--violet)',storage:'var(--green)',cpu:'var(--blue)'}
const paths={
 home:'M3 10L12 3L21 10V21H15V14H9V21H3Z',workspace:'M2 6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z M3 10H21',
 battery:'M9 2H15M7 5H17V22H7ZM13 8L10 14H14L11 19',memory:'M5 5H19V19H5ZM9 9H15V15H9ZM9 2V5M15 2V5M9 19V22M15 19V22M2 9H5M2 15H5M19 9H22M19 15H22',
 storage:'M3 8L12 3L21 8L12 13ZM3 12L12 17L21 12M3 16L12 21L21 16',
 arrow:'M6 18L18 6M7 6H18V17',right:'M9 6L15 12L9 18',back:'M20 12H4M11 5L4 12L11 19',
 star:'M12 2L15 9L22 9L17 14L18 21L12 17L6 21L7 14L2 9L9 9Z',
 code:'M7 6L2 12L7 18M17 6L22 12L17 18M14 4L10 20',peak:'M2 19L10 5L18 19ZM14 12L17 8L22 19H18',
 leaf:'M4 20L14 10M6 18Q1 5 20 3Q20 22 6 18',sun:'M12 2V5M12 19V22M2 12H5M19 12H22M5 5L7 7M17 17L19 19M5 19L7 17M17 7L19 5M8 12A4 4 0 1 1 16 12A4 4 0 1 1 8 12',
 cpu:'M2 12H7L10 4L14 20L17 12H22',grid:'M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z',
 expand:'M14 3H21V10M21 3L14 10M10 21H3V14M3 21L10 14',bolt:'M14 2L4 14H11L10 22L20 9H13Z'}
const icon=(key,fill=false)=>`<svg class="ico" viewBox="0 0 24 24" aria-hidden="true" fill="${fill?'currentColor':'none'}" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`
const svg=(w,h,content)=>`<svg aria-hidden="true" viewBox="0 0 ${w} ${h}">${content}</svg>`
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const projects=[['Ridge notes','Python','peak','#ff977b',true,true],['Leaf API','Node.js','leaf','#74dbac',true,false],['Rang','Static','sun','#ffca50',false,true],['Local docs','Static','code','#b7a3ff',false,false]]
const app=i=>`<span class="app" style="--tone:${projects[i][3]}">${icon(projects[i][2])}</span>`
const apps=()=>'<div class="apps">'+repeat(4,app)+'</div>'
const running=()=>projects.filter(p=>p[4]).length
const label=(k,arrow='arrow')=>`<span class="jump"><span class="row">${icon(k)}${names[k]}</span>${icon(arrow)}</span>`
const values={battery:'76%',memory:'7.2 GB',storage:'128 GB'}
const desc={battery:'Charging · 32 min to full',memory:'Used of 12 GB',storage:'Used of 512 GB'}
const data={
 battery:[['Charge state','Charging'],['Time to full','32 min'],['Health','Good'],['Temperature','31°C'],['Power source','USB-C']],
 memory:[['Apps','4.2 GB','#8152e6'],['System','2.1 GB','#ad86ff'],['Cache','0.9 GB','#cbb7ff'],['Available','4.8 GB','#dfd8f2']],
 storage:[['Photos & video','64 GB','#137752'],['Apps','32 GB','#36ab78'],['System','24 GB','#75cf98'],['Documents','8 GB','#b3e887'],['Free','384 GB','#d2eee1']]}
const stats=rows=>'<div class="stats">'+rows.map(([key,val,t])=>`<div class="between"><span class="row">${t?'<i style="--tone:'+t+'"></i>':''}${key}</span><b>${val}</b></div>`).join('')+'</div>'
const head=(k,title=names[k])=>`<header class="row"><button class="square" data-go="home" aria-label="Back to home">${icon('back')}</button><h2>${title}</h2></header>`
const tabs=(k)=>'<nav class="tabs">'+Object.keys(names).map(n=>`<button data-go="${n}" ${k===n?'aria-current="page"':''}>${icon(n)}${names[n]}</button>`).join('')+'</nav>'
const graph=(points,color)=>svg(220,62,`<path d="M0 58H220M0 30H220M0 2H220" stroke="currentColor" opacity=".17"/><polyline points="${points.map((v,i)=>i*220/(points.length-1)+','+(60-v)).join(' ')}" fill="none" stroke="${color}" stroke-width="4" stroke-linejoin="round"/>`)
const charge=[5,9,13,16,19,18,22,25,28,31,38,42,46,52]
const cpu=[8,13,8,9,32,12,19,15,17,48,29,20,24,10,8,15,13,25,17,18,10]
const workspace=()=>`<input class="search" type="search" placeholder="Search projects" aria-label="Search projects"><div class="filters">${['All','Running','Favourites'].map((t,i)=>`<button data-filter="${i}" aria-pressed="${!i}">${t}</button>`).join('')}</div><div class="items"></div>`
function items(filter,q){
 return projects.map(([name,type,,color,live,star],i)=>((filter===1&&!live)||(filter===2&&!star)||!(name+' '+type).toLowerCase().includes(q.toLowerCase()))?'':`<div class="item"><button data-id="${i}">${app(i)}<span>${name}<small class="${live?'on':''}">${type} · ${live?'Running':'Stopped'}</small></span></button><button class="square" aria-label="Favourite ${name}" aria-pressed="${star}" data-star="${i}">${icon('star',star)}</button></div>`).join('')||'<p>No matching projects.</p>'
}
const details=i=>`<header class="row"><button class="square" data-go="workspace" aria-label="Back to workspace">${icon('back')}</button><h2>${projects[i][0]}</h2></header>${app(i)}${stats([['Runtime',projects[i][1]],['Status',projects[i][4]?'Running':'Stopped'],['Port',String(8000+i)],['Security','Strict']])}<button class="primary" data-toggle="${i}">${projects[i][4]?'Stop':'Launch'} sample project</button><small>Simulation only. No commands run.</small>`
const views={}
