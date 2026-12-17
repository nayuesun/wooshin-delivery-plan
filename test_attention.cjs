const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const template=fs.readFileSync('templates/index.html','utf8');
const script=template.match(/<script>([\s\S]*?)<\/script>/)[1];
const dates=['2026-12-30','2026-12-31','2027-01-01','2027-01-02'];
const part=(code,stock,values)=>({code,name:'Part '+code,warehouse:'창고',category:'2.상품',production:{customer:'기아',stock,values:values.map(()=>0),total:0},shipping:{customer:'우신',stock:50,values,total:values.reduce((a,b)=>a+b,0)}});
const data=[part('A',0,[0,10,20,30]),part('B',600,[0,400,600,800]),part('C',0,[0,0,0,10]),part('D',5,[0,10,0,0]),part('E',0,[0,0,0,0])];
const elements={};const element=id=>elements[id]??=( {textContent:'',innerHTML:'',value:'',checked:false,append(){},addEventListener(){}} );
element('plan-data').textContent=JSON.stringify(data);element('plan-meta').textContent=JSON.stringify({baseDate:dates[0],dates});
const ctx=vm.createContext({document:{getElementById:element,createElement:()=>({})},window:{print(){}},console,Blob,URL,setTimeout});
vm.runInContext(script,ctx);
assert.equal(vm.runInContext('typeof attentionEntries',ctx),'function','Attention lists must classify shortage and urgent plans');
ctx.fixtures=data;ctx.fixtureDates=dates;
const result=expr=>JSON.parse(JSON.stringify(vm.runInContext(expr,ctx)));
const shortages=result('attentionEntries(fixtures,fixtureDates,false)');
assert.deepEqual(shortages.map(x=>x.item.code),['A','D','B','C']);
assert.deepEqual(shortages.find(x=>x.item.code==='B').plans,[{date:'2027-01-02',quantity:800,shortage:200}]);
const urgent=result('attentionEntries(fixtures,fixtureDates,true)');
assert.deepEqual(urgent.map(x=>x.item.code),['A']);
assert.deepEqual(urgent[0].plans.map(x=>x.date),['2026-12-31','2027-01-01']);
assert(element('shortage-list').innerHTML.includes('B'));
assert.equal(element('urgent-list').innerHTML,'<div class="part-tile" role="listitem">A<small>12/31 · 10개 부족</small><small>01/01 · 20개 부족</small></div>');
element('search').value='Part C';vm.runInContext('render()',ctx);
assert(!element('shortage-list').innerHTML.includes('>A<small>12/31 · 10개 부족</small><small>01/01 · 20개 부족</small></div>'));
assert.equal(element('shortage-list').innerHTML,'<div class="part-tile" role="listitem">C<small>01/02 · 10개 부족</small></div>');
assert(element('urgent-list').innerHTML.includes('없습니다'));
console.log('PASS: grouped shortage lists, shortage amounts, 3-day inclusive boundary across year-end, zero stock, zero shipment exclusion, positive-stock exclusion, search synchronization and empty state.');

for (const n of [-1,0,199,200,201]){
 ctx.check={name:'테스트',production:{stock:120,total:0},shipping:{stock:180,total:0}}
 ctx.check.production.total=300-n
 assert.equal(result('remaining(check)'),n)
 assert.equal(result('partName(check).includes("balance-low")'),n<200)
}
