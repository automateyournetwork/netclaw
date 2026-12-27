"""gNMI server behaviour against a real local TLS gNMI server (spec 302)."""

from __future__ import annotations

import datetime
import ipaddress
import json
import sys
import threading
import time
from concurrent import futures
from pathlib import Path

import grpc
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pygnmi.spec.v080 import gnmi_pb2 as pb
from pygnmi.spec.v080 import gnmi_pb2_grpc as rpc

SERVER = Path(__file__).resolve().parents[2] / "mcp-servers/gnmi-mcp"
sys.path.insert(0, str(SERVER))

import gnmi_client  # noqa: E402
import gnmi_mcp_server as srv  # noqa: E402
import vendor_dialects  # noqa: E402
from models import GnmiTarget  # noqa: E402
from subscription_manager import SubscriptionManager  # noqa: E402


def path(*names):
    return pb.Path(elem=[pb.PathElem(name=n) for n in names])


def note(value):
    update = pb.Update(
        path=path("cpu", "five-seconds"), val=pb.TypedValue(json_ietf_val=json.dumps(value).encode())
    )
    return pb.Notification(timestamp=1, update=[update])


class Device(rpc.gNMIServicer):
    def __init__(self):
        self.gets, self.subscribes, self.value = [], [], 7

    def Capabilities(self, request, context):
        return pb.CapabilityResponse(supported_encodings=[pb.JSON_IETF], gNMI_version="0.8.0")

    def Get(self, request, context):
        self.gets.append(request)
        return pb.GetResponse(notification=[note(self.value)])

    def Subscribe(self, requests, context):
        request = next(requests)
        self.subscribes.append(request)
        if request.subscribe.subscription[0].path.elem[0].name == "unsupported":
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "filter-type is not supported")
        # Like IOS XE: send nothing once the client has closed its request side.
        closed = threading.Event()
        threading.Thread(target=lambda: (list(requests), closed.set()), daemon=True).start()
        if closed.wait(0.3):
            while context.is_active():
                time.sleep(0.05)
            return
        yield pb.SubscribeResponse(update=note(1))
        yield pb.SubscribeResponse(sync_response=True)
        yield pb.SubscribeResponse(update=note(2))
        while context.is_active():
            time.sleep(0.05)


@pytest.fixture(scope="module")
def tls(tmp_path_factory):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    names = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    ca = tmp_path_factory.mktemp("tls") / "ca.pem"
    ca.write_bytes(pem)
    return private, pem, str(ca)


@pytest.fixture
def device(tls, monkeypatch):
    private, pem, ca = tls
    servicer = Device()
    server = grpc.server(futures.ThreadPoolExecutor(4))
    rpc.add_gNMIServicer_to_server(servicer, server)
    port = server.add_secure_port("127.0.0.1:0", grpc.ssl_server_credentials([(private, pem)]))
    server.start()
    targets = {
        "sw1": GnmiTarget(
            name="sw1",
            host="127.0.0.1",
            port=port,
            username="u",
            password="p",
            tls_ca_cert=ca,
            vendor="cisco-iosxe",
        )
    }
    client = gnmi_client.GnmiClientWrapper(targets)
    monkeypatch.setattr(srv, "_targets", targets)
    monkeypatch.setattr(srv, "_client", client)
    monkeypatch.setattr(srv, "_sub_manager", SubscriptionManager(client=client))
    yield servicer
    server.stop(None)


def wait_for(check):
    for _ in range(100):
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


def test_iosxe_is_a_known_vendor():
    assert vendor_dialects.get_default_port("cisco-iosxe") == 9339
    assert vendor_dialects.get_default_encoding("cisco-iosxe") == "JSON_IETF"


@pytest.mark.parametrize("asked, sent", [(None, "ALL"), ("STATE", "STATE"), ("config", "CONFIG")])
def test_data_type_reaches_the_device(device, asked, sent):
    out = json.loads(srv.gnmi_get("sw1", ["/cpu/five-seconds"], data_type=asked))
    assert out["results"][0]["value"] == 7
    assert pb.GetRequest.DataType.Name(device.gets[-1].type) == sent
    assert device.gets[-1].encoding == pb.JSON_IETF


@pytest.mark.parametrize(
    "asked, origin, first",
    [
        ("/Cisco-IOS-XE-process-cpu-oper:cpu-usage/x", "rfc7951", "Cisco-IOS-XE-process-cpu-oper:cpu-usage"),
        ("/interfaces/interface[name=Gi1/0/1]", "", "interfaces"),
        ("/openconfig:interfaces/interface", "openconfig", "interfaces"),
    ],
)
def test_iosxe_native_paths_get_the_right_origin(device, asked, origin, first):
    srv.gnmi_get("sw1", [asked])
    srv.gnmi_subscribe("sw1", [asked], "SAMPLE")
    wait_for(lambda: device.subscribes)
    for sent in (device.gets[-1].path[0], device.subscribes[-1].subscribe.subscription[0].path):
        assert (sent.origin, sent.elem[0].name) == (origin, first)


def test_native_paths_of_other_vendors_are_unchanged():
    path = "/Cisco-IOS-XR-ifmgr-oper:interfaces"
    assert vendor_dialects.device_path("cisco-iosxr", path) == path


def test_unknown_data_type_is_refused(device):
    out = json.loads(srv.gnmi_get("sw1", ["/cpu"], data_type="EVERYTHING"))
    assert "data_type" in out["message"] and not device.gets


def test_large_response_is_reported_not_broken(device, monkeypatch):
    device.value = "x" * 5000
    monkeypatch.setenv("GNMI_MAX_RESPONSE_SIZE", "1000")
    out = json.loads(srv.gnmi_get("sw1", ["/cpu"]))
    assert out["truncated"] is True and out["total_size_bytes"] > 5000
    assert out["results"] == [] and "narrow" in out["notice"]


@pytest.mark.parametrize("mode", ["SAMPLE", "ON_CHANGE"])
def test_updates_have_paths_and_values(device, mode):
    sub = json.loads(srv.gnmi_subscribe("sw1", ["/cpu/five-seconds"], mode, 5))
    manager = srv._sub_manager
    wait_for(lambda: len(manager.get_updates(sub["subscription_id"])) >= 2)
    updates = manager.get_updates(sub["subscription_id"])
    assert [(u.path, u.value) for u in updates] == [("cpu/five-seconds", 1), ("cpu/five-seconds", 2)]
    assert device.subscribes[-1].subscribe.encoding == pb.JSON_IETF
    # IOS XE refuses any request with a QoS marking.
    assert not device.subscribes[-1].subscribe.HasField("qos")
    entry = device.subscribes[-1].subscribe.subscription[0]
    assert pb.SubscriptionMode.Name(entry.mode) == mode
    assert entry.sample_interval == (5_000_000_000 if mode == "SAMPLE" else 0)
    srv.gnmi_unsubscribe(sub["subscription_id"])


def test_cancelled_subscription_stops_and_stays_cancelled(device):
    sub_id = json.loads(srv.gnmi_subscribe("sw1", ["/cpu"], "SAMPLE"))["subscription_id"]
    manager = srv._sub_manager
    wait_for(lambda: manager.get_updates(sub_id))
    srv.gnmi_unsubscribe(sub_id)
    manager._threads[sub_id].join(5)
    assert not manager._threads[sub_id].is_alive()
    (sub,) = manager.list_subscriptions()
    assert sub.status.value == "CANCELLED" and sub.error_message is None


def test_refused_subscription_becomes_an_error(device):
    srv.gnmi_subscribe("sw1", ["/unsupported"], "ON_CHANGE")
    (sub,) = srv._sub_manager.list_subscriptions()
    wait_for(lambda: sub.status.value == "ERROR")
    assert "filter-type is not supported" in sub.error_message
