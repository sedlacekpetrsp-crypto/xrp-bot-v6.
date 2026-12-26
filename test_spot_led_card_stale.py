"""Offline JS regression: a stale/failed response must clear secondary PAPER figures."""
import json
import shutil
import subprocess
import unittest
from research import spot_led_forward as v2, spot_led_forward_v3 as v3

NODE_TEST = r'''
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
const cards = JSON.parse(fs.readFileSync(0, 'utf8'));
(async () => {
  for (const [i, card] of cards.entries()) {
    const nodes = {}, prefix = i === 0 ? 'spotLedForward' : 'spotLedV3';
    let next, callback, fetchImpl=null;
    const account = {halted:false,daily:{},positions:{},trades:10,fresh_quotes:12,
      incomplete_cost_trades:8,net_pnl:0,funnel:{observed:120}};
    const healthy = {account,healthy:true,net_cost_verifiable:false,universe_size:60,
      quarantine:{cash:9980,equity:9975,pnl_incl_quarantine:-20,quarantined:8,trades:10,share:.8,warning:true}};
    next = healthy;
    vm.runInNewContext(card.match(/<script>([\s\S]*?)<\/script>/)[1], {
      document:{hidden:false,getElementById:id=>nodes[id]??={textContent:'',style:{}}},
      fetch:(...x)=>fetchImpl?fetchImpl(...x):(async()=>{if(next instanceof Error)throw next;return {json:async()=>next};})(),
      setInterval:fn=>{callback=fn;}
    });
    const flush = ()=>new Promise(resolve=>setImmediate(resolve));
    const refresh = async payload=>{next=payload;await callback();await flush();};
    const q=()=>nodes[prefix+'Q'];
    const assertCleared=()=>{assert.equal(q().textContent,'');assert.equal(q().style.color,'');
      if(i===1)assert.equal(nodes[prefix+'Funnel'].textContent,'');};
    await flush();assert.match(q().textContent,/80 %/);assert.notEqual(q().style.color,'');
    await refresh({account:null,healthy:false});assertCleared();
    await refresh(healthy);assert.match(q().textContent,/80 %/);
    await refresh({...healthy,quarantine:null});assert.equal(q().textContent,'');assert.equal(q().style.color,'');
    await refresh(healthy);assert.match(q().textContent,/80 %/);
    await refresh(new Error('network unavailable'));assertCleared();
    await refresh(healthy);assert.match(q().textContent,/80 %/);
    // Dot DOT-20261226-0953-PR173: overlapping refreshes; A (healthy) resolves after B (unhealthy).
    for (const late of [healthy, new Error('late failure')]) {
      let resolveA, resolveB;
      next = {deferred:true};
      const pending=[];
      const ctxFetch = ()=>new Promise((res,rej)=>pending.push({res,rej}));
      fetchImpl = ctxFetch;
      const a=callback(); const b=callback();
      [resolveA,resolveB]=pending;
      resolveB.res({json:async()=>({account:null,healthy:false})}); await b; await flush();
      assertCleared(); assert.equal(nodes[prefix+'Info'].textContent,'Čeká / neověřený stav dat');
      if (late instanceof Error) resolveA.rej(late); else resolveA.res({json:async()=>late});
      await a; await flush();
      assertCleared(); assert.equal(nodes[prefix+'Info'].textContent,'Čeká / neověřený stav dat');
      fetchImpl = null; await refresh(healthy); assert.match(q().textContent,/80 %/);
    }
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
'''


@unittest.skipUnless(shutil.which('node'), 'Node.js required for offline browser-script regression')
class CardStaleTests(unittest.TestCase):
    def test_unavailable_or_missing_quarantine_clears_previous_figures(self):
        proc = subprocess.run(['node', '-e', NODE_TEST], input=json.dumps([v2.CARD, v3.CARD]),
                              text=True, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
