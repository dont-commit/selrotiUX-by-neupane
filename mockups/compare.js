const titles={a:'Playful Grid',b:'Modern Android',c:'Experimental Modular'}
const initial=JSON.stringify(projects)
const panels=document.querySelector('#panels')
const modes=document.querySelector('#modes')
const routes=document.querySelector('#routes')
let mode='all',page='home',idx=null,filter=0,query=''
function draw(){
 const [m,p,id]=location.hash.slice(1).split('/')
 mode=Object.prototype.hasOwnProperty.call(titles,m)?m:'all'
 page=Object.prototype.hasOwnProperty.call(names,p)?p:'home'
 idx=page==='workspace'&&/^[0-3]$/.test(id)?Number(id):null
 routes.innerHTML=Object.entries(names).map(([key,name])=>`<button data-go="${key}" aria-pressed="${page===key}">${icon(key)}${name}</button>`).join('')
 modes.innerHTML=['all','a','b','c'].map(key=>`<button data-mode="${key}" aria-label="${titles[key]||'Compare all'}" aria-pressed="${mode===key}">${key==='all'?'Compare all':key.toUpperCase()}</button>`).join('')
 panels.className=mode==='all'?'':'single'
 panels.innerHTML=Object.keys(titles).filter(key=>mode==='all'||key===mode).map(key=>`<article class="panel" id="panel-${key}"><button class="between" data-mode="${mode==='all'?key:'all'}" aria-label="${mode==='all'?'Open '+titles[key]:'Compare all'}"><span class="row"><span class="letter">${key.toUpperCase()}</span>${titles[key]}</span>${icon(mode==='all'?'expand':'grid')}</button><section class="screen ${key}"><div class="meta"><span>09:41</span><b>Sample data</b></div>${idx===null?views[key](page):details(idx)}${tabs(page)}</section></article>`).join('')
 update()
}
function update(){
 document.querySelectorAll('.items').forEach(el=>el.innerHTML=items(filter,query))
 document.querySelectorAll('.search').forEach(el=>{if(el.value!==query)el.value=query})
 document.querySelectorAll('[data-filter]').forEach(el=>el.setAttribute('aria-pressed',Number(el.dataset.filter)===filter))
}
function go(m,p,i){
 const url='#'+m+'/'+p+(i===null?'':'/'+i)
 if(location.hash===url)draw()
 else location.hash=url
}
document.addEventListener('input',e=>{if(e.target.matches('.search')){query=e.target.value;update()}})
let origin=''
document.addEventListener('click',e=>{
 const btn=e.target.closest('button')
 if(!btn)return
 const d=btn.dataset
 if(btn.id==='reset'){projects.splice(0,projects.length,...JSON.parse(initial));filter=0;query='';draw();return}
 if(d.filter!==undefined){filter=Number(d.filter);update();return}
 if(d.star!==undefined){const p=projects[d.star];p[5]=!p[5];update();return}
 if(d.toggle!==undefined){const p=projects[d.toggle];p[4]=!p[4];draw();return}
 origin=btn.closest('.panel')?.id||''
 if(d.mode)go(d.mode,page,idx)
 if(d.go)go(mode,d.go,null)
 if(d.id!==undefined)go(mode,'workspace',d.id)
})
window.addEventListener('hashchange',()=>{
 draw()
 const el=document.getElementById(origin)
 if(el&&innerWidth<=900)el.scrollIntoView()
 else if(scrollY>panels.offsetTop)panels.firstElementChild.scrollIntoView()
 origin=''
})
draw()
