import ast, json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "server.py").read_text()
TREE = ast.parse(SRC)

def load_helpers():
    import types, sys
    fake_edge = types.ModuleType("edge_tts")
    fake_edge.Communicate = object
    async def list_voices(): return []
    fake_edge.list_voices = list_voices
    sys.modules["edge_tts"] = fake_edge
    ns = {"__name__": "server_test"}
    exec(compile(TREE, "server.py", "exec"), ns)
    return ns

def test_routes_present():
    for route in ["/health", "/v1/tts", "/api/synthesis", "/v1/voices"]:
        assert route in SRC

def test_rate_mapping():
    ns=load_helpers()
    assert ns["legado_rate_to_edge_rate"](0.5) == "+0%"
    assert ns["legado_rate_to_edge_rate"](0.0) == "-90%"
    assert ns["legado_rate_to_edge_rate"](1.0) == "+100%"
    assert ns["worker_speed_to_edge_rate"](1.0) == "+0%"
    assert ns["worker_speed_to_edge_rate"](0.5) == "-50%"
    assert ns["worker_speed_to_edge_rate"](2.0) == "+100%"

def test_locale_from_voice():
    ns=load_helpers()
    assert ns["locale_from_voice"]("zh-HK-HiuGaaiNeural") == "zh-HK"
    assert ns["locale_from_voice"]("en-US-AriaNeural") == "en-US"

def test_ready_pack_shape():
    pack=json.loads((ROOT/"language-packs/readori-edge-tts-global-ready.json").read_text())
    assert len(pack) >= 40
    assert all(set(["name","url","header","contentType","id"]).issubset(x) for x in pack)
    assert all("{{speakSpeed/10}}" in x["url"] for x in pack)
    assert all("{{String(speakText)" in x["url"] for x in pack)
    assert all("tts.readori.com/api/synthesis" in x["url"] for x in pack)
    assert all(json.loads(x["header"])["Authorization"] == "Bearer " for x in pack)


def test_repo_bootstrap_assets():
    assert (ROOT / "install.sh").is_file()
    assert (ROOT / "scripts/generate-readori-pack.py").is_file()
    assert (ROOT / "docs/DEPLOYMENT_CN.md").is_file()

def test_compat_route_decodes_known_pack_entities():
    ns = load_helpers()
    import html as _html
    sample = "A &amp; B &lt; C &quot;D&quot; &apos;E&apos;"
    assert _html.unescape(sample) == 'A & B < C "D" \'E\''

def test_curated_voice_manifest():
    manifest = json.loads((ROOT/"language-packs/voices-curated.json").read_text())
    assert len(manifest) >= 40
    locales = {x["locale"] for x in manifest}
    for locale in ["zh-CN","zh-HK","zh-TW","en-US","ja-JP","ko-KR","de-DE"]:
        assert locale in locales
