(()=>{
  // Live sea state for the opening. This module is optional by design: if the
  // fetch fails, times out or returns anything unexpected, it does nothing at
  // all and the page stays exactly as it is without it.
  // Source: the Open-Meteo marine model, public, no key, no account, CORS * for any origin.
  // Coordinates are the ones the Douglas words were derived against (HANDOFF "sea state
  // words"); the page names no place, so the point stays in the code and out of the copy.
  const API='https://marine-api.open-meteo.com/v1/marine?latitude=43.35&longitude=-9.0'
    +'&current=wave_height,wave_period,wave_direction&timezone=UTC';
  // A bound, not a claim about anyone's network. 0.6 s to first byte measured from a
  // datacentre here, so 1.2 s was too tight to survive a phone; the line is absolutely
  // positioned, so a late arrival shifts nothing. If this expires there is no line at all,
  // which is the designed failure: absence, never a placeholder.
  const TIMEOUT=4000;
  // Douglas sea state (WMO 3700), significant wave height in metres. The word is
  // derived from the published scale, not chosen: see HANDOFF "sea state words".
  const DOUGLAS=[[.1,'calm'],[.5,'smooth'],[1.25,'slight'],[2.5,'moderate'],[4,'rough'],[6,'very rough'],[9,'high'],[14,'very high']];
  const swell=h=>{for(const [lim,w] of DOUGLAS) if(h<lim) return w+' sea'; return 'very high sea'};
  const POINTS=['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
  const compass=d=>POINTS[Math.round(((d%360)+360)%360/22.5)%16];
  function apply(j){
    const c=j&&j.current; if(!c) return;
    const h=Number(c.wave_height), p=Number(c.wave_period), d=Number(c.wave_direction);
    if(!Number.isFinite(h)||h<0||h>14) return;
    if(!Number.isFinite(p)||p<2||p>25) return;
    if(!Number.isFinite(d)) return;
    const line=document.createElement('p');
    line.className='seastate';
    // The model's own valid time goes in the honesty label, and only when the response
    // actually carried one: a label may not state more than the payload did.
    const tm=/T(\d\d):(\d\d)/.exec(String(c.time||''));
    line.setAttribute('title','Forecast sea state, Open-Meteo marine model'
      +(tm?' for '+tm[1]+':'+tm[2]+' GMT':'')+'. Not a measurement.');
    const k=document.createElement('span'); k.className='ss-k'; k.textContent='Forecast';
    line.appendChild(k);
    line.appendChild(document.createTextNode(swell(h)+', '+h.toFixed(1)+' m, '+p.toFixed(1)+' s, from the '+compass(d)));
    const stage=document.querySelector('.opening .stage');
    if(!stage) return;
    stage.appendChild(line);
    if(typeof window.__setSea==='function') window.__setSea(h,p,d);
  }

  // The hour that drives the light, and the header that names it. One value,
  // one source: the scene the shader renders and the word in the header are
  // both read from hourState(), so the header cannot name a light it is not
  // showing. Thresholds are recorded in HANDOFF under "hours".
  function hourState(h){
    if(h>=5&&h<8) return {scene:3,name:'FIRST LIGHT'};
    if(h>=16.5&&h<20) return {scene:0,name:'THE LAST LIGHT'};
    return {scene:2,name:'AFTER DARK'};
  }
  function setHour(h){
    const st=hourState(Number(h));
    window.__hourScene=st.scene;
    const el=document.querySelector('.opening .eyebrow .hour');
    if(el) el.textContent=st.name;
    try{dispatchEvent(new Event('scroll'))}catch(e){}
    return st;
  }
  window.__setHour=setHour;
  // The opening is THE LAST LIGHT always. It used to be chosen by the visitor's clock, which
  // meant a visitor at 09:00 met a night sea under the words AFTER DARK: internally consistent
  // and wrong for the page, because the designed first impression is a light almost nobody
  // would ever see. __setHour stays available for the test harnesses; nothing calls it at load.

  try{
    const ctrl=typeof AbortController!=='undefined'?new AbortController():null;
    let to=0;
    if(ctrl) to=setTimeout(()=>{try{ctrl.abort()}catch(e){}},TIMEOUT);
    fetch(API,{signal:ctrl?ctrl.signal:undefined,credentials:'omit',cache:'no-store'})
      .then(r=>{if(!r.ok) throw 0; return r.json()})
      .then(j=>{if(to) clearTimeout(to); apply(j)})
      .catch(()=>{if(to) clearTimeout(to)});
  }catch(e){}
})();
