const canvas=document.querySelector('canvas'),gl=canvas.getContext('webgl2',{antialias:false,alpha:false,powerPreference:'high-performance'});
window.__gl=gl;window.onerror=(m,s,l,c)=>{document.body.dataset.error=m+" @ "+l+":"+c};
if(!gl){document.body.classList.add('no-webgl')}else{canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();document.body.classList.add('no-webgl')});
const vertex=`#version 300 es
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0.,1.);}`;
const fragment=`#version 300 es
precision highp float;
uniform vec2 res;uniform float t;uniform float scene;uniform float tg;uniform vec3 sea;
out vec4 frag;
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<5;i++){v+=a*noise(p);p=p*2.03+vec2(19.7,7.3);a*=.5;}return v;}
// THE DETAIL LAYER'S OCTAVE GAIN WAS TRIED HERE AND IS REVERTED at 11:10, with its numbers kept. It was justified by
// the image's spectral slope reading -2.09 to -2.25 against the reference's -1.32 to -0.85, and that reading was an
// ARTEFACT: the captured frames are a 1.62-fold upscale of a 255x567 canvas (applyScale gives base = min(dpr,1.5)*0.62
// = 0.62 at dpr 1) and the reference was measured at its native 68 px/deg against our 12.8. At matched resolution the
// render's slope is -0.87 to -1.29 against the reference's -1.73 to -2.26, so OUR SPECTRUM IS TOO FLAT, NOT TOO RED,
// and this arm moved it the wrong way. tests/fbm-result.txt keeps the numbers, tests/matchedres.txt the correction.
vec3 sunDir;vec3 sunCol;float waveAmp;float choppy;float windSpd;float fogAmt;float cloudCov;float nightF;float rainF;float camH;float camPitch;
void setScene(float s){
  float storm=smoothstep(.45,1.,s)*(1.-smoothstep(1.2,2.,s));
  nightF=smoothstep(1.35,2.1,s)*(1.-smoothstep(2.5,3.,s));
  float dawn=smoothstep(2.3,3.,s);
  rainF=storm;
  vec3 dSun=normalize(vec3(.42,.16,-.9));
  vec3 dStorm=normalize(vec3(.3,.32,-.9));
  vec3 dMoon=normalize(vec3(-.25,.38,-.9));
  vec3 dDawn=normalize(vec3(-.5,.12,-.85));
  if(s<1.)sunDir=normalize(mix(dSun,dStorm,s));
  else if(s<2.)sunDir=normalize(mix(dStorm,dMoon,s-1.));
  else sunDir=normalize(mix(dMoon,dDawn,s-2.));
  vec3 cDusk=vec3(1.,.42,.15)*1.6,cStorm=vec3(.55,.62,.7)*.55,cNight=vec3(.6,.72,1.)*.8,cDawn=vec3(1.,.6,.36)*1.3;
  if(s<1.)sunCol=mix(cDusk,cStorm,s);else if(s<2.)sunCol=mix(cStorm,cNight,s-1.);else sunCol=mix(cNight,cDawn,s-2.);
  waveAmp=mix(.28,1.25,storm);waveAmp=mix(waveAmp,.42,nightF);waveAmp=mix(waveAmp,.16,dawn);
  choppy=mix(1.4,2.6,storm);choppy=mix(choppy,1.2,nightF);choppy=mix(choppy,.7,dawn);
  windSpd=mix(1.,2.2,storm);
  waveAmp*=sea.x;windSpd*=sea.y;
  fogAmt=.16+.30*storm+.12*nightF;
  cloudCov=mix(.34,.86,storm);cloudCov=mix(cloudCov,.28,nightF);cloudCov=mix(cloudCov,.4,dawn);
  // cinematic camera: low and intimate at dusk/night/dawn, high survey in storm
  camH=mix(2.2,5.6,storm);camH=mix(camH,2.6,nightF);camH=mix(camH,1.9,dawn);
  camPitch=mix(-.14,-.34,storm);camPitch=mix(camPitch,-.19,nightF);camPitch=mix(camPitch,-.17,dawn);
  // night: portrait brings the moon down clear of the top-right control; landscape
  // moves it right so its path clears the left-aligned type block. Both blend in
  // with nightF so the light does not jump mid-scroll.
  if(nightF>.01){float pt=1.-smoothstep(.5,.85,res.x/res.y);float land=smoothstep(1.,1.15,res.x/res.y);float k=smoothstep(.35,.75,nightF);sunDir=normalize(vec3(mix(sunDir.x,.236,land*k),sunDir.y-(.05+.11*pt)*k,sunDir.z));}
}
vec3 skyGrad(vec3 d){
  float h=clamp(d.y,-.05,1.);
  vec3 horizonDusk=vec3(.98,.44,.18),zenithDusk=vec3(.10,.16,.28);
  vec3 horizonStorm=vec3(.32,.38,.44),zenithStorm=vec3(.10,.13,.17);
  vec3 horizonNight=vec3(.05,.09,.17),zenithNight=vec3(.012,.02,.05);
  vec3 horizonDawn=vec3(.99,.6,.44),zenithDawn=vec3(.25,.34,.46);
  float s=scene;vec3 hz,zn;
  if(s<1.){hz=mix(horizonDusk,horizonStorm,s);zn=mix(zenithDusk,zenithStorm,s);}
  else if(s<2.){hz=mix(horizonStorm,horizonNight,s-1.);zn=mix(zenithStorm,zenithNight,s-1.);}
  else{hz=mix(horizonNight,horizonDawn,s-2.);zn=mix(zenithNight,zenithDawn,s-2.);}
  float g=pow(1.-max(h,0.),3.5);
  // AZIMUTH. The horizon glow was the same in every direction, which is not a sky: a sunrise is bright toward the
  // sun and dark away from it. This is a correctness fix and it was measured as one - band 1 moved 0.552 to 0.550
  // and the sparsity ratio did not move at all, because this frame spans about 30 degrees either side of a view
  // axis that sits 7 degrees off the sun. Recorded in tests/fresnel-far.txt rather than judged as a lever.
  vec2 dxz=normalize(vec2(d.x,d.z)+vec2(1e-5)),sxz=normalize(vec2(sunDir.x,sunDir.z)+vec2(1e-5));
  float az=clamp(dot(dxz,sxz),-1.,1.);
  float glowAz=.30+.70*pow(.5+.5*az,2.);
  return mix(zn,hz*glowAz,g);
}
vec3 sky(vec3 d,float gls){
  vec3 col=skyGrad(d);
  // A light source, not a shape. No limb step and no banded rings: one super-Gaussian core that is flat
  // at the centre and reaches zero continuously, plus two exponential tails whose widths carry the same
  // gls dependence the old power terms had. The moon gets limb darkening so it reads as a sphere.
  float sd=dot(d,sunDir);
  float ang=acos(clamp(sd,-1.,1.));
  float rr=ang/.0261;
  float core=exp(-pow(max(rr,0.)*1.35,5.));
  float limb=mix(1.,.55+.45*sqrt(max(0.,1.-min(rr,1.)*min(rr,1.))),nightF);
  float halo=exp(-ang/(.055*mix(1.,1.8,gls)))*.55+exp(-ang/(.155*mix(1.,1.6,gls)))*.26;
  col+=sunCol*(core*3.0*limb+halo)*(1.-cloudCov*.9);
  if(d.y>0.015){
    vec2 cp=d.xz/(d.y+.12);
    float cl=fbm(cp*.6+vec2(t*.02*windSpd,0.));
    float cover=smoothstep(1.-cloudCov,1.-cloudCov+.38,cl);
    vec3 cloudCol=mix(skyGrad(d)*.55,vec3(.06,.075,.1),cloudCov*.75);
    cloudCol+=sunCol*pow(max(sd,0.),8.)*.22*(1.-cloudCov*.6);
    float fade=smoothstep(0.015,.14,d.y);
    col=mix(col,cloudCol,cover*.88*fade);
  }
  if(nightF>0.01&&d.y>0.04){
    vec3 sd3=normalize(d);
    vec2 sp=vec2(atan(sd3.x,sd3.z),sd3.y)*160.;
    vec2 cell=floor(sp);vec2 f=fract(sp);
    float h=hash(cell);
    if(h>.975){
      vec2 spos=vec2(hash(cell+3.1),hash(cell+9.7))*.8+.1;
      float dstar=length(f-spos);
      float tw=.55+.45*sin(t*1.5+h*80.);
      col+=vec3(.75,.83,1.)*smoothstep(.09,.01,dstar)*tw*nightF*smoothstep(.04,.2,d.y)*.62;
    }
  }
  if(rainF>0.01){
    float fl=pow(max(0.,sin(t*.53+sin(t*1.7)*.9)),60.);
    col+=vec3(.75,.82,1.)*fl*rainF*.9;
  }
  return col;
}
const int NW=7;
vec2 gDir[NW];float gAmp[NW];float gLen[NW];float gSpd[NW];
void initWaves(){
  gDir[0]=normalize(vec2(.08,-1.));gAmp[0]=1.15;gLen[0]=47.;gSpd[0]=.9;
  gDir[1]=normalize(vec2(.42,-.85));gAmp[1]=.6;gLen[1]=23.;gSpd[1]=1.1;
  gDir[2]=normalize(vec2(-.38,-.9));gAmp[2]=.45;gLen[2]=13.;gSpd[2]=1.28;
  gDir[3]=normalize(vec2(.85,-.5));gAmp[3]=.3;gLen[3]=7.5;gSpd[3]=1.5;
  gDir[4]=normalize(vec2(-.75,-.62));gAmp[4]=.22;gLen[4]=4.9;gSpd[4]=1.72;
  gDir[5]=normalize(vec2(.55,-.8));gAmp[5]=.15;gLen[5]=3.2;gSpd[5]=1.95;
  gDir[6]=normalize(vec2(-.2,-.97));gAmp[6]=.11;gLen[6]=2.2;gSpd[6]=2.25;
  // PER-CHAPTER SPECTRUM. Every chapter shared this one amplitude table, so the four seas differed only by a
  // scalar (waveAmp), a crest-sharpening factor (choppy) and a phase speed (windSpd) - one sea in four colour
  // grades, which is the structural complaint the arc read produced. The storm now carries two groups: a swell
  // at 47 and 23 m, and a local wind sea at 18 and 12 m, paid for out of the swell's share rather than added on
  // top, so the sum of amplitude squares is held at 3.19 against the 3.215 it was and Hs does not fall.
  // Wind sea at 18 and 12 m rather than 4 to 8 m because the LOD term takes a 4.9 m component to 12 per cent of
  // its amplitude by 17 m from the camera, which is inside the bottom of the frame: measured at 2 per cent of the
  // spectrum's power at 7.5/4.9 m against 10 per cent at 18/12 m.
  // Binding component is 12 m at ak 0.356 against the 0.44 deep-water breaking limit; shares by variance are
  // swell 67.4 per cent and wind sea 32.2 per cent; the two peaks are 3.9x apart; the wind-sea group is rotated
  // 25 degrees off the swell so the two do not run as one train. tests/hprobe.py verifies the field carries it.
  float st=smoothstep(.45,1.,scene)*(1.-smoothstep(1.2,2.,scene));
  gLen[2]=mix(13.,18.,st);gLen[3]=mix(7.5,12.,st);
  gAmp[0]=mix(1.15,1.080,st);gAmp[1]=mix(.60,.456,st);gAmp[2]=mix(.45,.600,st);
  gAmp[3]=mix(.30,.544,st);gAmp[4]=mix(.22,.080,st);gAmp[5]=mix(.15,.048,st);gAmp[6]=mix(.11,.024,st);
  if(st>0.001){float ra=st*.44,ca=cos(ra),sa=sin(ra);
    for(int i=2;i<7;i++){vec2 d=gDir[i];gDir[i]=vec2(ca*d.x-sa*d.y,sa*d.x+ca*d.y);}}
}
vec2 rot2(vec2 v,float a){float c=cos(a),s=sin(a);return vec2(c*v.x-s*v.y,s*v.x+c*v.y);}
float waveH(vec2 p){
  float h=0.;float d=length(p);vec2 pr=rot2(p,-sea.z);
  for(int i=0;i<NW;i++){
    float k=6.28318/gLen[i];
    float f=k*dot(gDir[i],pr)-(.131*sqrt(gLen[i]))*k*t*windSpd*3.;
    // the fade floor is 0.12 at any distance; the RAMP was 1.2 to 4.5 wavelengths and is now 3.0 to 20.0. The
    // acceptance for that change is temporal shimmer at the device canvas, 306x680, measured by tests/bobsweep.py:
    // 1.740 -> 1.473 on frame 03 and 3.634 -> 3.203 on frame 05, both lower than the shipped ramp. Flat share is
    // retired as a statistic and its column in that table is diagnostic only - do not re-adopt it from there.
    float lod=smoothstep(gLen[i]*3.0,gLen[i]*20.0,d+gLen[i]);
    h+=gAmp[i]*waveAmp*mix(1.,.30,lod)*sin(f);
  }
  return h;
}
vec3 waveN(vec2 p,float eps){
  float h=waveH(p);
  float hx=waveH(p+vec2(eps,0.));
  float hz=waveH(p+vec2(0.,eps));
  vec3 n=normalize(vec3(h-hx,eps,h-hz));
  float d=length(p);
  float det=smoothstep(150.,30.,d);
  if(det>0.01){
    float e=.5;
    // chop stretched along the crest direction: glints break into dashes, not blobs
    vec2 dq=vec2(p.x*.75,p.y*1.45)*2.2+vec2(0.,-t*1.15);
    float n0=fbm(dq),nx=fbm(dq+vec2(e,0.)),nz=fbm(dq+vec2(0.,e));
    vec2 dq2=vec2(p.x*.45,p.y*.87)*5.5+vec2(t*.35,t*.12);
    float m0=fbm(dq2),mx=fbm(dq2+vec2(e,0.)),mz=fbm(dq2+vec2(0.,e));

    // facet octave: mid-scale, CROSS axis only, ridged so neighbouring facets meet at a crease.
    {
      float K=1.80;
      vec2 dq4=vec2(p.x*K,p.y*K*.35)+vec2(-t*1.40,t*1.80);
      float f0=abs(fbm(dq4)-.5),fx=abs(fbm(dq4+vec2(.3*K,0.))-.5);
      n=normalize(n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det);
    }
    float nearBoost=smoothstep(40.,8.,d);
    float cap=smoothstep(26.,4.,d);
    if(cap>0.01){
      vec2 dq3=vec2(p.x*1.3,p.y*2.1)*9.0+vec2(-t*.9,t*1.7);
      float q0=fbm(dq3),qx=fbm(dq3+vec2(.6,0.)),qz=fbm(dq3+vec2(0.,.6));
      n=normalize(n+vec3(q0-qx,0.,q0-qz)*0.35*cap);
    }
    n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));
  }
  return n;
}
float crestF(vec2 p){
  float e=.6;
  float hx1=waveH(p+vec2(e,0.)),hx0=waveH(p-vec2(e,0.));
  float hz1=waveH(p+vec2(0.,e)),hz0=waveH(p-vec2(0.,e));
  float jxx=(hx1-hx0)/(2.*e),jzz=(hz1-hz0)/(2.*e);
  return clamp(-(jxx+jzz)*.9,0.,1.5);
}
float march(vec3 ro,vec3 rd,out vec3 hit){
  float hi=600.;
  if(rd.y>-0.01&&ro.y>waveAmp*1.6){hit=ro+rd*hi;return -1.;}
  float tmin=(ro.y-waveAmp*1.6)/min(rd.y,-0.001);
  float tm=max(tmin,0.);
  float step_=6.;
  tm+=step_*fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5453)*.7;
  float prevT=tm,prevDh=ro.y+rd.y*tm-waveH(ro.xz+rd.xz*tm);
  if(prevDh<0.){hit=ro+rd*tm;return tm;}
  for(int i=0;i<64;i++){
    float tt=prevT+step_;if(i==0)tt=prevT;
    if(tt>hi)break;
    vec3 p=ro+rd*tt;
    float dh=p.y-waveH(p.xz);
    if(dh<0.){
      float a=prevT,b=tt;
      for(int j=0;j<8;j++){
        float m=(a+b)*.5;
        vec3 mp=ro+rd*m;
        if(mp.y-waveH(mp.xz)<0.)b=m;else a=m;
      }
      hit=ro+rd*a;return a;
    }
    prevT=tt;prevDh=dh;
    step_=min(step_*1.07,26.);
  }
  hit=ro+rd*hi;return -1.;
}
void main(){
  initWaves();setScene(scene);
  vec2 uv=(gl_FragCoord.xy*2.-res)/res.y;
  float bob=waveH(vec2(0.,0.))*.3;
  vec3 ro=vec3(0.,camH+waveAmp*1.2+bob,0.);
  float yaw=sin(t*.09)*.02;
  mat2 rot=mat2(cos(yaw),-sin(yaw),sin(yaw),cos(yaw));
  // portrait: pan the camera so the chapter's light stays in frame (the sun is the subject)
  float portrait=1.-smoothstep(.5,.85,res.x/res.y);
  float lightU=-1.6*sunDir.x/sunDir.z*(1.-0.15*nightF);
  // night: pan a fifth of the frame so the moon and its path sit off centre instead of balanced.
  float nightPan=-.40*res.x/res.y*smoothstep(.35,.75,nightF)*portrait;
  vec3 rd=normalize(vec3(uv.x+mix(0.,lightU-.5*res.x/res.y,portrait)+nightPan,uv.y+camPitch,-1.6));
  rd.xz=rot*rd.xz;
  vec3 col;vec3 hit;
  float dist=march(ro,rd,hit);
  if(dist<0.){
    col=sky(rd,0.);
  }else{
    vec3 n=waveN(hit.xz,.35);
    vec3 r=reflect(rd,n);
    r.y=abs(r.y);
    float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);
    float rough=smoothstep(40.,240.,length(hit.xz));
    vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));
    float crest=crestF(hit.xz);
    vec3 deep=mix(vec3(.012,.09,.11),vec3(.004,.03,.05),nightF);
    vec3 shallow=mix(vec3(.03,.22,.24),vec3(.008,.06,.1),nightF);
    float sss=pow(max(dot(rd,sunDir),0.),6.)*clamp(crest-.3,0.,1.)*smoothstep(6.,22.,dist);
    // THE BODY SCALE, shipped on the parent's go at 10:20. The body is the water's own diffuse colour, and at
    // these constants it implies an albedo of 0.28 to 0.69 of the horizon sky where deep clear water is 0.02 to
    // 0.10. 0.16 is the scale that puts it at an albedo of 0.05 to 0.10, not the scale that puts band 5 on the
    // reference: band 5 goes 1.95 to 1.10 of it and band 3 lands at 0.68. tests/body-magnitude.txt.
    vec3 body=mix(deep,shallow,clamp(crest*.8,0.,1.))*0.16;
    body+=mix(sunCol,vec3(.05,.35,.3),.55)*sss*.3*(1.-nightF*.6);
    vec3 hv=normalize(sunDir-rd);
    // THE SPECULAR EXPONENT, taken on the parent's word at 10:35. 1200/240 -> 4000/800, gain untouched, the second lobe
    // untouched. Measured at native resolution: bright population -54.5 per cent, bright CORE WIDTH -9.7 (5.64 to 5.09
    // degrees), CV -11.7 to -31.2 per cent in every band, level -3.6 to -20.9, and the level cost moves bands 2, 3 and 4
    // TOWARD the reference. The width did not move, which is the finding: the region's extent is set by the facet slope
    // distribution, not by the exponent. tests/specular-arm.txt.
    float spec=pow(max(dot(n,hv),0.),mix(4000.,800.,rough))*mix(3.,.35,rough)+pow(max(dot(n,hv),0.),240.)*.10;
    col=mix(body,refl,fres);
    // THE SPIKE ARM, shipped 10:02 on the parent's word: the bump's peak 2.6 -> 4.5, one parameter on one term.
  // Band 2 goes 0.0291 -> 0.0351 of the frame (0.70 -> 0.92 of the reference), band 3 +18.6 per cent, band 1 +0.5,
  // bands 4 to 10 by exactly nothing. It does NOT lower the far band - bandBump reads 1.00 above 30 m - so band 1 is
  // still 11 times the reference and that is a separate lever. tests/distance-axis.txt.
  float bandBump=mix(1.,4.5,smoothstep(16.,22.,dist)*smoothstep(40.,30.,dist));
  // ARM N IS OUT, on the parent's reversal at 09:57 and on the surviving statistic. N was accepted at 09:05 on the
  // self-normalised k-share, where the reference's bottom three tenths read 0.0003/0/0; on absolute linear luminance
  // above 0.25 the reference carries 0.0054, 0.0057 and 0.0033 in bands 6, 7 and 8, and N held ours at 0.0000 in all
  // three. Removing it puts bands 2 to 8 inside 0.55 to 1.83 of the reference's share, leaves band 1 unmoved at 11.2
  // times it because the ramp reads 1.000 at 48.8 m, and moves the median luminance by under 4 per cent in every band -
  // the flecks return as contrast, not as a brighter wash. tests/fleck-shape.txt, tests/reference-profile.txt.
  col+=sunCol*spec*bandBump*(1.-cloudCov*.5);
    float foamMask=fbm(hit.xz*.3+vec2(t*.1,0.))*.75+fbm(hit.xz*.09+vec2(0.,t*.05))*.6;
    float foam=smoothstep(.55,1.35,crest+foamMask*.4);
    foam*=smoothstep(.34,.66,foamMask+crest*.22);
    foam*=mix(.5,1.,smoothstep(150.,35.,length(hit.xz)));
    vec2 tp=hit.xz-vec2(.08,-1.)*2.2;
    float trail=crestF(tp)*smoothstep(.45,.85,fbm(tp*vec2(1.1,.3)+vec2(0.,t*.3)))*smoothstep(4.,14.,dist);
    foam+=clamp(trail,0.,1.)*.5;
    foam=clamp(foam,0.,1.)*(.5+choppy*.2);
    vec3 foamBase=mix(vec3(.86,.9,.92),vec3(.42,.5,.58),nightF);
    vec3 foamCol=foamBase*(skyGrad(normalize(vec3(0.,1.,.2)))*1.6+.28)+sunCol*.06;
    foamCol=max(foamCol,col*1.25);
    col=mix(col,foamCol,foam*.8);
    col+=vec3(.020,.028,.033)*(.55+.45*n.y)*smoothstep(60.,4.,dist)*(1.-nightF*.45);

    float rake=smoothstep(60.,3.,dist);
    if(rake>0.01){
      vec3 Lr=normalize(vec3(sunDir.x,.17,sunDir.z));
      float sl=dot(n,Lr)-Lr.y;
      vec2 hd=normalize(hit.xz+vec2(1e-4)), sd2=normalize(sunDir.xz+vec2(1e-4));
      float offPath=smoothstep(0.,.45,abs(hd.x*sd2.y-hd.y*sd2.x));
      col+=sunCol*clamp(sl,-.35,.35)*(0.24+0.26*offPath)*rake*(1.-nightF*.7)*(1.-cloudCov*.45);
    }
    float fog=1.-exp(-dist*.004*(1.+fogAmt*6.));
    vec3 fogCol=skyGrad(normalize(vec3(rd.x,.02,rd.z)));
    col=mix(col,fogCol,clamp(fog,0.,1.));
  }
  col=col/(1.+col*.22);
  col=pow(max(col,0.),vec3(.9));
  vec2 q=gl_FragCoord.xy/res;
  float vig=1.-.22*pow(length(q-.5)*1.25,2.4);
  col*=vig;
  float gr=(hash(gl_FragCoord.xy+floor(tg*11.))-.5)*.014;
    // DO NOT ADD AN OUTPUT ENCODE HERE. THIS IS DELIBERATE, AND IT WAS TESTED AND REVERTED ON 2026-12-15.
  // The renderer writes TONE-MAPPED LINEAR values to an UNTAGGED framebuffer and the browser displays them as sRGB.
  // tests/floorcal.py measures that exactly: five constants written at 0.05/0.10/0.20/0.40/0.80 come back at
  // 13/26/51/102/204, mean error 0.0006 against identity and 0.2200 against the sRGB encode.
  // THE GRADE WAS AUTHORED AGAINST THAT DISPLAY. Every constant here - horizon, zenith, deep and shallow water, the
  // tone map's knee - was chosen by eye in this pipeline, so the pipeline defines the intent and there is no outside
  // standard it is failing. An sRGB encode was added on 2026-12-15 and reverted the same hour: it took the water's
  // mean from 44.08 to 109.25 against a reference of 51.32 (14 per cent below to 2.1 times above) and turned a deep
  // orange sunset over dark water into pale peach over pale blue-white. tests/output-encode.txt has both tables and
  // the pair, /downloads/pair-encode-2026-12-15.png has the picture.
  // THE ONE ASSUMPTION THIS RESTS ON, unverified: an untagged canvas is interpreted as sRGB by the browsers we have,
  // and that is a convention rather than a guarantee. A browser or display that treated the buffer as linear would
  // shift the look by the same factor the encode produced. Device tests are parked; this is named, not solved.
  frag=vec4(col+gr,1.);
}`;
function compile(type,src){let s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)){document.body.classList.add('no-webgl');throw Error(gl.getShaderInfoLog(s))}return s}
let program=gl.createProgram();gl.attachShader(program,compile(gl.VERTEX_SHADER,vertex));gl.attachShader(program,compile(gl.FRAGMENT_SHADER,fragment));gl.linkProgram(program);
if(!gl.getProgramParameter(program,gl.LINK_STATUS)){document.body.classList.add('no-webgl');throw Error(gl.getProgramInfoLog(program))}
gl.useProgram(program);
let uRes=gl.getUniformLocation(program,'res'),uT=gl.getUniformLocation(program,'t'),uScene=gl.getUniformLocation(program,'scene'),uTg=gl.getUniformLocation(program,'tg');
let uSea=gl.getUniformLocation(program,'sea');gl.uniform3f(uSea,1.,1.,0.);
window.__setSea=function(h,p,d){
  let x=Math.max(.7,Math.min(1.6,.6+.4*h));
  let y=Math.max(.6,Math.min(1.5,10/p));
  let a=Math.max(-.35,Math.min(.35,(((d-289)+540)%360-180)*Math.PI/180));
  gl.uniform3f(uSea,x,y,a);
};
let frame=0,elapsed=0,last=0;
let qScale=1;
function applyScale(){let base=Math.min(devicePixelRatio||1,1.5)*(innerWidth>700?.5:.62);let scale=Math.min(.85,Math.max(.35,base*qScale));canvas.width=Math.max(1,Math.floor(innerWidth*scale));canvas.height=Math.max(1,Math.floor(innerHeight*scale));gl.viewport(0,0,canvas.width,canvas.height);gl.uniform2f(uRes,canvas.width,canvas.height);window.__renderScale=scale}
function resize(){applyScale()}
addEventListener('resize',resize);resize();
let adaptT0=0,adaptF0=0;
function animate(now){if(!last)last=now;let dt=Math.min(.05,(now-last)/1000);last=now;
 // A pause STOPS THE LOOP: no draw, no frame counted, no adaptation. Pausing used to keep drawing and
 // keep adapting, so it cost the same GPU time as running and the sea came back at a lower render
 // scale than it left at. One frame is always drawn first, so a page that starts paused
 // (prefers-reduced-motion) is not left blank.
 if(window.__pauseMotion&&frame>0){requestAnimationFrame(animate);return}
 if(!window.__pauseMotion)elapsed+=dt;gl.uniform1f(uT,(window.__t||0)+elapsed+10.);gl.uniform1f(uTg,now/1000.);gl.uniform1f(uScene,window.__scene||0);gl.drawArrays(gl.TRIANGLES,0,3);frame++;
if(!adaptT0){adaptT0=now;adaptF0=frame}
let win=(now-adaptT0)/1000;
if(win>2.5&&frame-adaptF0>20){let fps=(frame-adaptF0)/win;window.__fps=fps;
  if(fps<24&&qScale>.42){qScale*=.8;applyScale()}else if(fps>45&&qScale<1.7){qScale*=1.12;applyScale()}
  adaptT0=now;adaptF0=frame}
requestAnimationFrame(animate)}
requestAnimationFrame(animate);window.__scene=0;window.__probe={gl:gl.getParameter(gl.VERSION),renderer:gl.getParameter(gl.RENDERER),get frames(){return frame},get elapsed(){return elapsed},get fps(){return window.__fps},get scale(){return window.__renderScale}};
}
