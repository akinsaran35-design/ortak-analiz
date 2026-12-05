// Run from repository root: node basketbol/smoke-test.cjs
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(path.join(__dirname,name),'utf8');
const script=read('index.html').match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes=new Map();
const el=()=>({value:"",hidden:false,children:[],replaceChildren(){this.children=[]},append(...v){this.children.push(...v)}});
const document={getElementById(id){if(!nodes.has(id))nodes.set(id,el());return nodes.get(id)},createElement:el,createTextNode:x=>x};
const checks=new Function("document","window","navigator","location","matchMedia",script+`
const checks=[];function check(label,ok){checks.push({label,ok:!!ok})}
check("Insufficient data",predict("TR:BSL","A","B","2026-11-01")===null);
for(let i=1;i<=24;i++)games.push({date:"2026-10-"+String(i).padStart(2,"0"),league:"TR:BSL",home:i%2?"A":"B",away:i%2?"B":"A",home_score:84+i%8,away_score:76+i%7});
const p=predict("TR:BSL","A","B","2026-11-01");
check("Valid forecast",p&&Number.isFinite(p.total)&&p.p>=0&&p.p<=1);
check("Total",p&&p.total===p.hs+p.as);
check("Margin",p&&p.margin===p.hs-p.as);
check("Same team rejected",predict("TR:BSL","A","A","2026-11-01")===null);
check("Strict date cutoff",predict("TR:BSL","A","B","2026-10-20")===null);
games.push({date:"2026-11-02",league:"TR:BSL",home:"A",away:"B",home_score:200,away_score:1});
check("Future leakage",JSON.stringify(p)===JSON.stringify(predict("TR:BSL","A","B","2026-11-01")));
check("League isolation",predict("ES:ACB","A","B","2026-11-01")===null);
check("Invalid date",!validDate("2026-02-30"));
check("Negative score",!validate({date:"2026-10-01",league:"TR:BSL",home:"A",away:"B",home_score:-1,away_score:80}));
check("CDF symmetry",Math.abs(cdf(1)+cdf(-1)-1)<1e-9);
return checks;`)(document,{addEventListener(){}},{},{protocol:"https:"},()=>({matches:false}));
const m=JSON.parse(read('manifest.webmanifest'));
checks.push({label:"Standalone scope",ok:m.display==="standalone"&&m.scope==="./"&&m.start_url==="./"});
try{new Function(read('sw.js'));checks.push({label:"Service worker syntax",ok:true})}catch(e){checks.push({label:"Service worker syntax",ok:false})}
for(const check of checks){assert.ok(check.ok,check.label);console.log("PASS",check.label)}
console.log(checks.length+" checks passed; synthetic data only.");
