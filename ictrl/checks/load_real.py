"""Loads siboot's published build through the setup's own loader and checks,
by signature, every siboot call the setup makes. Nothing of siboot is run
beyond importing its modules."""
import hashlib, inspect, os, runpy, shutil, sys, tempfile
setup_py, zip_path = sys.argv[1], sys.argv[2]
home = tempfile.mkdtemp(prefix="ictrl-real-")
docs = os.path.join(home, "Documents")
sib = os.path.join(docs, ".siboot")
os.makedirs(os.path.join(sib, "app"))
sha = hashlib.sha256(open(zip_path, "rb").read()).hexdigest()
name = "siboot-%s.zip" % sha[:16]
shutil.copy(zip_path, os.path.join(sib, "app", name))
open(os.path.join(sib, "app", "current"), "w").write(name)
os.environ.update(HOME=home, ICTRL_SETUP_DOCS=docs, SIBOOT_HOME=sib)
m = runpy.run_path(setup_py, run_name="ictrl_setup_under_test")
sb = m["load_siboot"]()
assert sb is not None, "the setup could not load this siboot build"
import siboot
print("loaded siboot", siboot.VERSION, "from", os.path.basename(m["siboot_build"]()))
def params(f):
    return list(inspect.signature(f).parameters)
def takes(f, n, what):
    sig = inspect.signature(f)
    try:
        sig.bind(*[None] * n)
    except TypeError as e:
        raise AssertionError("%s no longer takes %d argument(s): %s" % (what, n, e))
    print("  ok  %-34s %s" % (what, sig))
App = sb["app"].App
takes(sb["held"].start, 0, "held.start"); takes(sb["held"].stop, 0, "held.stop")
takes(sb["main"].loopback, 1, "main.loopback(on)")
takes(sb["jit"].ensure_ddi, 3, "jit.ensure_ddi(s, client, progress)")
takes(sb["services"].installed_apps, 1, "services.installed_apps(s)")
takes(sb["sources"].client, 0, "sources.client()")
takes(sb["update"].run, 1, "update.run(progress)")
takes(sb["session"].vpn_up, 0, "session.vpn_up()")
takes(sb["session"].knock, 3, "session.knock(host, port, answer)")
takes(sb["state"].read_text, 1, "state.read_text(name)")
takes(sb["state"].path, 1, "state.path(name)")
takes(sb["state"].write_private, 2, "state.write_private(path, data)")
for meth, n in (("spawn_task", 3), ("snapshot", 0), ("answer", 2), ("drop_session", 0), ("device_for_tool", 0), ("status", 1)):
    takes(getattr(App, meth), n + 1, "App.%s" % meth)
assert sb["session"].ANSWERED == "answered"
# siboot's own Wi-Fi / mobile data answer, as the setup's doctor and its mobile-data stop read it.
net = sb["netinfo"]
assert net is not None, "this build has no siboot.pairing.netinfo"
takes(net.links, 0, "netinfo.links()")
made = list(inspect.signature(net.Links.__init__).parameters)
assert made[:3] == ["self", "wifi", "mobile"] and "known" in made, made
assert isinstance(net.Links.mobile_only, property), "Links.mobile_only is no longer a property"
print("  ok  netinfo.Links(wifi, mobile, known) with .mobile_only")
# `siboot openjit APP` exists from 2.4.0 on; the setup's jit command asks for it by this name.
has_jit = hasattr(sb["main"], "open_jit")
assert has_jit is (tuple(int(x) for x in siboot.VERSION.split(".")[:2]) >= (2, 4)), "open_jit disagrees with the version"
if has_jit:
    takes(sb["main"].open_jit, 3, "main.open_jit(name, script, there)")
    usage = sb["main"].USAGE
    assert "siboot openjit APP [script]" in usage, usage
print("  siboot has openjit:", has_jit)
alone = m["searches_alone"](sb["session"])
print("  siboot searches every port itself:", alone)
assert alone is (tuple(int(x) for x in siboot.VERSION.split(".")[:2]) >= (2, 4)), "searches_alone disagrees with the version"
# The page API the setup drives: the action names and state keys.
import zipfile
web = zipfile.ZipFile(zip_path).read("siboot/web.py").decode()
for needle in ('if a == "choose":', 'if a == "install":', 'if a == "quit":', 'route == "/api/ping"', 'route == "/api/state"'):
    assert needle in web, needle
print("  ok  page actions choose / install / quit, and /api/ping, /api/state")
shutil.rmtree(home, ignore_errors=True)
print("REAL-BUILD CHECK PASSED")
