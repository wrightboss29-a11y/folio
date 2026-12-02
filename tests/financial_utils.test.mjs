import test from 'node:test';
import assert from 'node:assert/strict';
import {freeCashFlow} from '../src/financialUtils.ts';
const cash={period_start:'2026-01-01',period_end:'2026-03-31',period_type:'quarter',unit:'USD',value:100};
test('free cash flow combines only matching reported periods and units',()=>{
 assert.equal(freeCashFlow(cash,{...cash,value:30}),70);
 assert.equal(freeCashFlow(cash,{...cash,value:-30}),70);
 assert.equal(freeCashFlow(cash,{...cash,period_start:'2026-01-02',value:30}),null);
 assert.equal(freeCashFlow(cash,{...cash,unit:'EUR',value:30}),null);
 assert.equal(freeCashFlow({...cash,period_start:''},cash),null);
 assert.equal(freeCashFlow(cash,undefined),null);
});
