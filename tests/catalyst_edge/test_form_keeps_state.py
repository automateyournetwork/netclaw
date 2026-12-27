"""A card refresh must never touch a form somebody is using (found 2026-12-27: the Packet capture form cleared itself)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import card_ext

JSDOM = Path(__file__).resolve().parents[2] / "ui" / "netclaw-visual" / "node_modules" / "jsdom"
pytestmark = pytest.mark.skipif(not (JSDOM.exists() and shutil.which("node")), reason="needs node + jsdom")

SCRIPT = r"""
const {JSDOM}=require(process.argv[2]);
const page=JSON.parse(require('fs').readFileSync(0,'utf8'));
const dom=new JSDOM('<body><div class=card id=c><span id=ext_pcap_note></span><div id=pcap_body></div></div></body>',{runScripts:'outside-only'});
const w=dom.window;
w.J=async()=>({available:true,mode:'switch',results:[{id:'a1',summary:'8 OSPF packets',note:'n',cleanup:'ok',decoded_by_switch:'row1\nrow2'}],pcaps:[],running:[],
  usage:{count:0,keep_max:3,bytes:0,total_max_bytes:1e7},caps:{duration_max:60,duration_default:30}});
w.esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
w.setInterval=()=>0;
const keep=page.keep, only='const EXTC={"pcap":{every:1,render:('+page.pcapjs+')}};\n';
w.eval(keep+only+page.loop+";window.__reset=()=>{_extAt.pcap=0};window.__load=loadExt;");
(async()=>{
  const doc=w.document, out={};
  await w.__load(true);
  const set=(id,v)=>{doc.getElementById(id).value=v};
  set('pcap_if','AppGigabitEthernet1/0/1');set('pcap_dst','224.0.0.5');doc.getElementById('pcap_proto').value='89';doc.getElementById('pcap_own').checked=true;set('pcap_dur','30');
  doc.querySelector('details').open=true;
  for(let i=0;i<3;i++){ w.__reset(); await w.__load(false); }          // three refreshes pass
  out.after={iface:doc.getElementById('pcap_if').value,dst:doc.getElementById('pcap_dst').value,proto:doc.getElementById('pcap_proto').value,own:doc.getElementById('pcap_own').checked,dur:doc.getElementById('pcap_dur').value,open:doc.querySelector('details').open};
  // while the person is typing in the card the refresh does not redraw at all
  const el=doc.getElementById('pcap_if'); el.focus(); const before=el; w.__reset(); await w.__load(false);
  out.sameNode=doc.getElementById('pcap_if')===before;
  console.log(JSON.stringify(out));
})();
"""


def test_filled_form_survives_several_refreshes(tmp_path):
    import ext_pcap
    src = card_ext.page_js()
    loop = src[src.index("const _extAt"):]
    keep = card_ext.FORM_KEEP_JS
    payload = json.dumps({"keep": keep, "pcapjs": ext_pcap.JS, "loop": loop})
    f = tmp_path / "t.js"
    f.write_text(SCRIPT)
    r = subprocess.run(["node", str(f), str(JSDOM)], input=payload, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["after"] == {"iface": "AppGigabitEthernet1/0/1", "dst": "224.0.0.5", "proto": "89", "own": True, "dur": "30", "open": True}
    assert out["sameNode"] is True
