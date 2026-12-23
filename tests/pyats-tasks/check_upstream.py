"""Run the pinned pyATS SDK/HTTP fixtures without installing device SDKs."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('pyats_setup',ROOT/'scripts/setup-pyats-runtime.py')
setup=importlib.util.module_from_spec(spec);spec.loader.exec_module(setup)
with tempfile.TemporaryDirectory(prefix='netclaw-pyats-task-contract-') as temporary:
    source=Path(temporary)/'source'
    setup.checkout_source(source)
    revision=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    assert revision==setup.REVISION
    print('Testing reviewed pyATS source:',revision,flush=True)
    subprocess.run([sys.executable,'-m','pytest','test_pyats_mcp_server.py','test_pyats_tasks.py','test_pyats_testbed_builder.py','test_pyats_collection.py','test_pyats_diagnostics.py','test_pyats_netconf.py','test_pyats_state.py','test_pyats_capture.py','test_pyats_guestshell.py',
                    '--deselect','test_pyats_diagnostics.py::test_real_genie_parsers','-q'],cwd=source,check=True)
