"""NetClaw local topology viewer. Also imported by the bundled stdio bridge."""
import collections
import fcntl
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import subprocess
import sys
import tempfile
import time

bl_info = {
    "name": "NetClaw Topology",
    "author": "NetClaw",
    "version": (2, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > NetClaw",
    "category": "3D View",
}

MAX_BYTES = 1024 * 1024
SESSION_SECONDS = 900
IDLE_SECONDS = 60
RENDER_SECONDS = 120
KINDS = {"router": (0.08, 0.35, 0.94), "switch": (0.06, 0.64, 0.39),
         "firewall": (0.90, 0.16, 0.08), "host": (0.54, 0.32, 0.83)}
STATUS = {"up": (0.1, 0.7, 0.4), "down": (1, 0.05, 0.03), "unknown": (0.42, 0.5, 0.6)}
NAME = {"type": "string", "minLength": 1, "maxLength": 128, "pattern": "^[a-zA-Z0-9_./ :@-]+$"}
HEALTH = {"type": "string", "enum": list(STATUS)}


def record(fields, *required):
    return {"type": "object", "properties": fields, "required": list(required),
            "additionalProperties": False}


DEVICE = record({"id": NAME, "kind": {"type": "string", "enum": list(KINDS)},
                 "label": NAME, "status": HEALTH}, "id", "kind")
LINK = record({"source": NAME, "target": NAME, "status": HEALTH}, "source", "target")
TOOLS = {
    "create_topology": ("Build one new labeled scene per session. Use sanitized display IDs only.",
                        record({"devices": {"type": "array", "minItems": 1, "maxItems": 500, "items": DEVICE},
                                "links": {"type": "array", "maxItems": 2000, "items": LINK}}, "devices", "links")),
    "update_device_status": ("Color an existing device.", record({"id": NAME, "status": HEALTH}, "id", "status")),
    "update_link_status": ("Color an existing link.", record({**LINK["properties"]}, "source", "target", "status")),
    "get_scene_info": ("Return session counts and PNG export status only.", record({})),
    "render_topology": ("Start a private 1600x900 PNG export. Poll get_scene_info.", record({})),
}


def require(condition):
    if not condition:
        raise ValueError("refused")


def validate(value, schema):
    kind = schema["type"]
    if kind == "object":
        require(type(value) is dict and value.keys() <= schema["properties"].keys()
                and set(schema["required"]) <= value.keys())
        for key, child in value.items():
            validate(child, schema["properties"][key])
    elif kind == "array":
        require(type(value) is list and schema.get("minItems", 0) <= len(value) <= schema["maxItems"])
        for child in value:
            validate(child, schema["items"])
    else:
        require(kind == "string" and type(value) is str)
        if "enum" in schema:
            require(value in schema["enum"])
        else:
            require(0 < len(value) <= 128 and value == value.strip() and re.fullmatch(schema["pattern"], value))


def check(tool, args):
    require(type(tool) is str and tool in TOOLS)
    validate(args, TOOLS[tool][1])
    if tool == "create_topology":
        ids = {device["id"] for device in args["devices"]}
        require(len(ids) == len(args["devices"]))
        pairs = set()
        for link in args["links"]:
            pair = frozenset((link["source"], link["target"]))
            require(len(pair) == 2 and pair <= ids and pair not in pairs)
            pairs.add(pair)


def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077)
    return path


def session_dir():
    # A scoped MCP installation has an isolated HOME. Use the same OS user
    # boundary for both processes and keep the Unix socket path short.
    return private_dir(Path("/tmp") / ("netclaw-blender-" + str(os.getuid())))


def audit(action, outcome):
    # Never include input, labels, exception text, credentials or filenames.
    print("NetClaw", int(time.time()), action if action in TOOLS else "session", outcome, file=sys.stderr)


def paint(mat, color):
    import bpy
    mat.diffuse_color = (*color, 1)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)


def build(data):
    """Create independent data blocks. No operators acting on the user's selection."""
    import bpy
    scene = bpy.data.scenes.new("NetClaw")
    scene.world = bpy.data.worlds.new("NetClaw")
    scene.world.color = (0.018, 0.028, 0.06)
    materials = {}

    def add(name, block, location, color=None):
        obj = bpy.data.objects.new(name, block)
        scene.collection.objects.link(obj)
        obj.location = location
        if color:
            mat = bpy.data.materials.new("NetClaw")
            paint(mat, color)
            block.materials.append(mat)
            return mat
        return obj

    devices = data["devices"]
    cols = math.ceil(math.sqrt(len(devices)))
    rows = math.ceil(len(devices) / cols)
    positions = {}
    for i, device in enumerate(devices):
        x = (i % cols - (cols - 1) / 2) * 5
        y = ((rows - 1) / 2 - i // cols) * 3
        positions[device["id"]] = (x, y)
        kind = device["kind"]
        sides = {"router": 32, "switch": 4, "firewall": 6, "host": 8}[kind]
        verts = [(1.2 * math.cos((j + .5) * math.tau / sides),
                  .82 * math.sin((j + .5) * math.tau / sides), z)
                 for z in (0, .4) for j in range(sides)]
        faces = [list(reversed(range(sides))), list(range(sides, 2 * sides))]
        for j in range(sides):
            k = (j + 1) % sides
            faces.append([j, k, sides + k, sides + j])
        mesh = bpy.data.meshes.new("NetClaw")
        mesh.from_pydata(verts, [], faces)
        color = STATUS[device["status"]] if "status" in device else KINDS[kind]
        materials[device["id"]] = add(kind, mesh, (x, y, 0), color)
        text = bpy.data.curves.new("NetClaw", "FONT")
        text.body = device.get("label", device["id"])
        text.align_x = "CENTER"
        text.size = min(.42, 4 / len(text.body))
        add("Label", text, (x, y - .14, .45), (.96, .97, 1))
    for link in data["links"]:
        curve = bpy.data.curves.new("NetClaw", "CURVE")
        curve.dimensions = "3D"
        curve.bevel_depth = .055
        line = curve.splines.new("POLY")
        line.points.add(1)
        pair = (link["source"], link["target"])
        for point, key in zip(line.points, pair):
            point.co = (*positions[key], -.12, 1)
        materials[frozenset(pair)] = add("Link", curve, (0, 0, 0), STATUS[link.get("status", "unknown")])
    camera = bpy.data.cameras.new("NetClaw")
    camera.type = "ORTHO"
    camera.ortho_scale = max(5 * cols, 3 * rows * 16 / 9) + 1
    scene.camera = add("Camera", camera, (0, 0, 40))
    light = bpy.data.lights.new("NetClaw", "SUN")
    light.energy = 3
    add("Sun", light, (0, 0, 10)).rotation_euler = (.3, -.3, 0)
    return scene, materials


def render_worker():
    """Run only in a factory-startup child. Never open a user project."""
    import bpy
    data = json.loads(Path("input.json").read_bytes())
    check("create_topology", data)
    scene, _ = build(data)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    scene.render.resolution_x, scene.render.resolution_y = 1600, 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(Path.cwd() / "topology.png")
    bpy.ops.render.render(scene=scene.name, write_still=True)


class Viewer:
    def __init__(self, window):
        self.window = window
        self.data = None
        self.job = None
        self.export = "none"
        self.exports = 0

    def poll(self, cancel=False):
        if self.job is None:
            return
        if self.job.poll() is None:
            if not cancel and time.monotonic() < self.deadline:
                return
            self.job.kill()
            self.job.wait()
        ok = self.job.returncode == 0 and (self.folder / "topology.png").is_file()
        self.job = None
        self.export = self.folder.name + "/topology.png" if ok else "failed"
        (self.folder / "input.json").unlink(missing_ok=True)
        audit("render_topology", "complete" if ok else "failed")

    def start_render(self):
        import bpy
        require(self.exports < 3 and self.job is None)
        binary = bpy.app.binary_path
        require(binary and Path(binary).is_absolute())
        self.folder = Path(tempfile.mkdtemp(prefix="render-", dir=private_dir(Path.home() / ".netclaw-blender")))
        source = self.folder / "input.json"
        try:
            source.write_text(json.dumps(self.data))
            # No inherited provider credentials, user startup scripts or project files.
            env = {k: os.environ[k] for k in ("PATH", "LANG", "TMPDIR") if k in os.environ}
            env["HOME"] = str(self.folder)
            self.job = subprocess.Popen(
                [binary, "--background", "--factory-startup", "--disable-autoexec", "--threads", "2",
                 "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", "--netclaw-render"],
                cwd=self.folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            source.unlink(missing_ok=True)
            raise
        self.deadline = time.monotonic() + RENDER_SECONDS
        self.exports += 1
        self.export = "rendering"

    def call(self, tool, args):
        check(tool, args)
        if tool == "create_topology":
            require(self.data is None)
            scene, self.materials = build(args)
            self.data = args
            self.window.scene = scene
        elif tool != "get_scene_info":
            require(self.data is not None)
            if tool == "render_topology":
                self.start_render()
            else:
                device = tool == "update_device_status"
                key = args["id"] if device else frozenset((args["source"], args["target"]))
                require(key in self.materials)
                paint(self.materials[key], STATUS[args["status"]])
                for item in self.data["devices" if device else "links"]:
                    if (item["id"] if device else frozenset((item["source"], item["target"]))) == key:
                        item["status"] = args["status"]
                        break
        return {"devices": len((self.data or {}).get("devices", [])),
                "links": len((self.data or {}).get("links", [])), "export": self.export}


class Session:
    """Nonblocking, main-thread Unix socket. One bounded request per connection."""
    def __init__(self, viewer):
        self.viewer = viewer
        root = session_dir()
        self.lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception:
            os.close(self.lock)
            raise
        self.path = root / "viewer.sock"
        self.key = root / "session"
        self.clients = {}
        self.times = collections.deque()
        self.failures = 0
        self.token = secrets.token_hex(32)
        self.expires = time.monotonic() + SESSION_SECONDS
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.path.unlink(missing_ok=True)
            self.key.unlink(missing_ok=True)
            self.listener.bind(str(self.path))
            self.listener.setblocking(False)
            self.listener.listen(2)
            with os.fdopen(os.open(self.key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
                out.write(self.token)
        except Exception:
            self.close()
            raise
        audit("session", "started")

    def close(self):
        if self.lock is None:
            return
        self.listener.close()
        for conn in self.clients:
            conn.close()
        self.clients.clear()
        self.token = None
        try:
            self.viewer.poll(cancel=True)
            self.key.unlink(missing_ok=True)
            self.path.unlink(missing_ok=True)
        finally:
            os.close(self.lock)
            self.lock = None
            audit("session", "stopped")

    def dispatch(self, raw):
        tool = None
        try:
            message = json.loads(raw)
            require(type(message) is dict and set(message) == {"token", "tool", "args"})
            token = message["token"]
            require(type(token) is str and token.isascii() and secrets.compare_digest(token, self.token))
            check(message["tool"], message["args"])
            tool = message["tool"]
            result = self.viewer.call(tool, message["args"])
            audit(tool, "accepted")
            return {"ok": True, "result": result}
        except Exception:
            self.failures += 1
            audit(tool, "refused")
            return {"ok": False}

    def tick(self):
        now = time.monotonic()
        if now >= self.expires or self.failures >= 5:
            return False
        self.viewer.poll()
        while self.times and now - self.times[0] >= 1:
            self.times.popleft()
        if len(self.clients) < 2 and len(self.times) < 10:
            try:
                conn, _ = self.listener.accept()
                conn.setblocking(False)
                self.clients[conn] = (now, bytearray())
                self.times.append(now)
            except BlockingIOError:
                pass
        for conn, (started, buf) in list(self.clients.items()):
            try:
                if now - started < IDLE_SECONDS:
                    try:
                        chunk = conn.recv(65536)
                    except BlockingIOError:
                        continue
                    buf.extend(chunk)
                    if chunk and len(buf) <= MAX_BYTES:
                        if b"\n" not in chunk:
                            continue
                        reply = self.dispatch(buf)
                        conn.sendall(json.dumps(reply).encode() + b"\n")
                    elif len(buf) > MAX_BYTES:
                        self.failures += 1
                        audit("session", "oversize")
            except OSError:
                pass
            conn.close()
            del self.clients[conn]
            if self.failures >= 5:
                return False
        return True


_session = None


def stop(*_):
    global _session
    old, _session = _session, None
    if old:
        old.close()


def timer():
    try:
        if _session and _session.tick():
            return .025
    except Exception:
        audit("session", "error")
    stop()
    return None


# The stdio client imports this file without loading Blender or registering UI.
if __name__ == "__main__" and sys.argv[-2:] == ["--", "--netclaw-render"]:
    render_worker()
elif "bpy" in sys.modules:
    import bpy

    class NETCLAW_OT_toggle(bpy.types.Operator):
        bl_idname = "netclaw.toggle"
        bl_label = "Toggle private topology session"

        def execute(self, context):
            global _session
            if _session:
                stop()
            else:
                try:
                    _session = Session(Viewer(context.window))
                    if not bpy.app.timers.is_registered(timer):
                        bpy.app.timers.register(timer)
                except Exception:
                    stop()
                    self.report({"ERROR"}, "Cannot open private session. Check permissions and other Blender instances.")
                    return {"CANCELLED"}
            return {"FINISHED"}

    class NETCLAW_PT_topology(bpy.types.Panel):
        bl_label = "NetClaw Topology"
        bl_idname = "NETCLAW_PT_topology"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "NetClaw"

        def draw(self, context):
            self.layout.label(text="Local user only • 15 minutes • one scene")
            self.layout.operator("netclaw.toggle", text="Disconnect" if _session else "Start session")

    stop = bpy.app.handlers.persistent(stop)

    def register():
        bpy.utils.register_class(NETCLAW_OT_toggle)
        bpy.utils.register_class(NETCLAW_PT_topology)
        bpy.app.handlers.load_pre.append(stop)
        import atexit
        atexit.register(stop)

    def unregister():
        import atexit
        atexit.unregister(stop)
        stop()
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
        bpy.app.handlers.load_pre.remove(stop)
        bpy.utils.unregister_class(NETCLAW_PT_topology)
        bpy.utils.unregister_class(NETCLAW_OT_toggle)
