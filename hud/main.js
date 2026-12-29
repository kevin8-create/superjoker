const $=s=>document.querySelector(s),pi=Math.PI, circle=pi*2
const iconPaths={
mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6',
home:'M2.5 4h8v8h-8z M14 4h7.5v4H14z M2.5 16h8v4h-8z M14 12h7.5v8H14z',
globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
wave:'M2 11v2m4-6v10m4-14v18m4-15v12m4-10v8m4-6v4',
maximize:'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',
settings:'M3 6h4m4 0h10M3 18h10m4 0h4M3 12h12m4 0h2M7 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0M15 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 18a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
mini:'M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M11 11h8v6h-8z',
layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5M2 17l10 5 10-5',
spark:'M9 4c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8M19 2v6m-3-3h6',
calendar:'M5 4h14q2 0 2 2v13q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M3 10h18M8 2v4m8-4v4M8 15h2m4 0h2',
weather:'M7 12a5 5 0 1 1 9-4M11 2v1m-7 1 1 1M2 10h2m14-6-1 1M8 21a3.6 3.6 0 1 1 .5-7A5.5 5.5 0 0 1 19 15a3 3 0 0 1 0 6z',
moon:'M16 3a9 9 0 1 0 5 13A10 10 0 0 1 8 3q4-1 8 0M17 4v6m-3-3h6',
cpu:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
mem:'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10',
check:'M5 12l5 5 9-10',arrow:'M6 18 18 6M7 6h11v11',map:'M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3zM9 2v17m6-14v17',
clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
pin:'M19 10c0 5-7 12-7 12S5 15 5 10a7 7 0 1 1 14 0zM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
phone:'M5 2h3l2 6-3 2a13 13 0 0 0 7 7l2-3 6 2v3q0 4-5 3A22 22 0 0 1 2 7Q1 2 5 2z',
expand:'M4 10V4h6m4 16h6v-6M4 4l6 6m4 4 6 6',plus:'M4 12h16M12 4v16'
}
let logoSeq=0
const logoMark=s=>{
  const id='sjlogo'+(++logoSeq)
  return '<svg width="'+s+'" height="'+s+'" viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="'+id+'f" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#b7dde2" stop-opacity="0.32"/><stop offset="0.28" stop-color="#f4fbfc"/><stop offset="0.74" stop-color="#f8fdfe"/><stop offset="1" stop-color="#9ecfd6" stop-opacity="0.34"/></linearGradient></defs><g fill="none" stroke="#9ec4cb" stroke-opacity="0.5" stroke-width="2.1" stroke-linecap="round"><path d="M11.6 31.0 A20.4 6.1 0 0 1 52.4 31.0"/><g transform="rotate(66 32 32)"><path d="M12.4 31.2 A19.6 5.8 0 0 1 51.6 31.2"/></g><g transform="rotate(-66 32 32)"><path d="M12.4 31.2 A19.6 5.8 0 0 1 51.6 31.2"/></g></g><circle cx="32" cy="32" r="4.55" fill="#f4f9fb"/><g fill="none" stroke="url(#'+id+'f)" stroke-width="2.8" stroke-linecap="round"><path d="M52.8 32.9 A20.8 6.4 0 0 1 11.2 32.9"/><g transform="rotate(66 32 32)"><path d="M52.0 32.8 A20.0 6.1 0 0 1 12.0 32.8"/></g><g transform="rotate(-66 32 32)"><path d="M52.0 32.8 A20.0 6.1 0 0 1 12.0 32.8"/></g></g><path d="M39.4 37.4 A20.8 6.4 0 0 1 47.2 34.3" fill="none" stroke="#e2c480" stroke-width="2.8" stroke-linecap="round"/></svg>'
}
const ic=(k,s=22)=>k==='logo'?logoMark(s):'<svg width="'+s+'" height="'+s+'" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" fill="none"><path d="'+iconPaths[k]+'"/></svg>'
const brand='<div class="brand">'+ic('logo',36)+'superjoker</div>'
const head=(icn,title,en)=>'<div class="headline"><div class="label">'+ic(icn)+title+'</div><small>'+en+'</small></div>'
const section=(icn,title,en,body)=>'<section>'+head(icn,title,en)+body+'</section>'
const colors=[['#ffc677','#aaecf6','#03080d','星尘金'],['#f7aac5','#e2e7ff','#110f1b','雾灰粉'],['#77f5cb','#ffcc78','#031014','翡翠金'],['#bcc8da','#e5efff','#0a1019','钛银灰'],['#88f3a6','#d3ffe4','#041111','极光绿']]
function layout(){return ''}
