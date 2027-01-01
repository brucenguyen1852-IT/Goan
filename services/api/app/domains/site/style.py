SITE_CSS = """
.big{font-size:clamp(29px,3.6vw,44px);line-height:1.16;letter-spacing:-.03em;margin:0 0 18px}
.go{display:flex;flex-wrap:wrap;align-items:center;gap:14px 24px}
.warm{background:var(--road);color:#1C0D03}.warm:hover{background:#FF8A42}
.onward{font-weight:600;text-decoration:underline;text-underline-offset:5px;text-decoration-thickness:2px;text-decoration-color:var(--road)}
.part{padding:clamp(64px,8vw,112px) 0 0}
.end{padding-bottom:clamp(64px,8vw,112px)}
.part>p:not(.quiet){font-size:18px;color:var(--soft);max-width:38em}
.shot{display:block;width:100%;height:100%;object-fit:cover}

.hero{position:relative;background:var(--night);color:#fff;isolation:isolate}
.hero>.shot{position:absolute;right:0;top:0;width:70%;height:100%;max-height:860px;z-index:-1;-webkit-mask-composite:source-in;mask-composite:intersect;-webkit-mask-image:linear-gradient(90deg,transparent 4%,rgba(0,0,0,.3) 24%,#000 56%),linear-gradient(#000 740px,transparent 860px);mask-image:linear-gradient(90deg,transparent 4%,rgba(0,0,0,.3) 24%,#000 56%),linear-gradient(#000 740px,transparent 860px)}
.hero .wrap{position:relative;padding-top:52px;padding-bottom:60px;min-height:520px}
.hero.tall .wrap{min-height:660px}
.hero h1{font-size:clamp(38px,4.7vw,62px);line-height:1.08;letter-spacing:-.04em;margin:0 0 14px;max-width:9.6em}
.hero .wrap>p{font-size:18px;color:#DDE7F1;max-width:23em;margin:0 0 26px;text-wrap:pretty}
.hero.slim .wrap{min-height:0}.hero.slim .wrap>p{margin:0;max-width:38em}.hero .go a:not(.button){color:#fff}
.plate{position:absolute;right:24px;bottom:48px;background:#fff;color:var(--ink);border-radius:14px;padding:16px;width:164px;text-align:center}
.plate img{display:block;width:132px;height:132px}.plate b{display:block;font-weight:600;font-size:15px;line-height:1.3;margin-top:8px}

.book{position:relative;background:#fff;border-radius:16px;color:var(--ink);padding:6px 24px 24px;width:432px;max-width:100%;scroll-margin-top:96px}
.book .kind{display:flex;gap:26px;border-bottom:1px solid var(--line);margin-bottom:18px}
.book .kind button{background:none;color:var(--soft);border-radius:0;padding:15px 0 12px;border-bottom:3px solid transparent;margin-bottom:-1px}
.book .kind button:hover{color:var(--ink)}
.book .kind [aria-pressed=true]{color:var(--ink);border-color:var(--road)}
.book.hire{padding-top:20px}.hire h2{font-size:21px;margin:0}.hire dl{display:grid;grid-template-columns:1fr auto;margin:12px 0 0;font-size:19px}.hire dt,.hire dd{margin:0;padding:12px 0;border-top:1px solid var(--line)}.hire dd{font-weight:700}.hire p{margin:4px 0 18px;color:var(--soft);font-size:15px}.hire .button{display:block;text-align:center}
.book form{display:grid;grid-template-columns:1fr auto;gap:14px;align-items:end;margin:0}
.book form>.f:nth-child(-n+2){grid-column:1/-1}
.book label,.ask label,.calc label{display:block;font-weight:600;font-size:15px;margin-bottom:6px}
.f{position:relative;min-width:0;scroll-margin-top:76px}
.f input,.f select,.f textarea{display:block;width:100%;height:54px;margin:0;padding:0 16px;border:1.5px solid #7D93A8;border-radius:12px;background:#fff;color:var(--ink);font:inherit;text-overflow:ellipsis}
.f textarea{height:104px;min-height:0;padding:12px 16px;resize:vertical}
.f select{appearance:none;padding-right:40px;background:#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='9'%3E%3Cpath d='M1 1l6 6 6-6' fill='none' stroke='%231770B6' stroke-width='2.5'/%3E%3C/svg%3E") no-repeat right 16px center}
.f input:focus,.f select:focus,.f textarea:focus{outline:3px solid #9CC7EA;outline-offset:0;border-color:var(--blue)}
.f input::placeholder{color:#5F7488}
.book form>button{height:54px;padding:0 28px;white-space:nowrap}
.list{position:absolute;left:0;right:0;top:100%;margin-top:6px;scroll-margin-bottom:16px;z-index:9;background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:0 18px 40px rgba(7,26,48,.2);overflow:hidden;min-width:min(340px,calc(100vw - 72px))}
.list ul{list-style:none;margin:0;padding:6px;max-height:330px;overflow:auto}
.list li{padding:9px 12px;border-radius:9px;cursor:pointer;line-height:1.35}
.list li b{display:block}.list li span{color:var(--soft);font-size:15px}
.list li[aria-selected=true],.list li:hover{background:var(--wash)}
.list p{margin:0;padding:8px 18px;border-top:1px solid var(--line);color:var(--soft);font-size:14px}
.say{margin:14px 0 0;font-weight:700}.say.bad{color:#B3261E}.say:empty{display:none}
.map{position:relative;margin-top:20px;border-radius:16px;overflow:hidden;border:1px solid var(--line)}
.map>div{height:360px;background:#F1F3F6}
.map>p{position:absolute;left:12px;top:12px;margin:0;max-width:calc(100% - 76px);background:#fff;color:var(--ink);font-size:15px;font-weight:600;line-height:1.35;padding:9px 14px;border-radius:12px;box-shadow:0 4px 14px rgba(7,26,48,.18);pointer-events:none}
.pin{cursor:grab;line-height:0;filter:drop-shadow(0 3px 5px rgba(7,26,48,.35))}.pin:active{cursor:grabbing}.pin.from{color:var(--blue)}.pin.to{color:#F87121}
.maplibregl-map{position:relative;overflow:hidden;font:12px/20px inherit;-webkit-tap-highlight-color:transparent}
.maplibregl-canvas-container,.maplibregl-canvas,.maplibregl-marker{position:absolute;left:0;top:0}.maplibregl-canvas-container{width:100%;height:100%}
.maplibregl-canvas-container.maplibregl-interactive{cursor:grab;user-select:none}.maplibregl-cooperative-gestures .maplibregl-canvas-container,.maplibregl-cooperative-gestures .maplibregl-canvas{touch-action:pan-x pan-y}
.maplibregl-marker{will-change:transform;touch-action:none;z-index:1}
.maplibregl-ctrl-top-right,.maplibregl-ctrl-bottom-right{position:absolute;right:12px;z-index:2}.maplibregl-ctrl-top-right{top:12px}.maplibregl-ctrl-bottom-right{bottom:8px}.maplibregl-ctrl-top-left,.maplibregl-ctrl-bottom-left{display:none}
.maplibregl-ctrl-group{background:#fff;border-radius:12px;box-shadow:0 4px 14px rgba(7,26,48,.18);overflow:hidden}
.maplibregl-ctrl-group button{display:grid;place-items:center;width:44px;height:44px;padding:0;border-radius:0;background:#fff;color:var(--ink);font-size:24px;line-height:1}.maplibregl-ctrl-group button+button{border-top:1px solid var(--line)}
.maplibregl-ctrl-group button:hover{background:var(--wash)}.maplibregl-ctrl-group button:disabled{opacity:.4}.maplibregl-ctrl-zoom-in:before{content:"+"}.maplibregl-ctrl-zoom-out:before{content:"−"}
.maplibregl-ctrl-attrib{background:rgba(255,255,255,.88);border-radius:8px;padding:1px 8px;font-size:12px}.maplibregl-ctrl-attrib summary{display:none}.maplibregl-ctrl-attrib a{color:var(--soft)}
.maplibregl-cooperative-gesture-screen{position:absolute;inset:0;display:grid;place-items:center;text-align:center;padding:16px;background:rgba(7,26,48,.55);color:#fff;font-size:18px;font-weight:700;opacity:0;pointer-events:none;transition:opacity .4s;z-index:3}.maplibregl-cooperative-gesture-screen.maplibregl-show{opacity:1}
.maplibregl-cooperative-gesture-screen .maplibregl-mobile-message{display:none}
@media (hover:none){.maplibregl-cooperative-gesture-screen .maplibregl-desktop-message{display:none}.maplibregl-cooperative-gesture-screen .maplibregl-mobile-message{display:block}}
.price{border-top:1px solid var(--line);margin-top:20px;padding-top:18px;display:grid;gap:14px}
.price .sum b{display:block;font-size:42px;line-height:1.05;letter-spacing:-.04em;font-weight:700}
.price .sum span,.price p{color:var(--soft)}.price .go .button{width:100%;text-align:center}
.price dl{margin:0;display:grid;grid-template-columns:1fr auto;gap:4px 24px;font-size:16px}.price dd{margin:0;text-align:right;font-weight:600}
.price p,.price dl+p{margin:8px 0 0;font-size:14.5px;line-height:1.5}
[hidden]{display:none!important}
@media (min-width:861px){
.book:has(.map:not([hidden])){width:100%;display:grid;grid-template-columns:minmax(320px,384px) minmax(0,1fr);grid-template-rows:auto auto auto auto 1fr;column-gap:28px;padding-bottom:28px}
.book:has(.map:not([hidden]))>*{grid-column:1}
.book:has(.map:not([hidden]))>.map{grid-column:2;grid-row:1/-1;margin-top:18px;min-height:460px}
.book:has(.map:not([hidden]))>.map>div{height:100%}
}

.svc{display:grid;grid-template-columns:1.16fr 1fr;gap:20px 56px;margin-top:32px}
.svc a,.three a{color:var(--ink);text-decoration:none}
.svc .shot,.three .shot{border-radius:14px;transition:filter .2s}
.svc a:hover .shot,.three a:hover .shot{filter:brightness(1.12)}
.svc h3,.three h3{font-size:21px;line-height:1.25;letter-spacing:-.02em;margin:0 0 4px}
.svc a:hover h3,.three a:hover h3{color:var(--blue)}
.svc p,.three p{margin:0;color:var(--soft);text-wrap:pretty}
.svc .main{display:flex;flex-direction:column}
.svc .main .shot{flex:1;height:auto;min-height:0;aspect-ratio:3/2}.svc .main h3{font-size:28px;margin:20px 0 4px}
.svc ul,.three{list-style:none;margin:0;padding:0;display:grid}
.svc ul{gap:24px}
.svc li a{display:grid;grid-template-columns:160px 1fr;gap:24px;align-items:center}
.svc li .shot{aspect-ratio:4/3;height:auto}
.three{grid-template-columns:repeat(3,1fr);gap:32px;margin-top:28px}
.three .shot{aspect-ratio:3/2;height:auto;margin-bottom:16px}

.steps{list-style:none;counter-reset:s;margin:32px 0 0;padding:0;display:grid;grid-template-columns:repeat(4,1fr)}
.steps li{counter-increment:s;position:relative;padding:58px 28px 0 0}
.steps li:before{content:counter(s);position:absolute;left:0;top:0;width:40px;height:40px;border-radius:50%;background:var(--blue);color:#fff;font-weight:700;display:grid;place-items:center;z-index:1}
.steps li:not(:last-child):after{content:"";position:absolute;left:40px;right:0;top:18px;height:4px;background:repeating-linear-gradient(90deg,var(--road) 0 14px,transparent 14px 24px)}
.steps h3{margin:0 0 4px;font-size:19px;letter-spacing:-.01em}.steps p{margin:0;color:var(--soft);font-size:16px}
.steps.down{grid-template-columns:1fr}
.steps.down li{padding:6px 0 38px 66px}.steps.down li:last-child{padding-bottom:0}
.steps.down li:not(:last-child):after{left:18px;right:auto;top:40px;bottom:0;width:4px;height:auto;background:repeating-linear-gradient(180deg,var(--road) 0 14px,transparent 14px 24px)}
.steps.down h3{font-size:21px}.steps.down p{font-size:17px}
.trip{display:grid;grid-template-columns:460px 1fr;gap:clamp(40px,7vw,100px);align-items:center}
.trip .pic{height:560px}.trip .shot{border-radius:16px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:clamp(32px,7vw,96px);align-items:center;padding:clamp(64px,8vw,112px) 0 0}
.row.flip>:first-child{order:2}
.row.end{padding-bottom:clamp(64px,8vw,112px)}
.row .pic{height:420px}.row .pic .shot{border-radius:16px}
.steps p,.facts dd,.row p,.calc .out p{text-wrap:pretty}
.row p{color:var(--soft);font-size:18px;max-width:33em}
.phone{position:relative;justify-self:center;width:min(290px,80%);border-radius:38px;border:8px solid #0E1C2C;overflow:hidden;background:#0E1C2C;aspect-ratio:390/760}
.phone img{display:block;width:100%;height:100%;object-fit:cover;object-position:top}
.stage{position:relative;border-radius:16px;display:grid;padding:52px 0 0;overflow:hidden;height:560px;align-items:start}
.stage>.shot{position:absolute;inset:0}
.stage.low{padding:0 0 52px;align-items:end}.stage.low .phone img{object-position:bottom}
.ticks{list-style:none;margin:0 0 26px;padding:0;display:grid;gap:12px;font-size:17.5px}
.ticks li{padding-left:34px;position:relative}
.ticks li:before{content:"";position:absolute;left:2px;top:7px;width:15px;height:8px;border:solid var(--road);border-width:0 0 3px 3px;transform:rotate(-45deg)}
.ticks.plain li{padding:0}.ticks.plain li:before{display:none}
.facts{display:grid;grid-template-columns:repeat(2,1fr);gap:0 64px;margin:24px 0 0}
.facts div{border-top:1px solid var(--line);padding:18px 0}.facts dt{font-weight:700;font-size:18.5px;letter-spacing:-.01em}.facts dd{margin:3px 0 0;color:var(--soft)}
.facts.one{grid-template-columns:1fr}

.band{position:relative;background:var(--night);color:#fff;margin-top:clamp(64px,8vw,112px)}
.band>.shot{position:absolute;right:0;top:0;width:47%;height:100%}
.band .wrap{padding-top:clamp(56px,7vw,96px);padding-bottom:clamp(56px,7vw,96px)}
.band .wrap>div{width:47%}
.band .facts div{border-color:#2A3C52}.band .facts dd{color:#C3D1DF}
.band .onward{color:#fff;display:inline-block;margin-top:14px}
.join{display:grid;grid-template-columns:1fr 1fr;gap:24px;padding:clamp(64px,8vw,112px) 0 0}
.join a{position:relative;display:flex;align-items:flex-end;min-height:420px;border-radius:16px;overflow:hidden;color:#fff;text-decoration:none;background:var(--night)}
.join .shot{position:absolute;inset:0;transition:filter .2s}.join a:hover .shot{filter:brightness(1.15)}
.join a>div{position:relative;width:100%;padding:120px 32px 30px;background:linear-gradient(transparent,rgba(6,14,25,.9) 56%)}
.join h2{margin:0 0 6px;font-size:28px}.join p{margin:0 0 14px;color:#E3EBF3;max-width:26em}
.apps{background:var(--blue);color:#fff;margin-top:clamp(64px,8vw,112px);padding:clamp(52px,6vw,80px) 0;scroll-margin-top:80px}
.apps .two{display:grid;grid-template-columns:1fr 1fr;gap:24px 64px;margin-top:30px}
.app{display:grid;grid-template-columns:148px 1fr;gap:26px;align-items:center}
.app img{width:148px;height:148px;display:block;border-radius:12px;background:#fff;padding:6px}
.app h3{margin:0 0 4px;font-size:21px}.app p{margin:0 0 14px;color:#E4EFF9;font-size:16px}
.app .button{background:#fff;color:#0B4F86}.app .button:hover{background:#E4EFF9}

.lift{margin:36px 0 0}
.sheet{overflow-x:auto;margin:20px 0 8px}
.sheet table{margin:0;min-width:560px}
.sheet th,.sheet td{padding:15px 24px 15px 0;border-bottom:1px solid var(--line);white-space:normal}
.sheet thead th{font-weight:700;border-bottom:2px solid var(--ink);vertical-align:bottom;font-size:17.5px}
.sheet thead span{display:block;font-weight:400;font-size:15px;color:var(--soft)}
.sheet tbody td{font-weight:600;font-size:18.5px;font-variant-numeric:tabular-nums;white-space:nowrap}
.sheet tbody th{font-weight:400}

.calc{display:grid;grid-template-columns:1fr 1fr;gap:28px 64px;background:var(--wash);border-radius:16px;padding:40px;margin-top:26px;align-items:center}
.calc .in{display:grid;gap:22px}
.calc label{display:flex;justify-content:space-between;font-size:16.5px}.calc output{color:var(--blue);font-weight:700}
.calc input[type=range]{width:100%;accent-color:var(--blue);height:28px;margin:0}
.calc .out b{display:block;font-size:clamp(36px,4.6vw,54px);line-height:1.05;letter-spacing:-.04em}
.calc .out p{color:var(--soft);margin:10px 0 0}

.ask{display:grid;grid-template-columns:1fr 1.1fr;gap:28px 80px;padding-top:clamp(64px,8vw,112px);scroll-margin-top:40px}
.ask form{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:0;align-content:start}
.ask .full{grid-column:1/-1}.ask p{color:var(--soft);font-size:18px}.ask .say{color:var(--ink);font-size:17px;margin:0}.ask .say.bad{color:#B3261E}

.faq details{border-bottom:1px solid var(--line)}
.faq summary{cursor:pointer;font-weight:600;font-size:17.5px;padding:17px 34px 17px 0;list-style:none;position:relative}
.faq summary::-webkit-details-marker{display:none}
.faq summary:after{content:"";position:absolute;right:6px;top:24px;width:9px;height:9px;border:solid var(--blue);border-width:0 2.5px 2.5px 0;transform:rotate(45deg)}
.faq details[open] summary:after{transform:rotate(225deg);top:28px}
.faq details p{color:var(--soft);max-width:44em}
.qa{display:grid;grid-template-columns:.8fr 1.4fr;gap:24px 80px}

@media (max-width:1140px){.ask form{grid-template-columns:minmax(0,1fr)}.ask form>*{grid-column:1/-1}}
@media (max-width:1020px){
.svc,.three{grid-template-columns:minmax(0,1fr)}.svc{gap:32px}.svc .main .shot{flex:none}
.three a{display:grid;grid-template-columns:200px 1fr;gap:24px;align-items:center}.three .shot{margin:0}
.trip{grid-template-columns:minmax(0,1fr) minmax(0,1.2fr)}.steps:not(.down){grid-template-columns:1fr 1fr;row-gap:32px}
}
@media (min-width:861px) and (max-width:1020px){.steps:not(.down) li:nth-child(2):after{display:none}}
@media (max-width:860px){
.hero>.shot{width:100%;height:330px;-webkit-mask-image:linear-gradient(#000 38%,transparent);mask-image:linear-gradient(#000 38%,transparent)}
.hero .wrap,.hero.tall .wrap{min-height:0;padding-top:226px;padding-bottom:36px}.hero.slim .wrap{padding-top:40px}
.hero h1{margin-bottom:10px;text-shadow:0 1px 18px rgba(10,22,38,.7)}.hero .wrap>p{font-size:17px;margin-bottom:22px}
.plate{position:static;margin-top:28px}
.book{width:100%;padding:4px 18px 20px}.book .kind button{font-size:16px}.map>div{height:340px}
.svc li a,.three a{grid-template-columns:128px 1fr;gap:16px}.svc h3,.three h3{font-size:19px}.svc .main h3{font-size:24px}.svc p,.three p{font-size:16px}
.trip,.row,.join,.apps .two,.facts,.calc,.ask,.qa{grid-template-columns:minmax(0,1fr)}.row.flip>:first-child{order:0}
.trip .pic,.row .pic{height:300px}.stage{height:460px}
.band>.shot{position:static;width:100%;height:280px}.band .wrap>div{width:auto}.band .wrap{padding-top:36px}
.steps:not(.down){grid-template-columns:1fr;row-gap:0}.steps:not(.down) li{padding:6px 0 32px 60px}.steps:not(.down) li:last-child{padding-bottom:0}
.steps:not(.down) li:not(:last-child):after{left:18px;right:auto;top:40px;bottom:0;width:4px;height:auto;background:repeating-linear-gradient(180deg,var(--road) 0 14px,transparent 14px 24px)}
.join a{min-height:330px}.join a>div{padding:100px 22px 24px}
.app{grid-template-columns:minmax(0,1fr)}.app img,.apps .far{display:none}.app .button{display:block;text-align:center}
.calc{padding:26px 20px}
}
@media (max-width:640px){.sheet table{min-width:0}}
@media (max-width:520px){.sheet th,.sheet td{padding:12px 8px 12px 0;font-size:15px}.sheet thead th{font-size:15px}.sheet thead span{font-size:13px}.sheet tbody td{font-size:15px}.ask form{grid-template-columns:1fr}}
@media (max-width:430px){.book form{grid-template-columns:minmax(0,1fr)}}
@media (max-width:350px){.sheet th,.sheet td{padding-right:5px;font-size:13.5px}.sheet thead th,.sheet tbody td{font-size:13.5px;letter-spacing:-.02em}}
@media (prefers-reduced-motion:reduce){.shot{transition:none!important}}
"""
