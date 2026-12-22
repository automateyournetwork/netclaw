"""Keep the enterprise acceptance report auditable without a GitHub connection."""
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[2]
REPORT=ROOT/'specs/288-configuration-baselines/verification.md'


def test_acceptance_record_cites_real_checks_for_all_124_requirements():
    doc=REPORT.read_text()
    rows=[line.split('|')[1:-1] for line in doc.splitlines() if line.startswith('| AC')]
    assert [row[0].strip().split()[0] for row in rows]==[f'AC{i:02d}' for i in range(1,125)]
    files=dict(re.findall(r'^\[([a-z]+)\]: \.\./\.\./([^\s]+)$',doc,re.M))
    proofs=dict((key,(path,name)) for key,path,name in re.findall(
        r'^\[(E\d+)\]: \.\./\.\./([^\s#]+)(?:#L[0-9]+)? "([^"]+)"$',doc,re.M))
    for row in rows:
        assert len(row)==8 and all(field.strip() for field in row)
        code,state,implementation,tests,kind,protected,live,notes=[field.strip() for field in row]
        assert state in ('Local','Partial') and len(notes)>12
        assert protected in ('Browser','Named','Untested') and live in ('None','Replay')
        sources=re.findall(r'\[([a-z]+)\]',implementation)
        evidence=re.findall(r'\[(E\d+)\]',tests)
        assert sources and evidence,code
        for key in sources:
            assert (ROOT/files[key]).is_file(),(code,key)
        for key in evidence:
            path,symbol=proofs[key]
            assert path.startswith(('tests/','ui/netclaw-visual/'))
            text=(ROOT/path).read_text()
            if path.endswith('.py'):
                assert re.search(r'^def '+re.escape(symbol)+r'\(',text,re.M),(code,key)
            else:
                assert "test('"+symbol+"'" in text,(code,key)
    partial=sum(row[1].strip()=='Partial' for row in rows)
    assert f'{partial} partial' in doc and f'{124-partial} local' in doc
