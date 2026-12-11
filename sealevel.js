(()=>{const h1=document.querySelector('.opening h1'),off=document.querySelector('#suboff');if(!h1)return;
window.__sealevel=1;
const ss=(a,b,x)=>{const t=Math.min(1,Math.max(0,(x-a)/(b-a)));return t*t*(3-2*t)};
function pitch(s){const storm=ss(.45,1,s)*(1-ss(1.2,2,s)),nightF=ss(1.35,2.1,s)*(1-ss(2.5,3,s)),dawn=ss(2.3,3,s);let p=-.14-.2*storm;p=p+(-.19-p)*nightF;p=p+(-.17-p)*dawn;return p}
function place(){const hy=innerHeight*(1+pitch(window.__scene||0))*.5;const top=h1.getBoundingClientRect().top;h1.style.setProperty('--wl',(hy-top).toFixed(1)+'px')}
place();addEventListener('scroll',place,{passive:true});addEventListener('resize',place);addEventListener('load',place);
if(window.__setHour){const sh=window.__setHour;window.__setHour=function(){const r=sh.apply(this,arguments);place();return r}}
const reduced=matchMedia('(prefers-reduced-motion:reduce)').matches;
if(off&&!reduced){let a=0,last=0;window.__subTimer=setInterval(()=>{if(window.__pauseMotion||document.hidden)return;const r=h1.getBoundingClientRect();if(r.bottom<0||r.top>innerHeight)return;const now=performance.now();if(now-last<70)return;last=now;a=(a+0.55)%20;off.setAttribute('dy',a.toFixed(2))},35)}})();
