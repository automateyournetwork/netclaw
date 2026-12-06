"""Encode bounded strings locally using the installed Chroma MiniLM model.

One-shot: `team-knowledge-embed.py <model-dir>` reads one JSON string on stdin.
Serve: `team-knowledge-embed.py --serve <model-dir>` answers NDJSON requests (spec 209 T039).
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL = '4f148ba8ae9c2c7fbee4af2b132db8d06c6a6545b47fc83bbb98c3d22b8393e6'
TOKENIZER = 'da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0'


def load(directory):
    """Verify the pinned model identity and build the tokenizer and session once."""
    model = (directory / 'model.onnx').read_bytes()
    tokenizer = (directory / 'tokenizer.json').read_bytes()
    if hashlib.sha256(model).hexdigest() != MODEL or hashlib.sha256(tokenizer).hexdigest() != TOKENIZER:
        raise ValueError('model identity changed')
    tokens = Tokenizer.from_str(tokenizer.decode())
    tokens.enable_truncation(max_length=256)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    return tokens, ort.InferenceSession(model, options, providers=['CPUExecutionProvider'])


def run(loaded, text):
    tokens, session = loaded
    sequence = tokens.encode(text)
    ids = np.array([sequence.ids], dtype=np.int64)
    mask = np.array([sequence.attention_mask], dtype=np.int64)
    hidden = session.run(None, {'input_ids': ids, 'attention_mask': mask, 'token_type_ids': np.zeros_like(ids)})[0]
    vector = (hidden[0] * mask[0, :, None]).sum(axis=0) / mask.sum()
    return (vector / np.linalg.norm(vector)).round(7).tolist()


def encode(directory, text):
    return run(load(directory), text)


def valid(value):
    return isinstance(value, str) and value.strip() and len(value.encode()) <= 8192


def serve(directory):
    """Spec 209 T039: NDJSON requests {"id": n, "text": s} on stdin, one reply line each."""
    loaded = load(directory)
    for line in sys.stdin.buffer:
        if len(line) > 16385:
            return 2
        request = json.loads(line)
        ident = request.get('id') if isinstance(request, dict) else None
        if type(ident) is not int:
            return 2
        reply = {'id': ident, 'vector': run(loaded, request['text'])} if valid(request.get('text')) else {'id': ident, 'error': 'invalid'}
        sys.stdout.write(json.dumps(reply, allow_nan=False) + '\n')
        sys.stdout.flush()
    return 0


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--serve':
        sys.exit(serve(Path(sys.argv[2])))
    value = json.loads(sys.stdin.buffer.read(16385))
    if not valid(value):
        sys.exit(2)
    print(json.dumps(encode(Path(sys.argv[1]), value), allow_nan=False))
