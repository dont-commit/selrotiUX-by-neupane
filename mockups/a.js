const folder=svg(145,111,`<g transform="rotate(-8 72 55)"><path fill="#952f28" d="M10 24Q10 13 22 13H56L70 26H124Q136 26 136 39V97H10Z"/><rect x="27" y="12" width="87" height="70" rx="7" fill="#ffcd4e" transform="rotate(13 70 40)"/><rect x="32" y="23" width="92" height="65" rx="6" fill="#fff8df" transform="rotate(6 70 40)"/><path fill="#ff563a" d="M8 44H65L77 37H137L133 91Q132 102 121 102H21Q10 102 10 91Z"/><path d="M56 60V68M86 60V68M61 78Q71 87 81 78" stroke="#361e1c" fill="none" stroke-width="5" stroke-linecap="round"/></g>`)
const aArt={
 battery:svg(160,81,`<g transform="rotate(-6 80 40)"><rect x="142" y="29" width="12" height="25" rx="6" fill="#7b3f12"/><rect x="6" y="12" width="136" height="58" rx="16" fill="#fff5db" stroke="#713807" stroke-width="4"/><rect x="12" y="18" width="94" height="46" rx="11" fill="#ff911c"/><path d="M68 5L38 46H58L52 77L89 33H66Z" fill="#fff6da" stroke="#713807" stroke-width="3" stroke-linejoin="round"/></g>`),
 memory:svg(146,91,'<defs><linearGradient id="split"><stop offset="50%" stop-color="#ad86ff"/><stop offset="50%" stop-color="#cbb7ff"/></linearGradient></defs>'+repeat(20,i=>`<rect x="${i%5*29+2}" y="${Math.floor(i/5)*23+1}" width="25" height="19" rx="6" fill="${i===10?'url(#split)':data.memory[i<7?0:i<10?1:i<12?2:3][2]}"/>`)),
 storage:svg(148,95,`<rect width="71" height="95" rx="13" fill="#137752"/><rect x="75" width="73" height="46" rx="12" fill="#36ab78"/><rect x="75" y="50" width="52" height="45" rx="10" fill="#75cf98"/><rect x="131" y="50" width="17" height="45" rx="8" fill="#b3e887"/><circle cx="24" cy="30" r="6" fill="#bbf5cd"/><path d="M10 68L30 44L39 53L50 40L63 68Z" fill="#bbf5cd"/>`)}
views.a=k=>{
 if(k==='workspace')return head(k)+`<div class="studio between"><div><strong class="big">4 projects</strong>${running()} running</div>${folder}</div>`+workspace()
 if(k!=='home')return head(k)+`<div class="hero ${k}">${aArt[k]}<strong>${values[k]}</strong>${desc[k]}</div><h3>${k==='battery'?'Charge details':k==='memory'?'Memory allocation':'Files on device'}</h3>`+stats(data[k])
 return `<header class="between"><h2>My space</h2><span class="a-mark">${icon('sun')}</span></header><div class="play">
 <button data-go="workspace" class="studio"><span>${label('workspace')}<strong class="big">4 projects</strong>${running()} running</span>${folder}</button>
 <button data-go="battery" class="battery">${label('battery')}${aArt.battery}<strong>76%</strong><small>Charging</small></button>
 <button data-go="memory" class="memory">${label('memory')}<strong>7.2 <small>GB</small></strong><small>12 GB total</small>${aArt.memory}</button>
 <button data-go="storage" class="storage">${label('storage')}<div class="between"><span><strong>384 GB</strong>free of 512 GB</span>${aArt.storage}</div></button></div>
 <div class="between pulse"><span><b>Launcher CPU</b><small>2.4% · last minute</small></span>${graph(cpu,'#2467b0')}</div>`
}
