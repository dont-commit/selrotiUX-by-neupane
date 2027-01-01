function instrument(k){
 if(k==='battery')return svg(300,104,repeat(25,i=>`<path d="M${6+i*12} 94v-${34+i*2.4}" stroke="${i<19?'#ffb449':'#434141'}" stroke-width="8" stroke-linecap="round"/>`))
 if(k==='memory')return svg(300,104,repeat(4,i=>`<path d="M4 ${15+24*i}H296" stroke="#393446" stroke-width="13" stroke-linecap="round"/><path d="M4 ${15+24*i}H${4+parseFloat(data.memory[i][1])*292/4.8}" stroke="${data.memory[i][2]}" stroke-width="13" stroke-linecap="round"/>`))
 return svg(300,104,repeat(4,i=>`<rect x="${i*13+3}" y="${i*24+5}" width="${[288,144,108,36][i]}" height="20" rx="5" fill="${data.storage[i][2]}"/>`))
}
const cStats=k=>`<div class="c-chart" style="--tone:${colors[k]}"><strong>${values[k]}</strong><span>${desc[k]}</span>${instrument(k)}</div>`
views.c=k=>{
 if(k==='workspace')return head(k)+`<div class="c-chart" style="--tone:var(--coral)"><strong>0${running()} / 04</strong>Running projects</div>`+workspace()
 if(k!=='home')return head(k)+cStats(k)+`<h3>${k==='storage'?'Used space by type':k==='memory'?'Allocation by size':'Power delivery'}</h3>`+stats(data[k])
 return `<header class="between"><h2>System</h2><span>01 / 05</span></header>
 <button data-go="workspace" class="console"><span class="jump">Workspace ${icon('arrow')}</span><span class="between"><strong>0${running()}<small> / 04</small></strong>${apps()}</span>Running projects</button>
 <div class="readouts">${['battery','memory','storage'].map((key,i)=>`<button data-go="${key}" style="--tone:${colors[key]}"><span><small>0${i+1} / ${names[key]}</small><strong>${values[key]}</strong>${['Charging','of 12 GB','of 512 GB'][i]}</span>${instrument(key)}${icon('arrow')}</button>`).join('')}</div>
 <div class="between recent"><span>Last launch</span><span>Leaf API · 8 min ago</span></div>`
}
