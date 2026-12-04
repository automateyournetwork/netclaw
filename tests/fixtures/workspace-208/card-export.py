"""Read an explicitly exported R19 metadata file and exercise 062 ingestion and 064 peer visibility."""
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys
from types import SimpleNamespace

root = Path(__file__).resolve().parents[3]
cardfile = Path(sys.argv[1]).resolve()
work = Path(os.environ['RAG_DATA_DIR'])
assert work.is_absolute() and not work.exists()
work.mkdir(mode=0o700)
sys.path.insert(0, str(root / 'mcp-servers/rag-mcp'))
sys.path.insert(0, str(root / 'mcp-servers/protocol-mcp'))
import rag_mcp_server as rag
from bgp.federation import knowledge
from bgp.federation.inventory import InventoryBuilder
from tokenizers import Tokenizer

model = Path(os.environ['NETCLAW_MODEL_DIR'])
encoder = runpy.run_path(str(root / 'scripts/team-knowledge-embed.py'))['encode']
tokenizer = Tokenizer.from_file(str(model/'tokenizer.json'))
# Use the same pinned, pretrained local encoder used for the team search.
rag.embedder = SimpleNamespace(embed_passages=lambda texts: [encoder(model,t) for t in texts],
                               count_tokens=lambda text: len(tokenizer.encode(text).ids))
card = json.loads(cardfile.read_text())
assert set(card) == {'id','digest','title','type','approvedAt'}
db = sqlite3.connect(':memory:')
db.row_factory = sqlite3.Row
db.execute('CREATE TABLE visibility_setting(item_type TEXT,item_name TEXT,visibility TEXT,peer_list TEXT)')
builder = InventoryBuilder.__new__(InventoryBuilder)
builder.manager = SimpleNamespace(_conn=db)
db.execute("INSERT INTO visibility_setting VALUES ('knowledge','documents','selected_peers',?)",(json.dumps(['allowed-peer']),))
assert builder._load_knowledge('allowed-peer') == []
result = rag.rag_ingest(str(cardfile), title=card['title'], source='explicit-team-card-export')
assert result['success'], result['error']
assert result['audit']['status'] == 'recorded'
visible = builder._load_knowledge('allowed-peer')
assert len(visible)==1 and card['title'] in visible[0]['description']
knowledge.assert_entry_clean(visible[0])
assert builder._load_knowledge('other-peer') == []
assert card['digest'] not in json.dumps(visible)
print(json.dumps({'beforeIngestion':0,'afterExplicitIngestion':len(visible),'otherPeer':0,
                  'peerNetworkTraffic':False,'ingestAudit':result['audit']['status'],'chunkCount':result['data']['chunk_count'],'cardFields':sorted(card)}))
