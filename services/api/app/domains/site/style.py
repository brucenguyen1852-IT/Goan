SITE_CSS = """
.big{font-size:clamp(30px,4vw,46px);line-height:1.1;letter-spacing:-.025em;margin:0 0 16px}
.go{display:flex;flex-wrap:wrap;align-items:center;gap:14px 24px}
.warm{background:var(--road);color:#1C0D03}.warm:hover{background:#FF8A42}
.part{padding:clamp(60px,8vw,104px) 0 0}
.end{padding-bottom:clamp(60px,8vw,104px)}
.part>p:not(.quiet){font-size:18px;color:var(--soft);max-width:38em}

.hero{position:relative;background:#071A30;color:#fff;overflow:hidden;height:580px}
.hero .scene{position:absolute;inset:0 0 86px;overflow:hidden}
.hero .sky{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:72% 100%}
.hero .scene:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(7,26,48,.72),rgba(7,26,48,0) 58%)}
.hero .lane{position:absolute;left:0;bottom:8%;width:200%;height:17.2%;background-repeat:repeat-x;background-position:0 100%;background-size:auto 100%;animation:lane 60s linear infinite}
.hero .car{position:absolute;bottom:3.2%;left:max(24px,calc(50% - 60px));height:15%;width:auto}
@keyframes lane{to{transform:translateX(-50%)}}
.hero .wrap{position:relative;z-index:1;padding-top:48px}
.hero h1{font-size:clamp(42px,5.6vw,70px);line-height:1.05;letter-spacing:-.03em;margin:0 0 16px;max-width:9.5em}
.hero p{font-size:20px;color:#DCE9F5;max-width:27em;margin:0}

.book{position:relative;z-index:2;background:#fff;border-radius:20px;box-shadow:0 18px 44px rgba(7,26,48,.18);color:var(--ink);padding:10px 28px 26px}
.hero+.wrap .book{margin-top:-92px}
.book .kind{display:flex;gap:28px;border-bottom:1px solid var(--line);margin-bottom:20px}
.book .kind button{background:none;color:var(--soft);border-radius:0;padding:16px 0 13px;border-bottom:3px solid transparent;margin-bottom:-1px}
.book .kind button:hover{color:var(--ink)}
.book .kind [aria-pressed=true]{color:var(--blue);border-color:var(--blue)}
.book form{display:grid;grid-template-columns:1.25fr 1.25fr .8fr auto;gap:14px;align-items:end;margin:0}
.book label,.ask label,.calc label{display:block;font-weight:700;font-size:15px;margin-bottom:6px}
.f{position:relative;min-width:0;scroll-margin-top:76px}
.f input,.f select,.f textarea{display:block;width:100%;height:54px;margin:0;padding:0 16px;border:1.5px solid #7D93A8;border-radius:12px;background:#fff;color:var(--ink);font:inherit;text-overflow:ellipsis}
.f textarea{height:104px;min-height:0;padding:12px 16px;resize:vertical}
.f select{appearance:none;padding-right:40px;background:#fff url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='9'%3E%3Cpath d='M1 1l6 6 6-6' fill='none' stroke='%231770B6' stroke-width='2.5'/%3E%3C/svg%3E") no-repeat right 16px center}
.f input:focus,.f select:focus,.f textarea:focus{outline:3px solid #9CC7EA;outline-offset:0;border-color:var(--blue)}
.f input::placeholder{color:#5F7488}
.book form>button{height:54px;padding:0 30px;white-space:nowrap}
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
.price{display:grid;grid-template-columns:minmax(220px,.8fr) 1.3fr auto;gap:18px 48px;align-items:center;border-top:1px solid var(--line);margin-top:22px;padding-top:22px}
.price .sum b{display:block;font-size:44px;line-height:1.05;letter-spacing:-.03em;font-weight:800}
.price .sum span{color:var(--soft)}
.price dl{margin:0;display:grid;grid-template-columns:1fr auto;gap:4px 24px}.price dd{margin:0;text-align:right;font-weight:700}
.price dl+p,.price .more{margin:8px 0 0;color:var(--soft);font-size:15px}
[hidden]{display:none!important}

.svc{display:grid;grid-template-columns:1.02fr 1fr;gap:20px 64px;align-items:stretch;margin-top:28px}
.svc .main{background:#DDEDFA;border-radius:28px;padding:40px 40px 0;text-decoration:none;color:var(--ink);display:grid;grid-template-columns:1fr 210px;gap:20px;overflow:hidden;min-height:400px}
.svc .main h3{font-size:32px;line-height:1.12;letter-spacing:-.02em;margin:0 0 10px}.svc .main p{color:#38536B;font-size:18px}
.svc .main .phone{align-self:end;width:210px;border-radius:30px 30px 0 0;border-width:7px 7px 0;aspect-ratio:390/600}
.more-link{font-weight:700;color:#125C95;text-decoration:underline;text-underline-offset:4px}
a:hover>.more-link,a:hover .more-link{color:var(--deep)}
.svc ul{list-style:none;margin:0;padding:0;display:grid}
.svc li{border-top:1px solid var(--line);display:grid}.svc li:last-child{border-bottom:1px solid var(--line)}
.svc li a{display:grid;grid-template-columns:72px 1fr;gap:22px;align-items:center;text-decoration:none;color:var(--ink);padding:18px 0}
.svc li img{width:72px;height:72px;object-fit:contain;display:block}
.svc li h3{margin:0 0 2px;font-size:22px}.svc li p{margin:0;color:var(--soft)}
.svc li a:hover h3{color:var(--blue)}

.steps{list-style:none;counter-reset:s;margin:28px 0 0;padding:0;display:grid;grid-template-columns:repeat(4,1fr);gap:28px}
.steps li{counter-increment:s;border-top:4px solid var(--road);padding-top:16px}
.steps li:before{content:counter(s) ".";font-weight:800;color:var(--soft);display:block}
.steps h3{margin:2px 0 4px;font-size:20px}.steps p{margin:0;color:var(--soft);font-size:16px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:clamp(32px,7vw,96px);align-items:center;padding:clamp(60px,8vw,104px) 0 0}
.row.flip>:first-child{order:2}
.row p{color:var(--soft);font-size:18px;max-width:33em}
.phone{justify-self:center;width:min(300px,82%);border-radius:40px;border:9px solid #10243A;overflow:hidden;background:#10243A;aspect-ratio:390/760}
.phone img{display:block;width:100%;height:100%;object-fit:cover;object-position:top}
.stage{background:#FDE9DC;border-radius:28px;display:grid;padding:44px 0 0;overflow:hidden;height:500px;align-items:start}
.stage.cool{background:#DDEDFA}.stage.low{padding:0 0 44px;align-items:end}.stage.low img{object-position:bottom}
.ticks{list-style:none;margin:0 0 24px;padding:0;display:grid;gap:12px;font-size:18px}
.ticks li{padding-left:34px;position:relative}
.ticks li:before{content:"";position:absolute;left:2px;top:6px;width:16px;height:9px;border:solid var(--blue);border-width:0 0 3.5px 3.5px;transform:rotate(-45deg)}
.facts{display:grid;grid-template-columns:repeat(2,1fr);gap:0 64px;margin:24px 0 0}
.facts div{border-top:1px solid var(--line);padding:18px 0}.facts dt{font-weight:800;font-size:19px}.facts dd{margin:2px 0 0;color:var(--soft)}
.safe{background:var(--deep);color:#fff;margin-top:clamp(60px,8vw,104px);padding:clamp(56px,7vw,88px) 0}
.safe .big{max-width:14em}.safe .facts div{border-color:#2C5C87}.safe .facts dd{color:#CFE1F1}
.safe .go{margin-top:26px}.safe .go a{color:#fff;font-weight:700;text-underline-offset:4px}
.join{display:grid;grid-template-columns:1fr 1fr;gap:20px;padding:clamp(60px,8vw,104px) 0 0}
.join a{display:grid;grid-template-columns:1fr auto;gap:12px;align-items:center;border-radius:24px;padding:34px;text-decoration:none;color:var(--ink);background:#DDEDFA}
.join a:last-child{background:#FDE9DC}
.join h2{margin:0 0 6px;font-size:26px}.join p{margin:0 0 14px;color:#38536B}
.join img{width:112px;height:112px;object-fit:contain}
.apps{padding:clamp(60px,8vw,104px) 0;scroll-margin-top:60px}
.apps .two{display:grid;grid-template-columns:1fr 1fr;gap:0 64px;margin-top:28px}
.app{display:grid;grid-template-columns:148px 1fr;gap:24px;align-items:center;padding:24px 0;border-top:1px solid var(--line)}
.app img{width:148px;height:148px;display:block}
.app h3{margin:0 0 4px;font-size:21px}.app p{margin:0 0 14px;color:var(--soft);font-size:16px}

.lead{background:var(--deep);color:#fff;overflow:hidden}
.lead .wrap{display:grid;grid-template-columns:1.1fr .9fr;gap:40px;align-items:center;min-height:460px}
.lead.over .wrap{padding-bottom:92px}.lead.over .phone{margin-bottom:-92px}
.lead+.wrap>.book{margin-top:-92px}
.lead h1{font-size:clamp(38px,5vw,60px);line-height:1.06;letter-spacing:-.03em}
.lead p{font-size:19px;color:#D6E7F6;max-width:32em;margin-bottom:24px}
.lead.slim .wrap{min-height:0;padding-top:56px;padding-bottom:56px}.lead.slim p{margin:0}.lead a:not(.button){color:#fff}
.lift{margin:28px 0 0}.ticks.plain li{padding:0}.ticks.plain li:before{display:none}
.facts.one{grid-template-columns:1fr}.svc.wide3{grid-template-columns:1fr}.svc.wide3 ul{grid-template-columns:repeat(3,1fr);gap:0 40px}.svc.wide3 li{border:solid var(--line);border-width:1px 0}
.lead .phone{align-self:end;border-bottom:0;border-radius:40px 40px 0 0;aspect-ratio:390/560;margin-top:52px}
.lead .art{justify-self:center;width:min(280px,60%);height:auto}
.plate{justify-self:center;background:#fff;color:var(--ink);border-radius:20px;padding:22px 22px 18px;text-align:center;width:280px}
.plate img{display:block;width:236px;height:236px}.plate b{display:block;font-size:19px;margin-top:8px}

.sheet{overflow-x:auto;margin:20px 0 8px}
.sheet table{margin:0;min-width:560px}
.sheet th,.sheet td{padding:15px 24px 15px 0;border-bottom:1px solid var(--line);white-space:normal}
.sheet thead th{font-weight:800;border-bottom:2px solid var(--ink);vertical-align:bottom;font-size:18px}
.sheet thead span{display:block;font-weight:500;font-size:15px;color:var(--soft)}
.sheet tbody td{font-weight:800;font-size:19px;font-variant-numeric:tabular-nums;white-space:nowrap}
.sheet tbody th{font-weight:500}

.calc{display:grid;grid-template-columns:1fr 1fr;gap:28px 64px;background:var(--wash);border-radius:28px;padding:40px;margin-top:26px;align-items:center}
.calc .in{display:grid;gap:22px}
.calc label{display:flex;justify-content:space-between;font-size:17px}.calc output{color:var(--blue);font-weight:800}
.calc input[type=range]{width:100%;accent-color:var(--blue);height:28px;margin:0}
.calc .out b{display:block;font-size:clamp(38px,5vw,58px);line-height:1.05;letter-spacing:-.03em}
.calc .out p{color:var(--soft);margin:10px 0 0}

.ask{display:grid;grid-template-columns:1fr 1.1fr;gap:28px 80px;padding-top:clamp(60px,8vw,104px);scroll-margin-top:40px}
.ask form{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:0;align-content:start}
.ask .full{grid-column:1/-1}.ask p{color:var(--soft);font-size:18px}.ask .say{color:var(--ink);font-size:17px;margin:0}.ask .say.bad{color:#B3261E}

.faq details{border-bottom:1px solid var(--line)}
.faq summary{cursor:pointer;font-weight:700;font-size:18px;padding:16px 34px 16px 0;list-style:none;position:relative}
.faq summary::-webkit-details-marker{display:none}
.faq summary:after{content:"";position:absolute;right:6px;top:24px;width:9px;height:9px;border:solid var(--blue);border-width:0 2.5px 2.5px 0;transform:rotate(45deg)}
.faq details[open] summary:after{transform:rotate(225deg);top:28px}
.faq details p{color:var(--soft);max-width:44em}
.qa{display:grid;grid-template-columns:.8fr 1.4fr;gap:24px 80px}

@media (max-width:1020px){
.book form{grid-template-columns:1fr 1fr}.price{grid-template-columns:1fr 1fr}.price .go{grid-column:1/-1}
.svc,.svc.wide3 ul{grid-template-columns:minmax(0,1fr)}.svc.wide3 li+li{border-top:0}
}
@media (max-width:860px){
.hero{--scene:clamp(132px,24vw,200px);height:auto;padding-bottom:calc(var(--scene) + 54px)}.hero .scene{inset:auto 0 62px;height:var(--scene)}.hero .scene .sky{mask-image:linear-gradient(transparent 14%,#000 42%);-webkit-mask-image:linear-gradient(transparent 14%,#000 42%)}
.hero .scene:after{display:none}.hero .sky{object-position:80% 100%}
.hero .wrap{padding-top:24px}.hero p{font-size:18px}.hero .car{left:24px;height:16%}
.hero+.wrap .book{margin-top:-58px}
.book{padding:6px 18px 20px}
.book .kind{gap:22px}.book .kind button{font-size:16px}
.book form,.price{grid-template-columns:minmax(0,1fr)}.map>div{height:340px}.price .go .button{width:100%;text-align:center}
.svc .main{padding:28px 24px 0;grid-template-columns:1fr;min-height:0}.svc .main .phone{height:270px;justify-self:center}
.row,.join,.apps .two,.lead .wrap,.facts,.calc,.ask,.qa{grid-template-columns:minmax(0,1fr)}.row.flip>:first-child{order:0}
.stage{height:430px}.lead .wrap{padding-top:36px;gap:20px;min-height:0}.lead .phone{margin-top:0;width:250px;aspect-ratio:390/440}
.lead .art{width:150px;margin-bottom:28px}.lead.over .art{margin-bottom:0}
.plate{width:220px;margin-bottom:32px}.plate img{width:176px;height:176px}
.steps{grid-template-columns:1fr}.app{grid-template-columns:minmax(0,1fr)}.app img,.apps .far{display:none}.app .button{display:block;text-align:center}.join a{padding:26px 22px}.join img{width:78px;height:78px}
.calc{padding:26px 20px}
}
@media (max-width:520px){.sheet table{min-width:0}.sheet th,.sheet td{padding:12px 8px 12px 0;font-size:15px}.sheet thead th{font-size:15px}.sheet thead span{font-size:13px}.sheet tbody td{font-size:15px}.ask form{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){.hero .lane{animation:none}}
"""
