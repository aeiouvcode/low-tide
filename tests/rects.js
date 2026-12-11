(function(){
  function run(){
    var out=[];
    var map={h1:'.opening h1',h2w:'.weather .stage h2',pw:'.weather .stage p',ew:'.weather .stage .eyebrow',
             h2n:'.night .stage h2',pn:'.night .stage p',h2d:'.dawn .stage h2',pd:'.dawn .stage p',
             rail:'.rail',mast:'.mast',brand:'.brand',note:'.mast-note',foot:'.dawn footer span'};
    for(var k in map){var e=document.querySelector(map[k]); if(!e){out.push(k+'=none');continue;}
      var r=e.getBoundingClientRect(), c=getComputedStyle(e);
      out.push(k+'=['+Math.round(r.left)+','+Math.round(r.top)+','+Math.round(r.right)+','+Math.round(r.bottom)+']'
        +' fs='+c.fontSize+' lh='+c.lineHeight+' fw='+c.fontWeight);}
    var d=document.createElement('div'); d.id='rects';
    d.textContent=out.join(' | ')+' dpr='+devicePixelRatio+' ih='+innerHeight;
    document.body.appendChild(d);
  }
  if(document.readyState==='complete') run(); else addEventListener('load',run);
})();
