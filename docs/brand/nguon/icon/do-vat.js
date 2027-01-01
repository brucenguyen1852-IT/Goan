import {T,C,M,metal,glow,add,box,cyl,sph,tor,lathe,tube,shape,ext,rrect,loft,spline,bend,cap,run} from './xuong.js';
const H=Math.PI/2;
const TICK="M-40 2 L-14 28 L42 -30";
const stroke=(pts,w,d,b)=>{const g=new T.Shape();const P=pts.map(p=>new T.Vector2(...p)),L=[],R=[];for(let i=0;i<P.length;i++){const a=P[Math.max(0,i-1)],c=P[Math.min(P.length-1,i+1)],p=P[i];const d1=p.clone().sub(a).normalize(),d2=c.clone().sub(p).normalize();const t=(i===0?d2:i===P.length-1?d1:d1.clone().add(d2)).normalize();const n=new T.Vector2(-t.y,t.x);const k=w/2/Math.max(.35,Math.abs(n.dot(new T.Vector2(-(i?d1:d2).y,(i?d1:d2).x))));L.push(p.clone().addScaledVector(n,k));R.push(p.clone().addScaledVector(n,-k))}
 const s=P[0],e=P[P.length-1];g.moveTo(L[0].x,L[0].y);for(let i=1;i<L.length;i++)g.lineTo(L[i].x,L[i].y);const ae=Math.atan2(L.at(-1).y-e.y,L.at(-1).x-e.x);g.absarc(e.x,e.y,w/2,ae,ae-Math.PI,true);for(let i=R.length-2;i>=0;i--)g.lineTo(R[i].x,R[i].y);const as=Math.atan2(R[0].y-s.y,R[0].x-s.x);g.absarc(s.x,s.y,w/2,as,as-Math.PI,true);return ext(g,d,b)};
const starS=(R,q=.48)=>{const s=new T.Shape();const p=[];for(let i=0;i<10;i++){const a=H+i*Math.PI/5,r=i%2?R*q:R;p.push([r*Math.cos(a),r*Math.sin(a)])}const m=(a,b,t)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];const t=.16;s.moveTo(...m(p[0],p[1],t));for(let i=1;i<=10;i++){const c=p[i%10],a=p[i-1],n=p[(i+1)%10];s.lineTo(...m(c,a,t));s.quadraticCurveTo(...c,...m(c,n,t))}return s};
const I={
house:g=>{
 const w=1.5,d=1.2,h=.92,wall=M(0xf4e3cb,{roughness:.8}),tr=M(C.white,{roughness:.55});
 const s=new T.Shape();s.moveTo(-w/2,0);s.lineTo(w/2,0);s.lineTo(w/2,h);s.lineTo(0,h+.72);s.lineTo(-w/2,h);s.closePath();add(g,ext(s,d,.03),wall);
 const sl=Math.atan2(.72,w/2),L=Math.hypot(.72,w/2)+.27;for(const k of[-1,1]){const G=new T.Group();G.position.set(k*(w/4+.06),h+.36+.045,0);G.rotation.z=-k*sl;g.add(G);add(G,box(L,.13,d+.34,.06),M(C.blue,{roughness:.4}));for(let i=0;i<4;i++)add(G,box(.035,.05,d+.35,.02),M(0x1a76cf,{roughness:.4}),[k*(-L/2+.2+i*.25),.06,0])}
 add(g,box(.22,.55,.22,.035),M(C.orange,{roughness:.45}),[.4,h+.74,-.2]);add(g,box(.3,.09,.3,.035),tr,[.4,h+1.02,-.2]);
 add(g,ext(rrect(.54,.84,.09),.08,.02),tr,[-.3,.42,d/2+.01]);add(g,ext(rrect(.42,.76,.07),.09,.025),M(C.orange),[-.3,.38,d/2+.035]);add(g,ext(rrect(.2,.2,.05),.03,.008),glow(0xffc36b,2.2),[-.3,.58,d/2+.075]);add(g,sph(.034),metal(0xffd98a,.2),[-.155,.36,d/2+.1]);
 for(const[x,y,W]of[[.36,.55,.44]]){add(g,ext(rrect(W+.11,W+.11,.08),.08,.02),tr,[x,y,d/2+.01]);add(g,ext(rrect(W,W,.05),.04,.01),glow(0xffab3d,2.4),[x,y,d/2+.045]);add(g,box(.035,W,.03,.01),tr,[x,y,d/2+.07]);add(g,box(W,.035,.03,.01),tr,[x,y,d/2+.07]);add(g,box(W+.2,.06,.13,.025),tr,[x,y-W/2-.08,d/2+.05])}
 add(g,ext(rrect(.42,.42,.05),.06,.02),glow(0xffab3d,2),[w/2+.005,.55,.0],[0,H,0]);add(g,box(.03,.42,.035,.01),tr,[w/2+.04,.55,0]);add(g,box(.03,.035,.42,.01),tr,[w/2+.04,.55,0]);
 add(g,cyl(.15,.05,.015),tr,[0,h+.3,d/2+.01],[H,0,0]);add(g,cyl(.105,.05,.01),glow(0xffab3d,2.4),[0,h+.3,d/2+.03],[H,0,0]);
 add(g,ext(rrect(w+.62,d+1,.2),.1,.04),M(0x4fb477,{roughness:.9}),[0,-.05,.22],[-H,0,0]);
 add(g,box(.46,.03,.62,.012),M(C.orange,{roughness:.6}),[-.3,.01,d/2+.36]);for(let i=0;i<3;i++)add(g,box(.045,.012,.1,.005),tr,[-.3,.03,d/2+.17+i*.19]);
 for(const[x,z,r]of[[.66,d/2+.2,.19],[.4,d/2+.25,.13],[.88,.1,.15]])add(g,sph(r),M(0x2f9d5c,{roughness:.85}),[x,r*.75,z]);
 return{pitch:20,yaw:30}},
steering:g=>{const G=new T.Group();g.add(G);const R=.92,t=.135;
 add(G,tor(R,t),M(0x33486a,{roughness:.42}));const a=.4;add(G,tor(R,t+.006,a),M(C.orange,{roughness:.4}),[0,0,0],[0,0,H-a/2]);
 for(const k of[-1,1]){add(G,tor(R,t+.005,.66),M(C.blue,{roughness:.4}),[0,0,0],[0,0,(k>0?0:Math.PI)-.33]);for(const e of[-.35,.35])add(G,tor(t+.012,.012),M(C.white,{roughness:.6}),[R*Math.cos((k>0?0:Math.PI)+e),R*Math.sin((k>0?0:Math.PI)+e),0],[H,((k>0?0:Math.PI)+e),0].map((v,i)=>i===0?H:i===1?0:0).concat([]))}
 G.children.filter(m=>m.geometry.parameters?.radius===t+.012).forEach(m=>{const th=Math.atan2(m.position.y,m.position.x);m.rotation.set(0,0,0);m.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),new T.Vector3(-Math.sin(th),Math.cos(th),0))});
 const sw=shape("M-86 -15 C-60 -21 -40 -30 0 -30 C40 -30 60 -21 86 -15 L86 13 C60 9 48 14 34 34 L17 86 L-17 86 L-34 34 C-48 14 -60 9 -86 13 Z");const e=ext(sw,15,4,10);e.scale(.01,-.01,.01);e.computeVertexNormals();add(G,e,new T.MeshPhysicalMaterial({color:0x8f9fb3,metalness:.25,roughness:.36,side:T.DoubleSide}),[0,.02,-.03]);
 add(G,cyl(.34,.2,.07),M(0x101c30,{roughness:.45}),[0,0,.05],[H,0,0]);add(G,tor(.345,.018),metal(0xdfe6ee,.2),[0,0,.1]);
 add(G,tor(.185,.036,5.45),M(C.white,{roughness:.4}),[0,0,.165],[0,0,.83]);add(G,box(.19,.072,.07,.03),M(C.orange),[.1,0,.165]);
 G.rotation.x=-.25;return{yaw:22,pitch:10,fill:.84}},
car:g=>{
 const B=M(C.blue,{roughness:.24}),dk=M(0x0c1420,{roughness:.6}),gl=new T.MeshPhysicalMaterial({color:0x16283c,roughness:.06,metalness:0,ior:1.7});
 add(g,loft(spline([{x:-1.12,w:.34,y0:.27,y1:.5,e:3.2},{x:-1.04,w:.43,y0:.2,y1:.6,e:4},{x:-.7,w:.475,y0:.16,y1:.63,e:5},{x:-.1,w:.485,y0:.15,y1:.61,e:5},{x:.5,w:.48,y0:.15,y1:.59,e:5},{x:.95,w:.445,y0:.17,y1:.53,e:4.4},{x:1.12,w:.34,y0:.25,y1:.42,e:3}],90),96),B);
 const cab=[{x:-.9,w:.42,y0:.5,y1:.605,e:4.5,tp:.02},{x:-.66,w:.42,y0:.5,y1:.83,e:4.5,tp:.12},{x:-.38,w:.425,y0:.5,y1:.975,e:4.5,tp:.17},{x:-.05,w:.425,y0:.5,y1:.985,e:4.5,tp:.17},{x:.2,w:.42,y0:.5,y1:.9,e:4.5,tp:.14},{x:.62,w:.41,y0:.5,y1:.58,e:4.5,tp:.02}];
 add(g,loft(spline(cab,90),96),gl);
 const S=spline(cab,90),at=(u,a,o=0)=>{const i=Math.min(S.length-1,Math.max(0,Math.round(u*90))),s=S[i],c=Math.cos(a),q=Math.sin(a),cy=(s.y0+s.y1)/2,hy=(s.y1-s.y0)/2+o,yy=Math.sign(q)*Math.abs(q)**(2/s.e);return[s.x,cy+hy*yy,(s.w+o)*(1-s.tp*Math.max(0,yy))*Math.sign(c)*Math.abs(c)**(2/s.e)]};
 for(const k of[0,1]){const f=a=>k?Math.PI-a:a;const c=.72;add(g,tube(Array.from({length:17},(_,i)=>at(.02+i*.06,f(c),.002)),.03),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.55,f(a),.002)),.024),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.26,f(a),.002)),.034),B)}
 {const nu=30,nv=26,p=[],ix=[];for(let i=0;i<=nu;i++)for(let j=0;j<=nv;j++)p.push(...at(.29+i/nu*.42,.72+j/nv*(Math.PI-1.44),.02));for(let i=0;i<nu;i++)for(let j=0;j<nv;j++){const a=i*(nv+1)+j;ix.push(a,a+nv+1,a+1,a+1,a+nv+1,a+nv+2)}const G=new T.BufferGeometry();G.setAttribute('position',new T.Float32BufferAttribute(p,3));G.setIndex(ix);G.computeVertexNormals();add(g,G,M(C.blue,{roughness:.24,side:T.DoubleSide}));for(const u of[.29,.71])add(g,tube(Array.from({length:13},(_,j)=>at(u,.72+j/12*(Math.PI-1.44),.012)),.022),B)}
 for(const x of[-.66,.66])for(const k of[-1,1]){add(g,cyl(.235,.1,.02),dk,[x,.21,k*.437],[H,0,0]);add(g,cyl(.2,.15,.045),M(0x151a21,{roughness:.8}),[x,.2,k*.44],[H,0,0]);add(g,cyl(.125,.03,.01),metal(0xdce3ea,.25),[x,.2,k*.512],[H,0,0]);for(let i=0;i<5;i++){const a=i*Math.PI*.4;add(g,box(.035,.07,.02,.008),dk,[x+Math.cos(a)*.075,.2+Math.sin(a)*.075,k*.527],[0,0,a-H])}add(g,cyl(.028,.02,.006),M(C.orange),[x,.2,k*.532],[H,0,0])}
 for(const k of[-1,1]){add(g,box(.1,.1,.2,.045),glow(0xfff0cf,2.6),[1.045,.42,k*.275],[0,-k*.42,0]);add(g,box(.09,.12,.26,.045),M(0xe5281c,{roughness:.25}),[-1.07,.46,k*.27],[0,k*.38,0]);add(g,box(.12,.08,.1,.035),B,[.36,.645,k*.5]);add(g,box(.11,.022,.03,.01),metal(0xe5ebf1,.2),[-.3,.52,k*.485])}
 add(g,box(.05,.07,.34,.025),dk,[1.115,.3,0]);add(g,box(.03,.075,.24,.012),M(C.white),[1.135,.375,0]);add(g,box(.04,.1,.3,.015),M(C.white),[-1.125,.33,0]);add(g,box(1.6,.03,.985,.012),dk,[0,.175,0]);
 for(const k of[-1,1])add(g,tube([[-.1,.2,k*.487],[-.1,.4,k*.4895],[-.1,.57,k*.476]],.0045),dk);
 return{yaw:36,pitch:16,fill:.88}},
calendar:g=>{const G=new T.Group();g.add(G);
 add(G,ext(rrect(1.62,1.5,.2),.24,.05),M(0xb4cdea,{roughness:.6}),[0,-.03,-.05]);add(G,ext(rrect(1.62,1.5,.2),.1,.035),M(0xd6e4f4,{roughness:.6}),[0,0,.1]);
 const hd=new T.Shape();hd.moveTo(-.83,.3);hd.lineTo(.83,.3);hd.lineTo(.83,.56);hd.absarc(.62,.56,.21,0,H);hd.lineTo(-.62,.77);hd.absarc(-.62,.56,.21,H,Math.PI);hd.closePath();add(G,ext(hd,.38,.04),M(C.blue,{roughness:.32}),[0,.0,0]);
 for(const x of[-.42,.42]){add(G,cyl(.075,.05,.015),M(C.deep),[x,.53,.2],[H,0,0]);add(G,tube([[x,.53,.24],[x,.74,.3],[x,.92,.12],[x,.9,-.12],[x,.7,-.2]],.042),metal(0xe8edf3,.18))}
 for(let r=0;r<3;r++)for(let c=0;c<4;c++){if(r===2&&c>1)continue;if(r===0&&c===0)continue;const o=r===1&&c===1;add(G,ext(rrect(o?.28:.21,o?.28:.21,.06),o?.15:.06,o?.03:.012),M(o?C.orange:0x5f9be0,{roughness:.6}),[-.54+c*.36,.1-r*.3,.165])}
 const K=new T.Group();K.position.set(.62,-.46,.36);G.add(K);add(K,cyl(.44,.18,.06),M(C.orange,{roughness:.32}),[0,0,0],[H,0,0]);add(K,cyl(.35,.1,.02),M(C.white,{roughness:.5}),[0,0,.06],[H,0,0]);for(let i=0;i<12;i++){const a=i*Math.PI/6;add(K,cyl(i%3?.012:.022,.02,.004),M(0x20344c),[Math.cos(a)*.285,Math.sin(a)*.285,.112],[H,0,0])}
 add(K,box(.045,.21,.03,.015),M(0x0d1d33),[0,.085,.135]);add(K,box(.045,.17,.03,.015),M(0x0d1d33),[.07,-.035,.135],[0,0,-2.05]);add(K,cyl(.04,.05,.012),M(C.blue),[0,0,.14],[H,0,0]);
 G.rotation.x=-.1;return{yaw:26,pitch:12,fill:.86}},
people:g=>{const G=new T.Group();g.add(G);
 add(G,ext(rrect(1.22,2.16,.24),.17,.05),M(0x13233a,{roughness:.35}),[0,0,0]);add(G,ext(rrect(1.09,2.03,.18),.03,.01),M(0x4aa8f5,{roughness:.3}),[0,0,.085]);add(G,box(.3,.05,.02,.01),M(0x13233a),[0,.9,.105]);
 add(G,cap([-.28,0],[.28,0],.13),M(0xeaf2fb,{roughness:.45}),[0,-.77,.13],[0,0,0],[1,1,.6]);add(G,cap([-.17,0],[.17,0],.035),M(C.blue),[0,-.77,.2]);
 const P=new T.Group();P.position.set(-.02,-.47,.33);P.scale.setScalar(.92);G.add(P);const b=lathe([[0,0],[.3,0],[.42,.012],[.47,.06],[.475,.17],[.45,.31],[.37,.44],[.23,.52],[.1,.55],[0,.553]]);b.scale(1,1,.62);b.computeVertexNormals();add(P,b,M(C.orange,{roughness:.34}));add(P,sph(.27),M(0xffd9b8,{roughness:.45}),[0,.82,0]);
 const hr=new T.SphereGeometry(.285,64,40,0,Math.PI*2,0,1.62);add(P,hr,M(0x2a1a14,{roughness:.55}),[0,.84,-.02],[-.62,0,.12]);
 const hs=new T.Shape();hs.moveTo(0,-.2);hs.bezierCurveTo(-.36,.02,-.27,.3,-.09,.25);hs.quadraticCurveTo(-.02,.23,0,.15);hs.quadraticCurveTo(.02,.23,.09,.25);hs.bezierCurveTo(.27,.3,.36,.02,0,-.2);add(G,ext(hs,.17,.06),M(0xf0392b,{roughness:.28}),[.56,.66,.26],[0,0,-.18],[1.15,1.15,1]);
 G.rotation.set(-.06,0,.05);return{yaw:26,pitch:10,fill:.88}},
pin:g=>{const G=new T.Group();g.add(G);const s=new T.Shape(),r=.84,y=.3,f=.632;
 s.moveTo(.1,-1.0);s.lineTo(r*Math.cos(-f),y+r*Math.sin(-f));s.absarc(0,y,r,-f,Math.PI+f,false);s.lineTo(-.1,-1.0);s.quadraticCurveTo(0,-1.12,.1,-1.0);
 add(G,ext(s,.36,.12,14),M(C.blue,{roughness:.3}),[0,0,0]);add(G,cyl(.6,.1,.04),M(0xd9e8f8,{roughness:.5}),[0,y,.19],[H,0,0]);
 const P=new T.Group();P.position.set(.07,-.22,.36);P.scale.setScalar(.92);G.add(P);const b=lathe([[0,0],[.3,0],[.42,.012],[.47,.06],[.475,.17],[.45,.31],[.37,.44],[.23,.52],[.1,.55],[0,.553]]);b.scale(1,1,.62);b.computeVertexNormals();add(P,b,M(C.orange,{roughness:.34}));add(P,sph(.27),M(0xffd9b8,{roughness:.45}),[0,.82,0]);
 const hr=new T.SphereGeometry(.285,64,40,0,Math.PI*2,0,1.62);add(P,hr,M(0x120a07,{roughness:.8}),[0,.835,-.015],[-.5,0,.14]);
 G.rotation.x=-.06;return{yaw:18,pitch:9,fill:.88}},
place:g=>{const G=new T.Group();g.add(G);const s=new T.Shape(),r=.84,y=.3,f=.632;
 s.moveTo(.1,-1.0);s.lineTo(r*Math.cos(-f),y+r*Math.sin(-f));s.absarc(0,y,r,-f,Math.PI+f,false);s.lineTo(-.1,-1.0);s.quadraticCurveTo(0,-1.12,.1,-1.0);
 add(G,ext(s,.36,.12,14),M(C.orange,{roughness:.32}),[0,0,0]);add(G,cyl(.6,.1,.04),M(0xd9e8f8,{roughness:.5}),[0,y,.19],[H,0,0]);
 add(G,sph(.3),M(C.blue,{roughness:.3}),[0,y,.3],[0,0,0],[1,1,.7]);
 G.rotation.x=-.06;return{yaw:18,pitch:9,fill:.88}},
ticket:g=>{const T1=(c,ic,o)=>{const G=new T.Group();const w=1.9,h=1.12,n=.15,r=.13,sx=.42;const s=new T.Shape();s.moveTo(-w/2+r,-h/2);s.lineTo(sx-n,-h/2);s.absarc(sx,-h/2,n,Math.PI,0,true);s.lineTo(w/2-r,-h/2);s.absarc(w/2-r,-h/2+r,r,-H,0);s.lineTo(w/2,h/2-r);s.absarc(w/2-r,h/2-r,r,0,H);s.lineTo(sx+n,h/2);s.absarc(sx,h/2,n,0,Math.PI,true);s.lineTo(-w/2+r,h/2);s.absarc(-w/2+r,h/2-r,r,H,Math.PI);s.lineTo(-w/2,-h/2+r);s.absarc(-w/2+r,-h/2+r,r,Math.PI,Math.PI*1.5);
 for(let i=0;i<4;i++){const p=new T.Path();p.absarc(sx,-.255+i*.17,.036,0,Math.PI*2,true);s.holes.push(p)}
 const R=o.R;const put=(geo,mat,z)=>{geo.translate(0,0,z);add(G,geo,mat)};
 put(ext(s,.12,.035,6),M(c,{roughness:.36}),0);
 if(ic){const wh=M(C.white,{roughness:.45});for(const[x,y]of[[-.56,.19],[-.02,-.19]]){const q=new T.Shape();q.absarc(x,y,.15,0,Math.PI*2);const hl=new T.Path();hl.absarc(x,y,.068,0,Math.PI*2,true);q.holes.push(hl);put(ext(q,.07,.022,6),wh,.075)}
 put(cap([-.51,-.3],[-.07,.3],.05),wh,.07);put(cap([.7,-.24],[.7,.24],.035),M(0xffb489,{roughness:.45}),.06)}
 return G};
 const b=T1(C.blue,false,{R:-3});b.position.set(.1,.17,-.24);b.rotation.z=.3;g.add(b);const a=T1(C.orange,true,{R:-2.6});a.rotation.z=-.1;a.position.set(0,-.05,.06);g.add(a);return{yaw:18,pitch:14,fill:.9}},
shield:g=>{const G=new T.Group();g.add(G);const S=k=>{const s=new T.Shape();s.moveTo(0,.98*k);s.bezierCurveTo(.26*k,.8*k,.52*k,.72*k,.78*k,.7*k);s.quadraticCurveTo(.84*k,.69*k,.84*k,.62*k);s.lineTo(.84*k,.08*k);s.bezierCurveTo(.84*k,-.46*k,.44*k,-.82*k,0,-1.02*k);s.bezierCurveTo(-.44*k,-.82*k,-.84*k,-.46*k,-.84*k,.08*k);s.lineTo(-.84*k,.62*k);s.quadraticCurveTo(-.84*k,.69*k,-.78*k,.7*k);s.bezierCurveTo(-.52*k,.72*k,-.26*k,.8*k,0,.98*k);return s};
 const put=(geo,m,z)=>{geo.translate(0,0,z);add(G,geo,m)};put(ext(S(1),.34,.1,10),M(0x86b7ea,{roughness:.32}),0);put(ext(S(.84),.3,.06,10),M(C.blue,{roughness:.28}),.07);
 put(cap([-.36,.02],[-.09,-.25],.11),M(C.orange,{roughness:.3}),.27);put(cap([-.09,-.25],[.4,.31],.11),M(C.orange,{roughness:.3}),.27);
 return{yaw:26,pitch:10,fill:.84}},
card:g=>{const K=(c,o)=>{const G=new T.Group();add(G,ext(rrect(1.86,1.18,.15),.07,.022,8),M(c,{roughness:.3}));if(o){add(G,ext(rrect(.32,.25,.055),.03,.01),metal(0xffcf7a,.25),[-.56,.1,.035]);for(const y of[-.045,.045])add(G,box(.3,.008,.01,.003),M(0x9b7430),[-.56,.1+y,.051]);
 for(let i=0;i<3;i++)add(G,tor(.09+i*.075,.016,1.5),M(C.white,{roughness:.4}),[-.34,.1,.04],[0,0,-.75]);
 for(let i=0;i<4;i++)for(let j=0;j<4;j++)add(G,sph(.02),M(0xcfe3f8),[-.7+i*.3+j*.055,-.22,.036],[0,0,0],[1,1,.5]);
 add(G,box(.5,.045,.02,.01),M(0x9cc3ea),[-.47,-.4,.035]);add(G,tor(.125,.034,5.45),M(C.white,{roughness:.4}),[.64,-.3,.04],[0,0,.83]);add(G,box(.13,.062,.05,.02),M(C.orange),[.71,-.3,.045])}return G};
 const b=K(C.orange,0);b.position.set(.16,.22,-.2);b.rotation.z=.26;g.add(b);const a=K(C.blue,1);a.position.set(-.02,-.04,.08);a.rotation.z=-.07;g.add(a);return{yaw:24,pitch:16,fill:.9}},
medal:g=>{const G=new T.Group();g.add(G);const br=new T.MeshPhysicalMaterial({color:0xf0a064,metalness:.75,roughness:.3}),b2=new T.MeshPhysicalMaterial({color:0xc97a3e,metalness:.6,roughness:.45});
 add(G,cyl(.64,.2,.06),br,[0,-.32,0],[H,0,0]);add(G,tor(.6,.05),br,[0,-.32,.1]);add(G,cyl(.55,.02,.005),b2,[0,-.32,.1],[H,0,0]);add(G,ext(starS(.33),.13,.04,8,0),new T.MeshPhysicalMaterial({color:0xffe6c8,metalness:.5,roughness:.25}),[0,-.33,.14]);
 for(const k of[-1,1]){const s=rrect(.4,1.12,.03);const e=ext(s,.05,.015,6);const B=add(G,e,M(k<0?C.blue:C.orange,{roughness:.7}),[k*.28,.62,k<0?-.02:-.08],[0,0,-k*.42]);add(G,box(.07,1.1,.056,.01),M(C.white,{roughness:.7}),[k*.28,.62,k<0?-.018:-.078],[0,0,-k*.42])}
 add(G,tor(.11,.035),br,[0,.33,.03],[0,.5,0]);
 return{yaw:22,pitch:8,fill:.88}},
medalg:g=>{const G=new T.Group();g.add(G);const br=new T.MeshPhysicalMaterial({color:0xffc23d,metalness:.75,roughness:.3}),b2=new T.MeshPhysicalMaterial({color:0xe59a1c,metalness:.6,roughness:.45});
 add(G,cyl(.64,.2,.06),br,[0,-.32,0],[H,0,0]);add(G,tor(.6,.05),br,[0,-.32,.1]);add(G,cyl(.55,.02,.005),b2,[0,-.32,.1],[H,0,0]);add(G,ext(starS(.33),.13,.04,8,0),new T.MeshPhysicalMaterial({color:0xfff3cf,metalness:.5,roughness:.25}),[0,-.33,.14]);
 for(const k of[-1,1]){const s=rrect(.4,1.12,.03);const e=ext(s,.05,.015,6);const B=add(G,e,M(k<0?C.blue:C.orange,{roughness:.7}),[k*.28,.62,k<0?-.02:-.08],[0,0,-k*.42]);add(G,box(.07,1.1,.056,.01),M(C.white,{roughness:.7}),[k*.28,.62,k<0?-.018:-.078],[0,0,-k*.42])}
 add(G,tor(.11,.035),br,[0,.33,.03],[0,.5,0]);
 return{yaw:22,pitch:8,fill:.88}},
medals:g=>{const G=new T.Group();g.add(G);const br=new T.MeshPhysicalMaterial({color:0xdfe6ef,metalness:.75,roughness:.3}),b2=new T.MeshPhysicalMaterial({color:0x9fb0c4,metalness:.6,roughness:.45});
 add(G,cyl(.64,.2,.06),br,[0,-.32,0],[H,0,0]);add(G,tor(.6,.05),br,[0,-.32,.1]);add(G,cyl(.55,.02,.005),b2,[0,-.32,.1],[H,0,0]);add(G,ext(starS(.33),.13,.04,8,0),new T.MeshPhysicalMaterial({color:0xffffff,metalness:.5,roughness:.25}),[0,-.33,.14]);
 for(const k of[-1,1]){const s=rrect(.4,1.12,.03);const e=ext(s,.05,.015,6);const B=add(G,e,M(k<0?C.blue:C.orange,{roughness:.7}),[k*.28,.62,k<0?-.02:-.08],[0,0,-k*.42]);add(G,box(.07,1.1,.056,.01),M(C.white,{roughness:.7}),[k*.28,.62,k<0?-.018:-.078],[0,0,-k*.42])}
 add(G,tor(.11,.035),br,[0,.33,.03],[0,.5,0]);
 return{yaw:22,pitch:8,fill:.88}},
medald:g=>{const G=new T.Group();g.add(G);const br=new T.MeshPhysicalMaterial({color:0x8fdcff,metalness:.75,roughness:.3}),b2=new T.MeshPhysicalMaterial({color:0x2f8fd8,metalness:.6,roughness:.45});
 add(G,cyl(.64,.2,.06),br,[0,-.32,0],[H,0,0]);add(G,tor(.6,.05),br,[0,-.32,.1]);add(G,cyl(.55,.02,.005),b2,[0,-.32,.1],[H,0,0]);add(G,ext(starS(.33),.13,.04,8,0),new T.MeshPhysicalMaterial({color:0xffffff,metalness:.5,roughness:.25}),[0,-.33,.14]);
 for(const k of[-1,1]){const s=rrect(.4,1.12,.03);const e=ext(s,.05,.015,6);const B=add(G,e,M(k<0?C.blue:C.orange,{roughness:.7}),[k*.28,.62,k<0?-.02:-.08],[0,0,-k*.42]);add(G,box(.07,1.1,.056,.01),M(C.white,{roughness:.7}),[k*.28,.62,k<0?-.018:-.078],[0,0,-k*.42])}
 add(G,tor(.11,.035),br,[0,.33,.03],[0,.5,0]);
 return{yaw:22,pitch:8,fill:.88}},
carf:g=>{
 const B=M(C.blue,{roughness:.24}),dk=M(0x0c1420,{roughness:.6}),gl=new T.MeshPhysicalMaterial({color:0x16283c,roughness:.06,metalness:0,ior:1.7});
 add(g,loft(spline([{x:-1.12,w:.34,y0:.27,y1:.5,e:3.2},{x:-1.04,w:.43,y0:.2,y1:.6,e:4},{x:-.7,w:.475,y0:.16,y1:.63,e:5},{x:-.1,w:.485,y0:.15,y1:.61,e:5},{x:.5,w:.48,y0:.15,y1:.59,e:5},{x:.95,w:.445,y0:.17,y1:.53,e:4.4},{x:1.12,w:.34,y0:.25,y1:.42,e:3}],90),96),B);
 const cab=[{x:-.9,w:.42,y0:.5,y1:.605,e:4.5,tp:.02},{x:-.66,w:.42,y0:.5,y1:.83,e:4.5,tp:.12},{x:-.38,w:.425,y0:.5,y1:.975,e:4.5,tp:.17},{x:-.05,w:.425,y0:.5,y1:.985,e:4.5,tp:.17},{x:.2,w:.42,y0:.5,y1:.9,e:4.5,tp:.14},{x:.62,w:.41,y0:.5,y1:.58,e:4.5,tp:.02}];
 add(g,loft(spline(cab,90),96),gl);
 const S=spline(cab,90),at=(u,a,o=0)=>{const i=Math.min(S.length-1,Math.max(0,Math.round(u*90))),s=S[i],c=Math.cos(a),q=Math.sin(a),cy=(s.y0+s.y1)/2,hy=(s.y1-s.y0)/2+o,yy=Math.sign(q)*Math.abs(q)**(2/s.e);return[s.x,cy+hy*yy,(s.w+o)*(1-s.tp*Math.max(0,yy))*Math.sign(c)*Math.abs(c)**(2/s.e)]};
 for(const k of[0,1]){const f=a=>k?Math.PI-a:a;const c=.72;add(g,tube(Array.from({length:17},(_,i)=>at(.02+i*.06,f(c),.002)),.03),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.55,f(a),.002)),.024),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.26,f(a),.002)),.034),B)}
 {const nu=30,nv=26,p=[],ix=[];for(let i=0;i<=nu;i++)for(let j=0;j<=nv;j++)p.push(...at(.29+i/nu*.42,.72+j/nv*(Math.PI-1.44),.02));for(let i=0;i<nu;i++)for(let j=0;j<nv;j++){const a=i*(nv+1)+j;ix.push(a,a+nv+1,a+1,a+1,a+nv+1,a+nv+2)}const G=new T.BufferGeometry();G.setAttribute('position',new T.Float32BufferAttribute(p,3));G.setIndex(ix);G.computeVertexNormals();add(g,G,M(C.blue,{roughness:.24,side:T.DoubleSide}));for(const u of[.29,.71])add(g,tube(Array.from({length:13},(_,j)=>at(u,.72+j/12*(Math.PI-1.44),.012)),.022),B)}
 for(const x of[-.66,.66])for(const k of[-1,1]){add(g,cyl(.235,.1,.02),dk,[x,.21,k*.437],[H,0,0]);add(g,cyl(.2,.15,.045),M(0x151a21,{roughness:.8}),[x,.2,k*.44],[H,0,0]);add(g,cyl(.125,.03,.01),metal(0xdce3ea,.25),[x,.2,k*.512],[H,0,0]);for(let i=0;i<5;i++){const a=i*Math.PI*.4;add(g,box(.035,.07,.02,.008),dk,[x+Math.cos(a)*.075,.2+Math.sin(a)*.075,k*.527],[0,0,a-H])}add(g,cyl(.028,.02,.006),M(C.orange),[x,.2,k*.532],[H,0,0])}
 for(const k of[-1,1]){add(g,box(.1,.1,.2,.045),glow(0xfff0cf,2.6),[1.045,.42,k*.275],[0,-k*.42,0]);add(g,box(.09,.12,.26,.045),M(0xe5281c,{roughness:.25}),[-1.07,.46,k*.27],[0,k*.38,0]);add(g,box(.12,.08,.1,.035),B,[.36,.645,k*.5]);add(g,box(.11,.022,.03,.01),metal(0xe5ebf1,.2),[-.3,.52,k*.485])}
 add(g,box(.05,.07,.34,.025),dk,[1.115,.3,0]);add(g,box(.03,.075,.24,.012),M(C.white),[1.135,.375,0]);add(g,box(.04,.1,.3,.015),M(C.white),[-1.125,.33,0]);add(g,box(1.6,.03,.985,.012),dk,[0,.175,0]);
 for(const k of[-1,1])add(g,tube([[-.1,.2,k*.487],[-.1,.4,k*.4895],[-.1,.57,k*.476]],.0045),dk);
 return{yaw:66,pitch:18,fill:.88}},
carb:g=>{
 const B=M(C.blue,{roughness:.24}),dk=M(0x0c1420,{roughness:.6}),gl=new T.MeshPhysicalMaterial({color:0x16283c,roughness:.06,metalness:0,ior:1.7});
 add(g,loft(spline([{x:-1.12,w:.34,y0:.27,y1:.5,e:3.2},{x:-1.04,w:.43,y0:.2,y1:.6,e:4},{x:-.7,w:.475,y0:.16,y1:.63,e:5},{x:-.1,w:.485,y0:.15,y1:.61,e:5},{x:.5,w:.48,y0:.15,y1:.59,e:5},{x:.95,w:.445,y0:.17,y1:.53,e:4.4},{x:1.12,w:.34,y0:.25,y1:.42,e:3}],90),96),B);
 const cab=[{x:-.9,w:.42,y0:.5,y1:.605,e:4.5,tp:.02},{x:-.66,w:.42,y0:.5,y1:.83,e:4.5,tp:.12},{x:-.38,w:.425,y0:.5,y1:.975,e:4.5,tp:.17},{x:-.05,w:.425,y0:.5,y1:.985,e:4.5,tp:.17},{x:.2,w:.42,y0:.5,y1:.9,e:4.5,tp:.14},{x:.62,w:.41,y0:.5,y1:.58,e:4.5,tp:.02}];
 add(g,loft(spline(cab,90),96),gl);
 const S=spline(cab,90),at=(u,a,o=0)=>{const i=Math.min(S.length-1,Math.max(0,Math.round(u*90))),s=S[i],c=Math.cos(a),q=Math.sin(a),cy=(s.y0+s.y1)/2,hy=(s.y1-s.y0)/2+o,yy=Math.sign(q)*Math.abs(q)**(2/s.e);return[s.x,cy+hy*yy,(s.w+o)*(1-s.tp*Math.max(0,yy))*Math.sign(c)*Math.abs(c)**(2/s.e)]};
 for(const k of[0,1]){const f=a=>k?Math.PI-a:a;const c=.72;add(g,tube(Array.from({length:17},(_,i)=>at(.02+i*.06,f(c),.002)),.03),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.55,f(a),.002)),.024),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.26,f(a),.002)),.034),B)}
 {const nu=30,nv=26,p=[],ix=[];for(let i=0;i<=nu;i++)for(let j=0;j<=nv;j++)p.push(...at(.29+i/nu*.42,.72+j/nv*(Math.PI-1.44),.02));for(let i=0;i<nu;i++)for(let j=0;j<nv;j++){const a=i*(nv+1)+j;ix.push(a,a+nv+1,a+1,a+1,a+nv+1,a+nv+2)}const G=new T.BufferGeometry();G.setAttribute('position',new T.Float32BufferAttribute(p,3));G.setIndex(ix);G.computeVertexNormals();add(g,G,M(C.blue,{roughness:.24,side:T.DoubleSide}));for(const u of[.29,.71])add(g,tube(Array.from({length:13},(_,j)=>at(u,.72+j/12*(Math.PI-1.44),.012)),.022),B)}
 for(const x of[-.66,.66])for(const k of[-1,1]){add(g,cyl(.235,.1,.02),dk,[x,.21,k*.437],[H,0,0]);add(g,cyl(.2,.15,.045),M(0x151a21,{roughness:.8}),[x,.2,k*.44],[H,0,0]);add(g,cyl(.125,.03,.01),metal(0xdce3ea,.25),[x,.2,k*.512],[H,0,0]);for(let i=0;i<5;i++){const a=i*Math.PI*.4;add(g,box(.035,.07,.02,.008),dk,[x+Math.cos(a)*.075,.2+Math.sin(a)*.075,k*.527],[0,0,a-H])}add(g,cyl(.028,.02,.006),M(C.orange),[x,.2,k*.532],[H,0,0])}
 for(const k of[-1,1]){add(g,box(.1,.1,.2,.045),glow(0xfff0cf,2.6),[1.045,.42,k*.275],[0,-k*.42,0]);add(g,box(.09,.12,.26,.045),M(0xe5281c,{roughness:.25}),[-1.07,.46,k*.27],[0,k*.38,0]);add(g,box(.12,.08,.1,.035),B,[.36,.645,k*.5]);add(g,box(.11,.022,.03,.01),metal(0xe5ebf1,.2),[-.3,.52,k*.485])}
 add(g,box(.05,.07,.34,.025),dk,[1.115,.3,0]);add(g,box(.03,.075,.24,.012),M(C.white),[1.135,.375,0]);add(g,box(.04,.1,.3,.015),M(C.white),[-1.125,.33,0]);add(g,box(1.6,.03,.985,.012),dk,[0,.175,0]);
 for(const k of[-1,1])add(g,tube([[-.1,.2,k*.487],[-.1,.4,k*.4895],[-.1,.57,k*.476]],.0045),dk);
 return{yaw:-62,pitch:18,fill:.88}},
carl:g=>{
 const B=M(C.blue,{roughness:.24}),dk=M(0x0c1420,{roughness:.6}),gl=new T.MeshPhysicalMaterial({color:0x16283c,roughness:.06,metalness:0,ior:1.7});
 add(g,loft(spline([{x:-1.12,w:.34,y0:.27,y1:.5,e:3.2},{x:-1.04,w:.43,y0:.2,y1:.6,e:4},{x:-.7,w:.475,y0:.16,y1:.63,e:5},{x:-.1,w:.485,y0:.15,y1:.61,e:5},{x:.5,w:.48,y0:.15,y1:.59,e:5},{x:.95,w:.445,y0:.17,y1:.53,e:4.4},{x:1.12,w:.34,y0:.25,y1:.42,e:3}],90),96),B);
 const cab=[{x:-.9,w:.42,y0:.5,y1:.605,e:4.5,tp:.02},{x:-.66,w:.42,y0:.5,y1:.83,e:4.5,tp:.12},{x:-.38,w:.425,y0:.5,y1:.975,e:4.5,tp:.17},{x:-.05,w:.425,y0:.5,y1:.985,e:4.5,tp:.17},{x:.2,w:.42,y0:.5,y1:.9,e:4.5,tp:.14},{x:.62,w:.41,y0:.5,y1:.58,e:4.5,tp:.02}];
 add(g,loft(spline(cab,90),96),gl);
 const S=spline(cab,90),at=(u,a,o=0)=>{const i=Math.min(S.length-1,Math.max(0,Math.round(u*90))),s=S[i],c=Math.cos(a),q=Math.sin(a),cy=(s.y0+s.y1)/2,hy=(s.y1-s.y0)/2+o,yy=Math.sign(q)*Math.abs(q)**(2/s.e);return[s.x,cy+hy*yy,(s.w+o)*(1-s.tp*Math.max(0,yy))*Math.sign(c)*Math.abs(c)**(2/s.e)]};
 for(const k of[0,1]){const f=a=>k?Math.PI-a:a;const c=.72;add(g,tube(Array.from({length:17},(_,i)=>at(.02+i*.06,f(c),.002)),.03),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.55,f(a),.002)),.024),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.26,f(a),.002)),.034),B)}
 {const nu=30,nv=26,p=[],ix=[];for(let i=0;i<=nu;i++)for(let j=0;j<=nv;j++)p.push(...at(.29+i/nu*.42,.72+j/nv*(Math.PI-1.44),.02));for(let i=0;i<nu;i++)for(let j=0;j<nv;j++){const a=i*(nv+1)+j;ix.push(a,a+nv+1,a+1,a+1,a+nv+1,a+nv+2)}const G=new T.BufferGeometry();G.setAttribute('position',new T.Float32BufferAttribute(p,3));G.setIndex(ix);G.computeVertexNormals();add(g,G,M(C.blue,{roughness:.24,side:T.DoubleSide}));for(const u of[.29,.71])add(g,tube(Array.from({length:13},(_,j)=>at(u,.72+j/12*(Math.PI-1.44),.012)),.022),B)}
 for(const x of[-.66,.66])for(const k of[-1,1]){add(g,cyl(.235,.1,.02),dk,[x,.21,k*.437],[H,0,0]);add(g,cyl(.2,.15,.045),M(0x151a21,{roughness:.8}),[x,.2,k*.44],[H,0,0]);add(g,cyl(.125,.03,.01),metal(0xdce3ea,.25),[x,.2,k*.512],[H,0,0]);for(let i=0;i<5;i++){const a=i*Math.PI*.4;add(g,box(.035,.07,.02,.008),dk,[x+Math.cos(a)*.075,.2+Math.sin(a)*.075,k*.527],[0,0,a-H])}add(g,cyl(.028,.02,.006),M(C.orange),[x,.2,k*.532],[H,0,0])}
 for(const k of[-1,1]){add(g,box(.1,.1,.2,.045),glow(0xfff0cf,2.6),[1.045,.42,k*.275],[0,-k*.42,0]);add(g,box(.09,.12,.26,.045),M(0xe5281c,{roughness:.25}),[-1.07,.46,k*.27],[0,k*.38,0]);add(g,box(.12,.08,.1,.035),B,[.36,.645,k*.5]);add(g,box(.11,.022,.03,.01),metal(0xe5ebf1,.2),[-.3,.52,k*.485])}
 add(g,box(.05,.07,.34,.025),dk,[1.115,.3,0]);add(g,box(.03,.075,.24,.012),M(C.white),[1.135,.375,0]);add(g,box(.04,.1,.3,.015),M(C.white),[-1.125,.33,0]);add(g,box(1.6,.03,.985,.012),dk,[0,.175,0]);
 for(const k of[-1,1])add(g,tube([[-.1,.2,k*.487],[-.1,.4,k*.4895],[-.1,.57,k*.476]],.0045),dk);
 return{yaw:166,pitch:12,fill:.88}},
carri:g=>{
 const B=M(C.blue,{roughness:.24}),dk=M(0x0c1420,{roughness:.6}),gl=new T.MeshPhysicalMaterial({color:0x16283c,roughness:.06,metalness:0,ior:1.7});
 add(g,loft(spline([{x:-1.12,w:.34,y0:.27,y1:.5,e:3.2},{x:-1.04,w:.43,y0:.2,y1:.6,e:4},{x:-.7,w:.475,y0:.16,y1:.63,e:5},{x:-.1,w:.485,y0:.15,y1:.61,e:5},{x:.5,w:.48,y0:.15,y1:.59,e:5},{x:.95,w:.445,y0:.17,y1:.53,e:4.4},{x:1.12,w:.34,y0:.25,y1:.42,e:3}],90),96),B);
 const cab=[{x:-.9,w:.42,y0:.5,y1:.605,e:4.5,tp:.02},{x:-.66,w:.42,y0:.5,y1:.83,e:4.5,tp:.12},{x:-.38,w:.425,y0:.5,y1:.975,e:4.5,tp:.17},{x:-.05,w:.425,y0:.5,y1:.985,e:4.5,tp:.17},{x:.2,w:.42,y0:.5,y1:.9,e:4.5,tp:.14},{x:.62,w:.41,y0:.5,y1:.58,e:4.5,tp:.02}];
 add(g,loft(spline(cab,90),96),gl);
 const S=spline(cab,90),at=(u,a,o=0)=>{const i=Math.min(S.length-1,Math.max(0,Math.round(u*90))),s=S[i],c=Math.cos(a),q=Math.sin(a),cy=(s.y0+s.y1)/2,hy=(s.y1-s.y0)/2+o,yy=Math.sign(q)*Math.abs(q)**(2/s.e);return[s.x,cy+hy*yy,(s.w+o)*(1-s.tp*Math.max(0,yy))*Math.sign(c)*Math.abs(c)**(2/s.e)]};
 for(const k of[0,1]){const f=a=>k?Math.PI-a:a;const c=.72;add(g,tube(Array.from({length:17},(_,i)=>at(.02+i*.06,f(c),.002)),.03),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.55,f(a),.002)),.024),B);add(g,tube([0,.18,.36,.54,c].map(a=>at(.26,f(a),.002)),.034),B)}
 {const nu=30,nv=26,p=[],ix=[];for(let i=0;i<=nu;i++)for(let j=0;j<=nv;j++)p.push(...at(.29+i/nu*.42,.72+j/nv*(Math.PI-1.44),.02));for(let i=0;i<nu;i++)for(let j=0;j<nv;j++){const a=i*(nv+1)+j;ix.push(a,a+nv+1,a+1,a+1,a+nv+1,a+nv+2)}const G=new T.BufferGeometry();G.setAttribute('position',new T.Float32BufferAttribute(p,3));G.setIndex(ix);G.computeVertexNormals();add(g,G,M(C.blue,{roughness:.24,side:T.DoubleSide}));for(const u of[.29,.71])add(g,tube(Array.from({length:13},(_,j)=>at(u,.72+j/12*(Math.PI-1.44),.012)),.022),B)}
 for(const x of[-.66,.66])for(const k of[-1,1]){add(g,cyl(.235,.1,.02),dk,[x,.21,k*.437],[H,0,0]);add(g,cyl(.2,.15,.045),M(0x151a21,{roughness:.8}),[x,.2,k*.44],[H,0,0]);add(g,cyl(.125,.03,.01),metal(0xdce3ea,.25),[x,.2,k*.512],[H,0,0]);for(let i=0;i<5;i++){const a=i*Math.PI*.4;add(g,box(.035,.07,.02,.008),dk,[x+Math.cos(a)*.075,.2+Math.sin(a)*.075,k*.527],[0,0,a-H])}add(g,cyl(.028,.02,.006),M(C.orange),[x,.2,k*.532],[H,0,0])}
 for(const k of[-1,1]){add(g,box(.1,.1,.2,.045),glow(0xfff0cf,2.6),[1.045,.42,k*.275],[0,-k*.42,0]);add(g,box(.09,.12,.26,.045),M(0xe5281c,{roughness:.25}),[-1.07,.46,k*.27],[0,k*.38,0]);add(g,box(.12,.08,.1,.035),B,[.36,.645,k*.5]);add(g,box(.11,.022,.03,.01),metal(0xe5ebf1,.2),[-.3,.52,k*.485])}
 add(g,box(.05,.07,.34,.025),dk,[1.115,.3,0]);add(g,box(.03,.075,.24,.012),M(C.white),[1.135,.375,0]);add(g,box(.04,.1,.3,.015),M(C.white),[-1.125,.33,0]);add(g,box(1.6,.03,.985,.012),dk,[0,.175,0]);
 for(const k of[-1,1])add(g,tube([[-.1,.2,k*.487],[-.1,.4,k*.4895],[-.1,.57,k*.476]],.0045),dk);
 return{yaw:14,pitch:12,fill:.88}},

clock:g=>{const G=new T.Group();g.add(G);add(G,cyl(.98,.34,.1),M(C.blue,{roughness:.3}),[0,0,0],[H,0,0]);add(G,cyl(.8,.1,.03),M(0xd3e2f3,{roughness:.55}),[0,0,.15],[H,0,0]);
 for(let i=0;i<12;i++){const a=i*Math.PI/6,q=i%3===0;add(G,cap([Math.cos(a)*(q?.55:.62),Math.sin(a)*(q?.55:.62)],[Math.cos(a)*.66,Math.sin(a)*.66],q?.035:.02),M(q?0x20344c:0x7f9ab8),[0,0,.205])}
 add(G,cap([0,0],[0,.46],.052),M(0x16263c),[0,0,.24]);add(G,cap([0,0],[.33,-.16],.052),M(C.orange),[0,0,.27]);add(G,cyl(.095,.09,.03),M(C.orange),[0,0,.28],[H,0,0]);
 G.rotation.x=-.1;return{yaw:26,pitch:12,fill:.84}},
gauge:g=>{const G=new T.Group();g.add(G);add(G,cyl(1,.34,.1),M(C.blue,{roughness:.3}),[0,0,0],[H,0,0]);add(G,cyl(.82,.1,.03),M(0x16263c,{roughness:.55}),[0,0,.15],[H,0,0]);
 for(let i=0;i<9;i++){const a=(215-i*31.25)*Math.PI/180;add(G,cap([Math.cos(a)*.56,Math.sin(a)*.56],[Math.cos(a)*.69,Math.sin(a)*.69],.034),M(i>6?0xf0392b:C.white,{roughness:.5}),[0,0,.215])}
 add(G,cap([0,0],[.33,.36],.05),M(C.orange),[0,0,.27]);add(G,cyl(.13,.1,.035),M(C.white,{roughness:.4}),[0,0,.28],[H,0,0]);add(G,box(.5,.2,.06,.05),M(0x7fe0ae,{roughness:.5}),[0,-.5,.21]);
 G.rotation.x=-.1;return{yaw:26,pitch:12,fill:.84}},
seat:g=>{const b=M(C.blue,{roughness:.42}),o=M(C.orange,{roughness:.5}),d=M(0x22364f,{roughness:.6});
 add(g,box(1.2,.16,1.15,.06),d,[0,.08,0]);add(g,box(1.16,.36,1.2,.16),b,[0,.34,.02]);add(g,box(.62,.12,.94,.055),o,[0,.5,.12]);for(const k of[-1,1])add(g,box(.24,.24,1.08,.11),b,[k*.5,.52,.04]);
 const B=new T.Group();B.position.set(0,.46,-.5);B.rotation.x=-.16;g.add(B);add(B,box(1.12,1.36,.34,.16),b,[0,.68,0]);add(B,box(.58,1.0,.14,.06),o,[0,.66,.15]);for(const k of[-1,1])add(B,box(.22,1.12,.28,.1),b,[k*.48,.62,.1]);
 for(const k of[-1,1])add(B,cyl(.035,.3,.01),metal(0xdfe5ec,.2),[k*.16,1.45,0]);add(B,box(.62,.34,.26,.12),b,[0,1.66,.02]);return{yaw:34,pitch:16,fill:.88}},
invite:g=>{const G=new T.Group();g.add(G);const P=(x,z,c,s,h)=>{const P=new T.Group();P.position.set(x,-.7,z);P.scale.setScalar(s);G.add(P);const b=lathe([[0,0],[.3,0],[.42,.012],[.47,.06],[.475,.17],[.45,.31],[.37,.44],[.23,.52],[.1,.55],[0,.553]]);b.scale(1,1,.62);b.computeVertexNormals();add(P,b,M(c,{roughness:.34}));add(P,sph(.27),M(0xffd9b8,{roughness:.45}),[0,.82,0]);const hr=new T.SphereGeometry(.285,64,40,0,Math.PI*2,0,1.62);add(P,hr,M(h,{roughness:.8}),[0,.835,-.015],[-.5,0,.14])};
 P(-.18,0,C.blue,1.5,0x120a07);const B=new T.Group();B.position.set(.52,-.42,.5);G.add(B);add(B,cyl(.4,.2,.07),M(C.orange,{roughness:.32}),[0,0,0],[H,0,0]);for(const r of[0,H])add(B,cap([-.17,0],[.17,0],.062),M(C.white,{roughness:.4}),[0,0,.12],[0,0,r]);
 return{yaw:20,pitch:9,fill:.86}},
chat:g=>{const G=new T.Group();g.add(G);const tl=(k)=>{const s=new T.Shape();s.moveTo(0,.16);s.lineTo(k*.34,.16);s.lineTo(k*-.02,-.26);s.closePath();return ext(s,.2,.06,12,0)};add(G,ext(rrect(1.3,.9,.34),.3,.1,12),M(C.orange,{roughness:.32}),[.42,.42,-.28]);add(G,tl(-1),M(C.orange,{roughness:.32}),[.86,-.06,-.28]);add(G,tl(1),M(C.blue,{roughness:.3}),[-.66,-.7,.12]);add(G,ext(rrect(1.56,1.04,.4),.34,.11,12),M(C.blue,{roughness:.3}),[-.14,-.16,.12]);for(const x of[-.38,0,.38])add(G,sph(.115),M(C.white,{roughness:.4}),[-.14+x,-.16,.29],[0,0,0],[1,1,.6]);
 return{yaw:22,pitch:12,fill:.88}},
doc:g=>{const G=new T.Group();g.add(G);const s=new T.Shape();s.moveTo(-.6,-.95);s.lineTo(.6,-.95);s.absarc(.6,-.8,.15,-H,0);s.lineTo(.75,.55);s.lineTo(.35,.95);s.lineTo(-.6,.95);s.absarc(-.6,.8,.15,H,Math.PI);s.lineTo(-.75,-.8);s.absarc(-.6,-.8,.15,Math.PI,Math.PI*1.5);
 add(G,ext(s,.12,.03),M(0xb4cdea,{roughness:.55}),[-.05,-.05,-.1]);add(G,ext(s,.12,.03),M(0xdbe8f6,{roughness:.55}));const f=new T.Shape();f.moveTo(.35,.95);f.lineTo(.35,.65);f.quadraticCurveTo(.35,.55,.45,.55);f.lineTo(.75,.55);f.closePath();add(G,ext(f,.1,.025),M(C.sky,{roughness:.4}),[0,0,.05]);
 add(G,cap([-.46,.62],[.04,.62],.06),M(C.blue),[0,0,.06],[0,0,0],[1,1,.6]);for(const[y,w]of[[.3,.9],[.06,.9],[-.18,.7]])add(G,cap([-.46,y],[-.46+w,y],.038),M(0x86a9d0),[0,0,.06],[0,0,0],[1,1,.6]);
 const p=new T.Group();p.position.set(.3,-.42,.34);p.rotation.set(.1,0,-.72);G.add(p);add(p,cyl(.115,.86,.02),M(C.orange,{roughness:.35}),[0,.2,0]);add(p,cyl(.118,.14,.02),metal(0xdfe5ec,.25),[0,.68,0]);add(p,cyl(.112,.16,.05),M(C.blue),[0,.8,0]);add(p,new T.ConeGeometry(.112,.26,48),M(0xffdcae,{roughness:.6}),[0,-.36,0],[Math.PI,0,0]);add(p,new T.ConeGeometry(.045,.105,32),M(0x16263c),[0,-.44,0],[Math.PI,0,0]);
 return{yaw:24,pitch:10,fill:.88}},
search:g=>{const G=new T.Group();g.add(G);add(G,tor(.66,.125),M(C.blue,{roughness:.3}),[0,0,0]);add(G,cyl(.62,.06,.02),M(0xcfe6fb,{roughness:.12}),[0,0,0],[H,0,0]);add(G,tor(.4,.034,1.1),M(C.white,{roughness:.3}),[0,0,.05],[0,0,1.75]);
 const h=new T.Group();h.rotation.z=-H/2-H;G.add(h);add(h,cyl(.09,.2,.02),metal(0xdfe5ec,.25),[0,.86,0]);add(h,cyl(.155,.72,.09),M(C.orange,{roughness:.36}),[0,1.24,0]);return{yaw:20,pitch:10,fill:.86}},
star:g=>{const G=new T.Group();g.add(G);add(G,ext(starS(.84,.56),.44,.16,18,0),new T.MeshPhysicalMaterial({color:0xffb31a,metalness:.25,roughness:.3}));return{yaw:22,pitch:10,fill:.86}},
wallet:g=>{const G=new T.Group();g.add(G);const n=(x,y,r,c)=>{const q=new T.Group();q.position.set(x,y,-.05);q.rotation.z=r;G.add(q);add(q,ext(rrect(1.3,.72,.08),.05,.015),M(c,{roughness:.6}));add(q,cyl(.17,.03,.01),M(0xe6fbef,{roughness:.5}),[0,.14,.03],[H,0,0])};n(-.06,.52,.09,0x37b87a);n(.1,.42,-.05,0x63d39b);
 add(G,box(1.8,1.22,.5,.2),M(C.blue,{roughness:.36}),[0,-.1,0]);add(G,box(1.82,.2,.52,.09),M(0x0f72c6,{roughness:.36}),[0,.36,0]);
 for(const y of[-.6,.2])for(let i=0;i<9;i++)add(G,cap([-.72+i*.165,y],[-.64+i*.165,y],.014),M(0x8cc4f5),[0,0,.25]);
 add(G,box(.66,.44,.6,.17),M(C.orange,{roughness:.34}),[.66,-.12,.03]);add(G,cyl(.105,.08,.03),M(C.white,{roughness:.35}),[.55,-.12,.33],[H,0,0]);return{yaw:26,pitch:14,fill:.88}},
qr:g=>{const G=new T.Group();g.add(G);add(G,ext(rrect(1.9,1.9,.3),.26,.07),M(C.blue,{roughness:.32}),[0,0,-.06]);add(G,ext(rrect(1.62,1.62,.16),.08,.025),M(0xd9e6f4,{roughness:.55}),[0,0,.1]);const k=M(0x16263c,{roughness:.5}),z=.155;
 for(const[x,y]of[[-.46,.46],[.46,.46],[-.46,-.46]]){const o=rrect(.5,.5,.11);o.holes.push(rrect(.29,.29,.05));add(G,ext(o,.07,.012),k,[x,y,z]);add(G,ext(rrect(.17,.17,.04),.07,.012),k,[x,y,z])}
 const q=(x,y,c=k)=>add(G,ext(rrect(.125,.125,.035),.07,.012),c,[x,y,z]);for(const[x,y]of[[0,.64],[0,.32],[-.64,0],[-.32,0],[.32,0],[.64,0],[0,-.32],[0,-.64],[.64,-.32],[.32,-.64],[.48,-.16],[.16,-.48],[.16,.16]])q(x,y);add(G,ext(rrect(.3,.3,.07),.1,.03),M(C.orange),[.48,-.48,z]);
 return{yaw:26,pitch:12,fill:.84}},
warn:g=>{const G=new T.Group();g.add(G);const tri=(R,r)=>{const s=new T.Shape();for(let i=0;i<3;i++){const a=H+i*Math.PI*2/3,x=Math.cos(a)*R,y=Math.sin(a)*R;s.absarc(x,y,r,a-Math.PI/3,a+Math.PI/3,false)}s.closePath();return s};
 add(G,ext(tri(.8,.24),.36,.12,14),M(C.orange,{roughness:.32}));add(G,ext(tri(.62,.17),.08,.03),M(0xffc23d,{roughness:.4}),[0,0,.17]);add(G,cap([0,.3],[0,-.08],.085),M(0x1b2b40),[0,.02,.23]);add(G,sph(.1),M(0x1b2b40),[0,-.32,.22],[0,0,0],[1,1,.8]);return{yaw:22,pitch:10,fill:.84}},
camera:g=>{const G=new T.Group();g.add(G);add(G,box(1.9,1.24,.56,.2),M(C.blue,{roughness:.34}),[0,0,0]);add(G,box(.78,.3,.44,.12),M(C.blue,{roughness:.34}),[0,.66,0]);add(G,box(1.905,.34,.565,.08),M(0xcfdff1,{roughness:.45}),[0,-.05,0]);add(G,cyl(.13,.12,.035),M(C.orange),[-.62,.66,0]);
 add(G,cyl(.52,.3,.06),M(0xeaf2fb,{roughness:.35}),[0,-.03,.34],[H,0,0]);add(G,cyl(.42,.16,.04),M(0x16263c,{roughness:.4}),[0,-.03,.46],[H,0,0]);add(G,sph(.31),new T.MeshPhysicalMaterial({color:0x1d4f8a,roughness:.08,ior:1.8}),[0,-.03,.46],[0,0,0],[1,1,.42]);add(G,sph(.06),M(C.white),[-.1,.08,.58]);add(G,box(.26,.15,.06,.04),glow(0xfff2cf,1.7),[.64,.38,.27]);return{yaw:26,pitch:14,fill:.88}},
check:g=>{const G=new T.Group();g.add(G);add(G,cyl(.98,.34,.12),M(0x1f9d62,{roughness:.32}),[0,0,0],[H,0,0]);add(G,cyl(.78,.05,.02),M(0x2fbd7c,{roughness:.36}),[0,0,.165],[H,0,0]);add(G,cap([-.38,.0],[-.09,-.29],.11),M(C.white,{roughness:.35}),[0,0,.25]);add(G,cap([-.09,-.29],[.42,.3],.11),M(C.white,{roughness:.35}),[0,0,.25]);return{yaw:22,pitch:10,fill:.84}},
gift:g=>{const G=new T.Group();g.add(G);const o=M(C.orange,{roughness:.36}),b=M(C.blue,{roughness:.3});
 add(G,box(1.24,.92,1.24,.07),o,[0,.46,0]);add(G,box(1.42,.32,1.42,.08),o,[0,1.04,0]);
 for(const r of[0,H]){add(G,box(.27,.93,1.262,.03),b,[0,.462,0],[0,r,0]);add(G,box(.27,.335,1.445,.05),b,[0,1.04,0],[0,r,0])}
 for(const k of[-1,1]){const e=new T.TorusGeometry(.25,.075,28,90);e.scale(1.28,.86,1.5);e.computeVertexNormals();add(G,e,b,[k*.3,1.42,0],[0,k*.35,k*.42])}add(G,sph(.13),b,[0,1.3,0],[0,0,0],[1.1,.9,1.1]);
 return{yaw:32,pitch:20,fill:.84}},
party:g=>{const G=new T.Group();g.add(G);const P=new T.Group();G.add(P);P.rotation.z=-.62;P.position.set(-.3,-.34,0);
 const cone=lathe([[0,-.86],[.035,-.85],[.09,-.72],[.2,-.38],[.33,.02],[.44,.36],[.47,.45]]);add(P,cone,new T.MeshPhysicalMaterial({color:C.orange,roughness:.34,side:T.DoubleSide}));
 const R=y=>.2+(y+.38)*.328;for(const y of[-.42,-.1,.22]){const r0=R(y-.065)+.006,r1=R(y+.065)+.006,b=new T.CylinderGeometry(r1,r0,.13,96,1,true);add(P,b,M(C.blue,{roughness:.32}),[0,y,0])}
 add(P,tor(.465,.045),M(C.white,{roughness:.45}),[0,.45,0],[H,0,0]);add(P,cyl(.44,.03,.01),M(0x7a2c00,{roughness:.9}),[0,.36,0]);
 const S=(pts,c,r=.042)=>add(P,tube(pts,r),M(c,{roughness:.34}));
 S([[-.12,.38,.05],[-.3,.72,.12],[-.12,.95,.2],[-.34,1.2,.12],[-.2,1.42,.05]],C.blue);S([[.14,.38,.08],[.2,.7,.2],[.46,.86,.16],[.44,1.12,.05],[.7,1.26,0]],C.amber);S([[.02,.38,-.05],[.06,.8,-.1],[.2,1.08,-.05],[.1,1.36,0]],C.red,.036);
 add(P,ext(starS(.2),.1,.035),M(0xffc02e,{roughness:.3}),[-.02,1.68,.1],[0,0,.3]);
 for(const[x,y,z,c,a]of[[-.52,.86,.1,C.amber,.4],[-.56,1.3,0,C.red,1.1],[.3,1.5,.1,C.blue,.7],[.66,.72,.1,C.blue,.2],[.84,1.0,.05,C.red,.9],[.52,1.46,-.05,C.orange,1.3],[-.3,1.62,0,C.orange,.5]])add(P,box(.13,.13,.06,.025),M(c,{roughness:.4}),[x,y,z],[.5,a,a]);
 for(const[x,y,z,c]of[[-.46,1.06,.16,C.blue],[.3,1.2,.2,C.white],[.72,1.5,0,C.amber],[-.08,1.14,.24,C.orange]])add(P,sph(.062),M(c,{roughness:.35}),[x,y,z]);
 return{yaw:18,pitch:12,fill:.88}},
charger:g=>{const G=new T.Group();g.add(G);
 add(G,ext(rrect(1.3,.92,.22),.16,.05),M(0xb9c8d9,{roughness:.6}),[.08,-.02,.0],[-H,0,0]);
 add(G,ext(rrect(.86,1.84,.2),.56,.07),M(C.blue,{roughness:.3}),[-.08,.98,0]);add(G,ext(rrect(.68,.62,.11),.06,.02),M(C.white,{roughness:.45}),[-.08,1.44,.28]);add(G,ext(rrect(.57,.51,.08),.05,.015),M(0x0c2340,{roughness:.3}),[-.08,1.44,.3]);
 const B=shape("M6 -46 L-26 8 L-3 8 L-9 46 L26 -10 L3 -10 Z"),e=ext(B,8,2,8);e.scale(.0052,-.0052,.0052);e.computeVertexNormals();add(G,e,new T.MeshPhysicalMaterial({color:0,emissive:0xffb028,emissiveIntensity:2.4,roughness:.4,side:T.DoubleSide}),[-.08,1.44,.34]);
 for(let i=0;i<3;i++)add(G,ext(rrect(.15,.065,.03),.04,.012),glow(i<2?0x3ee08a:0x2b4a6b,i<2?2:.5),[-.28+i*.2,.96,.28]);
 add(G,tube([[.35,.62,.05],[.56,.5,.1],[.72,.62,.14],[.78,.95,.16],[.76,1.16,.16]],.05),M(0x17263b,{roughness:.5}));add(G,cyl(.075,.1,.02),M(0x17263b,{roughness:.5}),[.33,.63,.04],[0,0,H]);
 const K=new T.Group();K.position.set(.76,1.34,.16);G.add(K);add(K,box(.3,.34,.26,.08),M(C.orange,{roughness:.34}),[0,0,0]);add(K,cyl(.13,.1,.03),M(C.white,{roughness:.5}),[0,.2,0]);for(const k of[-1,1])add(K,cyl(.032,.2,.012),metal(0xe5ebf1,.2),[k*.065,.33,0]);
 return{yaw:26,pitch:12,fill:.88}},
bell:g=>{const G=new T.Group();g.add(G);const o=M(0xffa51f,{roughness:.26}),L=new T.Group();G.add(L);
 add(L,lathe([[0,.72],[.12,.71],[.3,.63],[.43,.44],[.49,.16],[.53,-.16],[.62,-.38],[.74,-.5],[.76,-.56],[.72,-.6],[.4,-.6],[0,-.6]]),o);add(L,tor(.73,.05),M(C.orange,{roughness:.3}),[0,-.545,0],[H,0,0]);add(L,tor(.505,.03),M(C.orange,{roughness:.3}),[0,-.02,0],[H,0,0]);
 add(L,cyl(.68,.03,.012),M(0x8f3d00,{roughness:.85}),[0,-.6,0]);add(L,sph(.2),M(C.blue,{roughness:.28}),[0,-.7,0]);add(L,tor(.12,.045),M(C.blue,{roughness:.28}),[0,.82,0]);L.rotation.z=-.2;
 add(G,sph(.25),M(C.red,{roughness:.28}),[.5,.56,.42]);
 return{yaw:20,pitch:12,fill:.84}},
key:g=>{const G=new T.Group();g.add(G);const K=new T.Group();G.add(K);K.rotation.z=.72;
 add(K,ext(rrect(.86,1.06,.3),.34,.09),M(C.blue,{roughness:.28}),[0,.62,0]);add(K,ext(rrect(.56,.24,.1),.05,.018),M(C.white,{roughness:.45}),[0,.84,.17]);add(K,ext(rrect(.56,.24,.1),.05,.018),M(C.orange,{roughness:.4}),[0,.5,.17]);
 add(K,ext(rrect(.1,.1,.03),.03,.008),M(C.blue),[0,.84,.2]);add(K,ext(rrect(.2,.055,.025),.03,.008),M(C.white),[0,.5,.2]);
 add(K,ext(rrect(.5,.18,.06),.26,.05),M(0x17263b,{roughness:.5}),[0,.04,0]);
 const s=new T.Shape();s.moveTo(-.14,0);s.lineTo(-.14,-1.02);s.lineTo(0,-1.2);s.lineTo(.14,-1.02);s.lineTo(.14,-.92);s.lineTo(.26,-.84);s.lineTo(.26,-.72);s.lineTo(.14,-.64);s.lineTo(.14,-.56);s.lineTo(.22,-.5);s.lineTo(.22,-.4);s.lineTo(.14,-.34);s.lineTo(.14,0);s.closePath();add(K,ext(s,.12,.025),metal(0xdfe6ee,.24),[0,0,0]);add(K,ext(rrect(.05,.66,.02),.13,.01),M(0xaab6c4,{roughness:.4}),[-.03,-.46,0]);
 add(K,tor(.24,.045),metal(0xe8edf3,.18),[0,1.3,0],[0,.5,0]);
 return{yaw:22,pitch:12,fill:.88}},
};
run(I);