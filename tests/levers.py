"""levers: capture an arm defined by a LIST of shader patches, on the pinned clock.

WHY NOT tcap.py. tcap takes one anchor/replacement pair; the lagged-sky arm needs
four edits (declare the sky's time variable, use it inside sky(), seed it with the
true time in main, and set it back only around the reflection call). Rather than
weaken the arm to one line, this file applies a list in order, each anchored, each
asserted present and non-empty, and then uses tcap's own page construction,
pinned-clock capture and distinctness assertion so the frames stay comparable.

  python3 tests/levers.py <arm> <k_from> <k_to>
"""
import os, sys, time, hashlib
sys.path.insert(0, '/downloads/lt57/tests')
import tcap, cdp

OLD_FRES = 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),5.);'
OLD_ROUGH = 'float rough=smoothstep(40.,240.,length(hit.xz));'
OLD_REFL = 'vec3 refl=sky(r,rough)*mix(1.,.72,smoothstep(24.,7.,dist));'
SKY_DECL = ('uniform vec2 res;uniform float t;', 'uniform vec2 res;uniform float t;float tSky;')
SKY_USE = ('vec2(t*.02*windSpd,0.)', 'vec2(tSky*.02*windSpd,0.)')
SKY_SEED = ('void main(){\n  initWaves();setScene(scene);',
            'void main(){tSky=t;\n  initWaves();setScene(scene);')

def lag(L):
    return [SKY_DECL, SKY_USE, SKY_SEED,
            (OLD_REFL, 'tSky=t-%s;' % L + OLD_REFL)]

OCTAMP = 'n=normalize(n+vec3(q0-qx,0.,q0-qz)*0.35*cap);'
SLOPE = 'n=normalize(n+vec3((n0-nx)*.16+(m0-mx)*.10,0.,(n0-nz)*.16+(m0-mz)*.10)*det*(1.+nearBoost*.9));'
PROBE = 'col=mix(body,refl,fres);'
MIX = 'col=mix(body,refl,fres);'
RAKE = 'col+=sunCol*clamp(sl,-.35,.35)*(0.24+0.26*offPath)*rake*(1.-nightF*.7)*(1.-cloudCov*.45);'
PAN = 'lightU-.5*res.x/res.y'
CHOP = 'vec2 dq2=vec2(p.x*.45,p.y*.87)*5.5+vec2(t*.35,t*.12);'
OCT = 'vec2 dq3=vec2(p.x*1.3,p.y*2.1)*9.0+vec2(-t*.9,t*1.7);'
AMP = 'n=normalize(n+vec3(q0-qx,0.,q0-qz)*0.35*cap);'
EPS = 'float q0=fbm(dq3),qx=fbm(dq3+vec2(.6,0.)),qz=fbm(dq3+vec2(0.,.6));'
SPEC = 'float spec=pow(max(dot(n,hv),0.),mix(4000.,800.,rough))*mix(3.,.35,rough)+pow(max(dot(n,hv),0.),240.)*.10;'
def sl(a, b):
    """The slope-amplitude arm: the main normal perturbation's two coefficients scaled."""
    return (SLOPE, SLOPE.replace('*.16+', '*%s+' % a).replace('*.10,0.', '*%s,0.' % b))


def tail(k, pw=1.4):
    return (OCTAMP, 'float sq=.35*cap;vec2 dv=vec2(q0-qx,q0-qz);'
            'dv=sign(dv)*pow(abs(dv),vec2(%s))*%s;'
            'n=normalize(n+vec3(dv.x,0.,dv.y)*sq);' % (pw, k))
def slopeTail(k, pw=1.4, kz=None):
    kz = k if kz is None else kz
    """Tail-stretch the TOTAL horizontal normal, then renormalise. The octave-only version
    (tail()) moved the near slope sd by 3 per cent, because the octave is a small addend on
    top of the .96/.60 slope term - so the transform has to act on the sum."""
    base = sl('.96', '.60')[1]  # the REPLACEMENT, not the anchor
    return (SLOPE, base + 'n.x=sign(n.x)*pow(abs(n.x),PWPW)*KVAL;'
            'n.z=sign(n.z)*pow(abs(n.z),PWPW)*KZ;n=normalize(n);'
            .replace('PWPW', str(pw)).replace('KVAL', str(k)).replace('KZ', str(kz)))
SDPROBE = 'col=vec3(clamp(.5+n.x,0.,1.),clamp(.5+n.z,0.,1.),.5);'
# HALF-GAIN PROBE: the tail transforms push n.x past +-0.5 at k=1, and the first probe clamped there, which
# UNDERESTIMATES sd exactly where the tail lives. Gain 0.5 doubles the headroom; decode as (pix/255-0.5)/0.5.
FDBG = ('vec3 waveN(vec2 p,float eps){', 'float facetDbg=0.;\nvec3 waveN(vec2 p,float eps){')
FDSET = ('n=normalize(n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det);',
         'facetDbg=abs(f0-fx)*det;' + 'n=normalize(n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det);')
SDPROBE2 = 'col=vec3(clamp(.5+n.x*.5,0.,1.),clamp(.5+n.z*.5,0.,1.),.5);'

ARMS = {
    'f3':   [(OLD_FRES, 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),3.);')],
    'f8':   [(OLD_FRES, 'float fres=.02+.98*pow(1.-max(dot(-rd,n),0.),8.);')],
    'r120': [(OLD_ROUGH, 'float rough=smoothstep(40.,120.,length(hit.xz));')],
    'r480': [(OLD_ROUGH, 'float rough=smoothstep(40.,480.,length(hit.xz));')],
    'l035': lag('.35'),
    'l070': lag('.70'),
    # DECOUPLED SPECULAR: exponent alone, then intensity alone, the other held at its shipped form.
    'e05':  [(SPEC, SPEC.replace('mix(4000.,800.,rough)', 'mix(2000.,400.,rough)'))],
    'e2':   [(SPEC, SPEC.replace('mix(4000.,800.,rough)', 'mix(8000.,1600.,rough)'))],
    'i05':  [(SPEC, SPEC.replace('*mix(3.,.35,rough)', '*mix(3.,.35,rough)*.5'))],
    'i2':   [(SPEC, SPEC.replace('*mix(3.,.35,rough)', '*mix(3.,.35,rough)*2.'))],
    # THE COMBINATION: e05's exponent with i2's weight. Pre-registered additive prediction in decoupled.txt.
    'e05i2':[(SPEC, SPEC.replace('mix(4000.,800.,rough)', 'mix(2000.,400.,rough)')
                        .replace('*mix(3.,.35,rough)', '*mix(3.,.35,rough)*2.'))],
    # NEAR-FIELD GLINT FREQUENCY: the highest octave's spatial scale, guarded by cap=smoothstep(26,4,d) so it acts
    # only in the near water. Frequency x8 is the linear-dimension ratio the footprint target asks for.
    'fq8':  [(OCT, OCT.replace('*9.0+', '*72.0+'))],
    # THE PAIR: frequency x8 with the finite-difference spacing scaled to match, so raising the frequency does not
    # also change the derivative's amplitude - the confound that sank fq8. Then the same pair with the octave's
    # amplitude raised, to test whether amplitude is a dial once the spacing is right.
    'fq8e': [(OCT, OCT.replace('*9.0+', '*72.0+')),
             (EPS, EPS.replace('vec2(.6,0.)', 'vec2(.075,0.)').replace('vec2(0.,.6)', 'vec2(0.,.075)'))],
    'fq3':  [(OCT, OCT.replace('*9.0+', '*27.0+'))],
    # CONCENTRATION ARM: the chop along the crest, one octave up (5.5 -> 22.0), which adds structure INSIDE the
    # bright clump rather than finer structure everywhere. Aimed at top-1 share, per the characterisation.
    'ch22': [(CHOP, CHOP.replace('*5.5+', '*22.0+'))],
    # OWNERSHIP DIAGNOSTIC: the specular lobe removed entirely. If the near clump survives, it is not the lobe.
    'nospec': [(SPEC, 'float spec=0.;')],
    # OWNERSHIP: which path carries the bright near area. The reflection mix replaced by the body, then the rake
    # term removed. The gate's own positive control already builds a "reflection off" variant, so this is the same
    # ablation the gate proves is distinguishable.
    'norefl': [(MIX, 'col=body;')],
    # THE LOBE PROBE: writes a binary indicator of whether the normal lies inside the specular lobe, so the lobe
    # fraction is countable directly instead of inferred from a beauty frame. step(cos_half_angle, dot(n,hv)).
    # cos 0.99970 ~ a 1.4 degree half-angle (exponent ~4000); cos 0.99875 ~ a 2.9 degree half-angle (~800).
    'p4s':   [(PROBE, 'col=vec3(step(0.99970,max(dot(n,hv),0.)));')],
    'p8s':   [(PROBE, 'col=vec3(step(0.99875,max(dot(n,hv),0.)));')],
    'p4a05': [(PROBE, 'col=vec3(step(0.99970,max(dot(n,hv),0.)));'), sl('.08','.05')],
    'p4a2':  [(PROBE, 'col=vec3(step(0.99970,max(dot(n,hv),0.)));'), sl('.32','.20')],
    # THE SWEEP ARMS themselves.
    'amp05': [sl('.08','.05')],
    'amp2':  [sl('.32','.20')],
    'amp3':  [sl('.48','.30')],
    'amp6':  [sl('.96','.60')],
    # THE FREQUENCY AXIS ON TOP OF amp6, since amplitude saturates the count at 18 against the reference's 54.
    'a6f3':  [sl('.96','.60'), (OCT, OCT.replace('*9.0+', '*27.0+'))],
    'a6ch':  [sl('.96','.60'), (CHOP, CHOP.replace('*5.5+', '*22.0+'))],
    'a6fc':  [sl('.96','.60'), (OCT, OCT.replace('*9.0+', '*27.0+')), (CHOP, CHOP.replace('*5.5+', '*22.0+'))],
    # SPATIALLY VARYING ROUGHNESS: the octave's amplitude modulated by a low-frequency field, so some patches stay
    # smooth enough to glint in one piece while others break into specks. amp6 base, since amp6 had the largest tail.
    'spat':  [sl('.96','.60'), (OCTAMP, 'n=normalize(n+vec3(q0-qx,0.,q0-qz)*0.35*(0.35+1.3*fbm(p*.06))*cap);')],
    'spat2': [sl('.96','.60'), (OCTAMP, 'n=normalize(n+vec3(q0-qx,0.,q0-qz)*0.35*(0.35+1.3*fbm(p*.25))*cap);')],
    # SLOPE-TAIL ARM (pre-registered 18 Dec 07:02): the near octave's contribution through a monotone
    # tail-stretching transform, sign(x)*|x|^1.4, then rescaled by k to restore the field's original sd.
    # 'tail1' is the k=1 probe arm; k is solved from the sd probe and written back as 'tail'.
    'tail1': [sl('.96','.60'), tail(1.0)],
    'sdb':   [(PROBE, SDPROBE)],
    'sdt':   [(PROBE, SDPROBE), tail(1.0)],
    'tsl1':  [slopeTail(1.0)],
    # k solved from the sd probe: k=1 gave sd 1.3271x the amp6 base, so k = 1/1.3271 = 0.7535 restores the sd.
    'tail':  [slopeTail(0.7535)],
    'sdv':   [(PROBE, SDPROBE), slopeTail(0.7535)],
    # per-axis k solved from the probe: the transform is not linear in k once the normal is renormalised, so
    # x and z are solved separately. sd_x 1.1449 at k=0.7535 -> kx 0.58; sd_z 1.0195 -> kz 0.726.
    'sdv2':  [(PROBE, SDPROBE), slopeTail(0.58, kz=0.726)],
    'sdv3':  [(PROBE, SDPROBE), slopeTail(0.643, kz=0.732)],
    'tail2': [slopeTail(0.643, kz=0.732)],
    'sdt2':  [(PROBE, SDPROBE), slopeTail(1.0)],
    # TAIL-EXPONENT SWEEP (pre-registered 18 Dec 07:08): p=1.1/1.2/1.3 at sd proven fixed. First pass at k=1 to
    # solve each k from the sd probe, since the transform is not linear in k once the normal is renormalised.
    'sb2':   [(PROBE, SDPROBE2)],
    'pr11b': [(PROBE, SDPROBE2), slopeTail(1.0, pw=1.1)],
    'pr12b': [(PROBE, SDPROBE2), slopeTail(1.0, pw=1.2)],
    'pr13b': [(PROBE, SDPROBE2), slopeTail(1.0, pw=1.3)],
    'v11':   [(PROBE, SDPROBE2), slopeTail(0.5078, pw=1.1, kz=0.7096)],
    'v12':   [(PROBE, SDPROBE2), slopeTail(0.5579, pw=1.2, kz=0.7567)],
    'v13':   [(PROBE, SDPROBE2), slopeTail(0.6091, pw=1.3, kz=0.8065)],
    'v11b':  [(PROBE, SDPROBE2), slopeTail(0.4272, pw=1.1, kz=0.6781)],
    'v12b':  [(PROBE, SDPROBE2), slopeTail(0.4755, pw=1.2, kz=0.7240)],
    'v13b':  [(PROBE, SDPROBE2), slopeTail(0.5252, pw=1.3, kz=0.7733)],
    'v11c':  [(PROBE, SDPROBE2), slopeTail(0.4134, pw=1.1, kz=0.6776)],
    'v12c':  [(PROBE, SDPROBE2), slopeTail(0.4643, pw=1.2, kz=0.7240)],
    'v13c':  [(PROBE, SDPROBE2), slopeTail(0.5180, pw=1.3, kz=0.7750)],
    't11c':  [slopeTail(0.4134, pw=1.1, kz=0.6776)],
    't12c':  [slopeTail(0.4643, pw=1.2, kz=0.7240)],
    't13c':  [slopeTail(0.5180, pw=1.3, kz=0.7750)],
    't11b':  [slopeTail(0.4272, pw=1.1, kz=0.6781)],
    't12b':  [slopeTail(0.4755, pw=1.2, kz=0.7240)],
    't13b':  [slopeTail(0.5252, pw=1.3, kz=0.7733)],
    't11':   [slopeTail(0.5078, pw=1.1, kz=0.7096)],
    't12':   [slopeTail(0.5579, pw=1.2, kz=0.7567)],
    't13':   [slopeTail(0.6091, pw=1.3, kz=0.8065)],
    'pr11':  [(PROBE, SDPROBE), slopeTail(1.0, pw=1.1)],
    'pr12':  [(PROBE, SDPROBE), slopeTail(1.0, pw=1.2)],
    'pr13':  [(PROBE, SDPROBE), slopeTail(1.0, pw=1.3)],
    # FACET-MODEL ARM (pre-registered 18 Dec 07:21): the ridged facet octave made FINER, K 1.80 -> 3.60, with the
    # finite-difference spacing scaled to match (.3*K in dq4 units -> .3) so the facet's slope amplitude is held
    # while its SIZE halves - the pair-change discipline fq8 taught, applied to the facet term rather than the octave.
    'fc2':   [('float K=1.80;', 'float K=3.60;'), ('.3*K,0.', '.3,0.')],
    'clamp': [(SLOPE, sl('.96','.60')[1].replace(
                  'n=normalize(n+vec3((n0-nx)*.96+(m0-mx)*.60,0.,(n0-nz)*.96+(m0-mz)*.60)*det*(1.+nearBoost*.9));',
                  '{vec3 v=n+vec3((n0-nx)*.96+(m0-mx)*.60,0.,(n0-nz)*.96+(m0-mz)*.60)*det*(1.+nearBoost*.9);'
                  'float L=length(v);n=L>1e-6?v/L:vec3(0.,1.,0.);}')),
              (OCTAMP, '{vec3 v=n+vec3(q0-qx,0.,q0-qz)*0.35*cap;float L=length(v);n=L>1e-6?v/L:vec3(0.,1.,0.);}'),
              ('n=normalize(n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det);',
               '{vec3 v=n+vec3((f0-fx)*1.0*(1.-0.9*nightF),0.,0.)*det;float L=length(v);n=L>1e-6?v/L:vec3(0.,1.,0.);}')],
    # FACET PROBE (pre-registered 18 Dec 07:21, owed since): the facet term's own contribution to luminance,
    # |f0-fx|*det, on the baseline and on the fc2 arm. Gain 8: |f0-fx| runs to about .1 and the probe must not
    # clamp where the facet is strongest (rule 11).
    'fdb':   [FDBG, FDSET, (PROBE, 'col=vec3(clamp(facetDbg*8.,0.,1.));')],
    'fdc':   [('float K=1.80;', 'float K=3.60;'), ('.3*K,0.', '.3,0.'),
              FDBG, FDSET, (PROBE, 'col=vec3(clamp(facetDbg*8.,0.,1.));')],
    # BLACK-WINDOW PROBES: which term dies at the dark phase. Each is captured over t=2..5, which contains the
    # dark window at t=3, and the t=3 frame is the one that matters.
    'pbody': [(PROBE, 'col=body;')],
    'prefl': [(PROBE, 'col=refl;')],
    'pspec': [(PROBE, 'col=vec3(clamp(spec*.3,0.,1.));')],
    # SAME-BUILD SECOND CAPTURE, for the session-noise measurement: identical patches to amp6, different tag.
    'amp6b': [sl('.96','.60')],
    # FACET SETTING SEARCH (pre-registered in decoupled.txt 18 Dec 12:52): K 2.40 and 3.00, spacing .3 in dq4
    # units as for fc2, judged paired against amp6 on small population, peak and black rate.
    'fc24':  [('float K=1.80;', 'float K=2.40;'), ('.3*K,0.', '.3,0.')],
    'fc30':  [('float K=1.80;', 'float K=3.00;'), ('.3*K,0.', '.3,0.')],
    # FLOOR TEST (18 Dec 12:55): specular lobe AND reflection both removed, so what remains is the near water's
    # diffuse/ambient floor. If the near quarter is ~0.005 L with both gone, the floor is absent and the black
    # state is explained: the near water is glint-only.
    'nofloor': [(SPEC, 'float spec=0.;'), (MIX, 'col=body;')],
    # FLOOR ARM (pre-registered 18 Dec 12:56): a steady ambient floor of 0.012 L gated to the near water by the
    # same distance the shader already uses, added to the composite. The reference's diffuse near water is 0.0122.
    'floor':  [(MIX, 'col=mix(body,refl,fres)+vec3(.012*smoothstep(26.,4.,length(hit.xz)));')],
    # TONEMAP PROBE (18 Dec 12:57): pre-tonemap luminance in R, post-tonemap luminance in G, same pixel, gain 10.
    # Answers whether the near water's frame-to-frame flip is created by the tonemap or is in the shading.
    'tmap':  [('col=col/(1.+col*.22);', 'float preL=dot(col,vec3(.2126,.7152,.0722));col=col/(1.+col*.22);'),
              ('col=pow(max(col,0.),vec3(.9));',
               'col=pow(max(col,0.),vec3(.9));'
               'col=vec3(clamp(preL*10.,0.,1.),clamp(dot(col,vec3(.2126,.7152,.0722))*10.,0.,1.),0.);')],
    # LAND-CHECK (18 Dec 12:59): does the floor term reach the output at all? The term is computed exactly as in
    # the floor arm and written to R (gain 10); the frame's pre-tonemap luminance goes to G so the session's
    # regime is recorded with it.
    'fland': [('void main(){\n  initWaves();setScene(scene);', 'float floorDbg=0.;\nvoid main(){\n  initWaves();setScene(scene);'),
              (MIX, 'floorDbg=.012*smoothstep(26.,4.,length(hit.xz));col=mix(body,refl,fres)+vec3(floorDbg);'),
              ('col=col/(1.+col*.22);', 'float preL=dot(col,vec3(.2126,.7152,.0722));col=col/(1.+col*.22);'),
              ('col=pow(max(col,0.),vec3(.9));',
               'col=pow(max(col,0.),vec3(.9));col=vec3(clamp(floorDbg*10.,0.,1.),clamp(preL*10.,0.,1.),0.);')],
    # FLOOR + POST LUMINANCE IN ONE FRAME: R = the floor term, G = the POST-tonemap luminance of the same pixel,
    # so the floor's effect on the final image is measured inside one frame instead of across two arms.
    'fland2': [('void main(){\n  initWaves();setScene(scene);', 'float floorDbg=0.;\nvoid main(){\n  initWaves();setScene(scene);'),
               (MIX, 'floorDbg=.012*smoothstep(26.,4.,length(hit.xz));col=mix(body,refl,fres)+vec3(floorDbg);'),
               ('col=pow(max(col,0.),vec3(.9));',
                'col=pow(max(col,0.),vec3(.9));col=vec3(clamp(floorDbg*10.,0.,1.),clamp(dot(col,vec3(.2126,.7152,.0722))*10.,0.,1.),0.);')],
    # GEOMETRIC-NORMAL FLOOR (pre-registered 18 Dec 13:01): a diffuse term on the WAVE field's own normal (saved
    # before the detail blocks perturb it), modulating between .55 and 1.0 so the detail can shade it but can never
    # take it to zero. Sized for a post-tonemap target of 0.0122, i.e. .008 pre-tonemap.
    # FIXED 18 Dec 13:05: the global was first declared before main, i.e. AFTER waveN's definition, so the shader
    # failed to compile and sixteen byte-identical frames were measured as a perfectly steady floor. It is declared
    # before waveN now. This is rule 7's exact failure and paired.py did not enforce it - it does now.
    'geo':   [('vec3 waveN(vec2 p,float eps){', 'vec3 nGeo=vec3(0.,1.,0.);\nvec3 waveN(vec2 p,float eps){'),
              ('vec3 n=normalize(vec3(h-hx,eps,h-hz));', 'vec3 n=normalize(vec3(h-hx,eps,h-hz));nGeo=n;'),
              (MIX, 'col=mix(body,refl,fres)+vec3(.008*(.55+.45*nGeo.y)*smoothstep(26.,4.,length(hit.xz)));')],
    # ZERO-FLOOR CONTROL (18 Dec 18:43): the geo arm with its floor coefficient set to zero, so the only difference
    # from amp6 is the nGeo save and the rewritten mix line. If the glint stays dead with the floor at zero, the arm
    # rewired the glint; if it returns, the floor suppresses it.
    'geo0':  [('vec3 waveN(vec2 p,float eps){', 'vec3 nGeo=vec3(0.,1.,0.);\nvec3 waveN(vec2 p,float eps){'),
              ('vec3 n=normalize(vec3(h-hx,eps,h-hz));', 'vec3 n=normalize(vec3(h-hx,eps,h-hz));nGeo=n;'),
              (MIX, 'col=mix(body,refl,fres)+vec3(0.*(.55+.45*nGeo.y)*smoothstep(26.,4.,length(hit.xz)));')],
    # DECOMPOSITION OF THE geo0 REWIRING (19 Dec 00:47): the two halves separately, because geo0 kills the glint
    # with its floor at zero and one of these two patches is why.
    'ngeo':  [('vec3 waveN(vec2 p,float eps){', 'vec3 nGeo=vec3(0.,1.,0.);\nvec3 waveN(vec2 p,float eps){'),
              ('vec3 n=normalize(vec3(h-hx,eps,h-hz));', 'vec3 n=normalize(vec3(h-hx,eps,h-hz));nGeo=n;')],
    'mixz':  [(MIX, 'col=mix(body,refl,fres)+vec3(0.*smoothstep(26.,4.,length(hit.xz)));')],
    # NO-OP CONTROL (19 Dec 00:48): a COMMENT appended to the mix line. It cannot change any value; if the glint dies
    # anyway, the near glint is a property of one particular compilation rather than of the scene.
    'cmt':   [(MIX, 'col=mix(body,refl,fres);/*noop*/')],
    # SECOND NO-OP CONTROL (19 Dec 00:49): a different comment, to check the effect is 'any patch' rather than
    # 'this patch'.
    'cmt2':  [(MIX, 'col=mix(body,refl,fres);/*noop2*/')],
    # DISTANCE PROBE (19 Dec 00:52): length(hit.xz)/200 written to R, to find where the near quarter actually sits and
    # whether the floor's smoothstep(26.,4.,d) gate is open there. A floor gated at 26..4 units does nothing if the
    # near water is 40 units away.
    'hitd':  [(MIX, 'col=vec3(clamp(length(hit.xz)/200.,0.,1.));')],
    # FOAM/FOG PROBE (19 Dec 00:53): foam written to R, to test whether the near quarter's added terms are diluted by
    # the foam mix that runs after the composite line.
    'foam':  [('col=mix(col,foamCol,foam*.8);', 'col=vec3(clamp(foam,0.,1.));')],
    # GEO LAND-CHECK (19 Dec 00:54): the geo build with its own floor term written to R, to see whether the term is
    # the size it should be in the near quarter or whether it is being computed small.
    'geoland': [('vec3 waveN(vec2 p,float eps){', 'vec3 nGeo=vec3(0.,1.,0.);float floorDbg=0.;\nvec3 waveN(vec2 p,float eps){'),
                ('vec3 n=normalize(vec3(h-hx,eps,h-hz));', 'vec3 n=normalize(vec3(h-hx,eps,h-hz));nGeo=n;'),
                (MIX, 'floorDbg=.008*(.55+.45*nGeo.y)*smoothstep(26.,4.,length(hit.xz));col=mix(body,refl,fres)+vec3(floorDbg);'),
                ('col=pow(max(col,0.),vec3(.9));', 'col=pow(max(col,0.),vec3(.9));col=vec3(clamp(floorDbg*10.,0.,1.),0.,0.);')],
    # FOG PROBE (19 Dec 00:55): the fog mix factor written to R. If the near quarter is fogged to 1, the near water is
    # being REPLACED after the composite line - which would explain both the floor doing nothing and the black near
    # water in one mechanism.
    'fog':   [('col=mix(col,fogCol,clamp(fog,0.,1.));', 'col=vec3(clamp(fog,0.,1.));')],
    # GEO, TERM AND POST LUMINANCE IN ONE FRAME (19 Dec 00:56): R = the floor term, G = the post-tonemap luminance of
    # the same pixel, so the term's size and its effect are read together in the geo build itself.
    'geo2':  [('vec3 waveN(vec2 p,float eps){', 'vec3 nGeo=vec3(0.,1.,0.);float floorDbg=0.;\nvec3 waveN(vec2 p,float eps){'),
              ('vec3 n=normalize(vec3(h-hx,eps,h-hz));', 'vec3 n=normalize(vec3(h-hx,eps,h-hz));nGeo=n;'),
              (MIX, 'floorDbg=.008*(.55+.45*nGeo.y)*smoothstep(26.,4.,length(hit.xz));col=mix(body,refl,fres)+vec3(floorDbg);'),
              ('col=pow(max(col,0.),vec3(.9));', 'col=pow(max(col,0.),vec3(.9));col=vec3(clamp(floorDbg*10.,0.,1.),clamp(dot(col,vec3(.2126,.7152,.0722))*10.,0.,1.),0.);')],
    'norake': [(RAKE, 'col+=vec3(0.);')],
    # COMPOSITION DIAGNOSTIC: the path moved left by about 0.29 of the frame width, toward the reference's column
    # 0.53 from ours at 0.82. The pan is in uv units, and uv spans 2*aspect = 0.90 across the width here, so 0.29
    # of width is about 0.26 uv. If the clump follows the path and stays concentrated, it is the lobe's shape.
    'panl': [(PAN, PAN.replace('lightU-.5*res.x/res.y', 'lightU-.5*res.x/res.y+0.26'))],
    'fq8ea':[(OCT, OCT.replace('*9.0+', '*72.0+')),
             (EPS, EPS.replace('vec2(.6,0.)', 'vec2(.075,0.)').replace('vec2(0.,.6)', 'vec2(0.,.075)')),
             (AMP, AMP.replace('*0.35*cap', '*0.60*cap'))],
}

def page_list(tag, patches):
    p = tcap.page(patches[0], tag)
    h = open(p).read()
    for old, new in patches[1:]:
        assert old, 'empty anchor refused'
        assert old in h, 'anchor missing: %r' % old[:60]
        h = h.replace(old, new, 1)
    # PROVENANCE MARKER. A capture must prove it is OF THE NAMED BUILD, not merely that it moved: on 17 Dec two
    # arms captured sixteen distinct frames of the PREVIOUS arm because the load never committed, and a within-set
    # distinctness check passed them. The page carries its own name and the capture reads it back before frame one.
    mark = '%s-%s' % (tag, hashlib.sha256(h.encode()).hexdigest()[:12])
    h = h.replace('<head>', '<head><script>window.__arm="%s";</script>' % mark, 1)
    open(p, 'w').write(h)
    return p, mark


def assert_not_copy(tag, tol=25):
    """CROSS-ARM IDENTITY. No arm may be a copy of another arm. Grain moves pixels by up to ~20 of 255 between two
    renders of the same build, so a frame pair differing by less than `tol` everywhere is one build, not two."""
    import numpy as np
    from PIL import Image
    def f00(t):
        d = '/downloads/lt-tclock-%s' % t
        p = os.path.join(d, '00.png')
        return np.asarray(Image.open(p).convert('RGB'), dtype=np.int16) if os.path.exists(p) else None
    mine = f00(tag)
    if mine is None: return
    for other in ARMS:
        if other == tag: continue
        o = f00(other)
        if o is None or o.shape != mine.shape: continue
        m = int(np.abs(mine - o).max())
        if m < tol:
            raise SystemExit('PROVENANCE FAIL: %s frame 00 is within %d of 255 of %s frame 00 - one build, two names'
                             % (tag, m, other))
    print('cross-arm: %s frame 00 differs from every other arm by more than %d of 255' % (tag, tol))

def run(s, tag, a, b):
    patches = ARMS[tag]
    d = '/downloads/lt-tclock-%s' % tag; os.makedirs(d, exist_ok=True)
    pg, mark = page_list(tag, patches)
    # CACHE-BUSTER, AND IT IS NOT COSMETIC. On 17 Dec the two lagged-sky arms captured frames that were
    # byte-identical to the roughness arm before them: the browser never loaded the new page, so the run measured
    # the PREVIOUS arm and the within-set distinctness check passed on it. The query is the page's own hash, so a
    # page that did not change cannot be mistaken for one that did, and a page that did change cannot be cached.
    import hashlib
    s.goto('file://%s?cb=%s' % (pg, hashlib.sha256(open(pg, 'rb').read()).hexdigest()[:12]), 3.0)
    got = s.evaluate('window.__arm')
    if got != mark:
        raise SystemExit('PROVENANCE FAIL: asked for %s, the loaded document says %r - refusing to capture'
                         % (mark, got))
    s.evaluate('window.__t = %s;' % tcap.T0)
    time.sleep(0.6)
    s.screenshot('/tmp/warmup.png'); os.remove('/tmp/warmup.png')
    for k in range(a, b):
        f = os.path.join(d, '%02d.png' % k)
        if os.path.exists(f):
            print('k=%d present, skipped' % k); continue
        t = time.time()
        s.evaluate('window.__t = %s;' % (tcap.T0 + k * tcap.DT))
        time.sleep(0.35)
        s.screenshot(f)
        print('k=%02d  declared t %.1f s  captured in %.2f s' % (k, tcap.T0 + k * tcap.DT, time.time() - t))
    tcap.assert_distinct(tag)
    assert_not_copy(tag)
    os.remove(pg)

if __name__ == '__main__':
    arm, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    # DENSE MODE: LOWTIDE_DT overrides the step between declared times, so the capture grid can be finer than
    # one second. Added for the dark-frame question (is t=3 an isolated state or a window?), 18 Dec 07:26.
    tcap.DT = float(os.environ.get('LOWTIDE_DT', tcap.DT))
    cdp.with_session(412, 915, 2.626, lambda s: run(s, arm, a, b))
