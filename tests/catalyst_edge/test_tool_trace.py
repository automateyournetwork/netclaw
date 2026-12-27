"""Chat tool/member trace: tolerant parsing of OpenClaw trajectory JSON, member detection, footer, per-user store, redaction."""
import tool_trace as tt

TRAJ = {"messages": [
    {"role": "user", "content": "is the cve check healthy?"},
    {"type": "tool_call", "id": "c1", "name": "catalyst-edge__edge_status", "arguments": {"detail": "short"}},
    {"type": "tool_result", "tool_call_id": "c1", "result": {"cpu": 12, "api_key": "sk-ant-abcdef0123456789abcdef"}},
    {"type": "tool_call", "id": "c2", "name": "n2n_route_task", "arguments": {"member": "cve", "capability": "nvd-cve"}},
    {"type": "tool_result", "tool_call_id": "c2", "output": "VERDICT: pass", "is_error": False},
    {"type": "tool_call", "id": "c3", "name": "device_show", "arguments": {"command": "show version"}},
    {"type": "tool_result", "tool_call_id": "c3", "result": "boom", "isError": True},
    {"role": "assistant", "content": "All good."}]}


def test_extract_joins_calls_and_results():
    calls = tt.extract_calls(TRAJ)
    assert [c["name"] for c in calls] == ["catalyst-edge__edge_status", "n2n_route_task", "device_show"]
    assert calls[1]["result"] == "VERDICT: pass" and calls[2]["status"] == "error" and calls[0]["status"] == "ok"


def test_summary_and_member_detection():
    s = tt.summarise(tt.extract_calls(TRAJ))
    assert s["tools"] == 2 and s["members"] == 1 and s["member_names"] == ["cve"] and s["errors"] == 1


def test_footer_links_and_empty_case():
    s = tt.summarise(tt.extract_calls(TRAJ))
    f = tt.footer("abc123", s)
    assert "2 tool calls" in f and "1 member call (cve)" in f and "[Show tool output](/api/chat/trace/abc123)" in f and "1 with errors" in f
    assert tt.footer("x", tt.summarise([])) == ""


def test_garbage_never_raises():
    for bad in (None, 5, "text", [], {"a": [1, 2, {"type": "tool_call"}]}, [{"name": "x"}]):
        assert isinstance(tt.extract_calls(bad), list)


def test_store_is_per_user_and_bounded():
    now = [0.0]
    st = tt.TraceStore(max_items=2, ttl_s=10, clock=lambda: now[0])
    a = st.put("alice", [], "q")
    assert st.get(a, "alice") and st.get(a, "bob") is None
    st.put("alice", []); st.put("alice", [])
    assert st.get(a, "alice") is None                      # evicted
    b = st.put("alice", []); now[0] = 11
    assert st.get(b, "alice") is None                      # expired


def test_page_redacts_and_escapes():
    calls = tt.extract_calls(TRAJ)
    calls[2]["result"] = "<script>alert(1)</script> password=hunter2hunter2"
    h = tt.page({"at": 0, "question": "<b>x</b>", "calls": calls}, secrets_=["hunter2hunter2"])
    assert "<script>" not in h and "hunter2hunter2" not in h and "sk-ant-abcdef0123456789abcdef" not in h
    assert "&lt;b&gt;x&lt;/b&gt;" in h
