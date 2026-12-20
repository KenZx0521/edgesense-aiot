"""Loopback-only P4-04 choice adapter for the Chinese Decision Q8_0 checkpoints."""
import argparse
import json
import math
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from backend.decisions import ACTIONS
from models.systemone import verify


def render(state, question):
    """hmm-zh-v1 with the published Qwen3.5 non-thinking user template."""
    if question["type"] != "choice" or tuple(question["criteria"]) != ACTIONS:
        raise ValueError("expected ordered KEEP, BOOST, REVIEW criteria")
    if not isinstance(state, str):
        state = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    options = "\n".join(f"{letter}: {key} — {value}" for letter, (key, value)
                        in zip("ABC", question["criteria"].items(), strict=True))
    return (f"<|im_start|>user\n待判断的上下文：\n{state}\n\n问题：\n{question['instructions']}"
            f"\n\n候选项：\n{options}\n只返回候选项对应的字母。<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def answer(logits, temperature):
    if (len(logits) != 3 or not all(map(math.isfinite, logits))
            or not math.isfinite(temperature) or temperature <= 0):
        raise ValueError("invalid decision logits or temperature")
    peak = max(logits)
    scaled = [math.exp((v - peak) / temperature) for v in logits]
    total = sum(scaled)
    probabilities = {a: v / total for a, v in zip(ACTIONS, scaled, strict=True)}
    return dict(type="choice", choice=max(probabilities, key=probabilities.get),
                probabilities=probabilities)


def handler(name, tokenizer, temperature, process):
    letters = [tokenizer.encode(c, add_special_tokens=False).ids for c in "ABC"]
    if letters != [[32], [33], [34]]:
        raise ValueError("unexpected letter token IDs")

    class Handler(BaseHTTPRequestHandler):
        def reply(self, value):
            data = json.dumps(value, allow_nan=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != "/v1/models":
                return self.send_error(404)
            self.reply(dict(data=[dict(id=name, temperature=temperature, template="hmm-zh-v1")]))

        def do_POST(self):
            if self.path != "/v1/systemone":
                return self.send_error(404)
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length <= 65536:
                    return self.send_error(413)
                body = json.loads(self.rfile.read(length))
                if body["model"] != name:
                    return self.send_error(400)
                prompt = render(body["state"], body["questions"]["action"])
                tokens = tokenizer.encode(prompt, add_special_tokens=False).ids
                if len(tokens) > 1024:
                    return self.send_error(413)
                print(32, 33, 34, *tokens, file=process.stdin, flush=True)
                logits = list(map(float, process.stdout.readline().split()))
                action = answer(logits, temperature)
            except (KeyError, TypeError, ValueError):
                return self.send_error(400)
            self.reply(dict(model=name, answers=dict(action=action)))

    return Handler


def main():
    from tokenizers import Tokenizer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("folder", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("libdir", type=Path)
    parser.add_argument("--layers", type=int, default=99)
    args = parser.parse_args()
    source = verify(args.name, args.folder)
    config = json.loads((args.folder / "decision_config.json").read_text())
    if config["prompt_version"] != "hmm-zh-v1":
        raise ValueError("unexpected prompt template")
    tokenizer = Tokenizer.from_file(str(args.folder / "tokenizer.json"))
    cmd = [args.binary, args.libdir, args.folder / source["file"], str(args.layers)]
    with subprocess.Popen(cmd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        if process.stdout.readline().strip() != "ready":
            raise RuntimeError("llama.cpp failed to load")
        service = handler(args.name, tokenizer, config["temperature"], process)
        with HTTPServer(("127.0.0.1", 11436), service) as server:
            server.serve_forever()


if __name__ == "__main__":
    main()
