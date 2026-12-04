"""Download multilingual-e5-small (int8 ONNX) into back/.models/multilingual-e5-small and verify SHA-256 against the manifest.
Source: npm package dsh-plugin-discover-model (a repackaging of Xenova/multilingual-e5-small, MIT upstream license).
Use it when huggingface.co is not reachable. If it is, you can export the model yourself and point GEM_E5_DIR at it."""
import hashlib, io, json, pathlib, sys, tarfile, urllib.request

URL = "https://registry.npmjs.org/dsh-plugin-discover-model/-/dsh-plugin-discover-model-0.1.0.tgz"
FILES = ["model_quantized.onnx", "tokenizer.json", "config.json", "tokenizer_config.json", "special_tokens_map.json", "manifest.json", "LICENSE"]
dest = pathlib.Path(__file__).resolve().parents[1] / ".models" / "multilingual-e5-small"
dest.mkdir(parents=True, exist_ok=True)
print("downloading ~80 MB ...")
tf = tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(URL, timeout=300).read()), mode="r:gz")
for f in FILES:
    (dest / f).write_bytes(tf.extractfile("package/" + f).read())
manifest = json.loads((dest / "manifest.json").read_text())["files"]
for f, meta in manifest.items():
    if hashlib.sha256((dest / f).read_bytes()).hexdigest() != meta["sha256"]:
        sys.exit(f"checksum mismatch: {f}")
print("ok, verified:", dest)
