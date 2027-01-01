function ring(k){
 if(k==='memory'){
  let start=0
  const bands=data.memory.map(([,v,c])=>{
   const width=parseFloat(v)*100/12
   const path=`<path d="M15 105 A90 90 0 0 1 195 105" fill="none" stroke="${c}" stroke-width="22" pathLength="100" stroke-dasharray="${width-.7} 100" stroke-dashoffset="-${start}"/>`
   start+=width
   return path
  })
  return svg(210,115,bands.join('')+'<text x="105" y="93" fill="currentColor" text-anchor="middle" font-size="35" font-weight="600">60%</text>')
 }
 const n={battery:76,memory:60,storage:25}[k]
 const arcs=k==='battery'?[[76,'#f09110']]:data[k].slice(0,-1).map(([,v,c])=>[parseFloat(v)*100/(k==='memory'?12:512),c])
 let offset=0
 return svg(178,178,'<circle cx="89" cy="89" r="76" stroke="#edeef3" stroke-width="14" fill="none"/>'+arcs.map(([size,color])=>{
 const circle=`<circle cx="89" cy="89" r="76" fill="none" stroke="${color}" stroke-width="14" stroke-linecap="${k==='battery'?'round':'butt'}" pathLength="100" stroke-dasharray="${size} 100" stroke-dashoffset="-${offset}" transform="rotate(-90 89 89)"/>`
 offset+=size;return circle}).join('')+'<path class="spark" d="M100 47L60 96H85L78 131L118 80H94Z" fill="#e4820b"/>'+`<text x="89" y="98" text-anchor="middle" font-size="37" fill="currentColor" font-weight="600">${n}%</text>`)
}
const bIcon=k=>`<span class="app" style="--tone:${colors[k]}">${icon(k)}</span>`
const bShelf=()=>`<div class="shelf">${projects.map((p,i)=>`<button data-id="${i}">${app(i)}<small>${p[0]}</small></button>`).join('')}</div>`
views.b=k=>{
 if(k==='workspace')return head(k)+`<section><h3>Quick launch</h3>${bShelf()}</section>`+workspace()
 if(k!=='home')return head(k)+`<section class="dial ${k}">${ring(k)}<strong class="big">${values[k]}</strong>${desc[k]}</section>`+
 (k==='battery'?'<section><h3>Last hour</h3>'+graph(charge,'#e59310')+'</section>':'')+'<section>'+stats(data[k])+'</section>'
 return `<header><h2>Overview</h2></header>
 <section><button class="jump" data-go="workspace"><span class="row">${bIcon('workspace')}<span>Workspace<small>4 projects · ${running()} running</small></span></span>${icon('right')}</button>${bShelf()}</section>
 <h3>Device</h3><section class="device">
 <button class="power between" data-go="battery"><span><span class="row">${icon('bolt',true)} Battery</span><strong class="big">76%</strong><small>32 min to full</small></span>${ring('battery')}</button>
 ${['memory','storage'].map(k=>`<button class="jump" data-go="${k}"><span class="row">${bIcon(k)}<span>${names[k]}<small>${desc[k]}</small></span></span><span class="row">${values[k]}${icon('right')}</span></button>`).join('')}</section>
 <div class="between runtime"><span class="row">${bIcon('cpu')}Runtimes</span><small>Python 3.14 · Node 24</small></div>`
}
