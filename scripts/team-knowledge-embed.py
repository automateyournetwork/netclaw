"""Encode one bounded string locally using the installed Chroma MiniLM model."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL = '4f148ba8ae9c2c7fbee4af2b132db8d06c6a6545b47fc83bbb98c3d22b8393e6'
TOKENIZER = 'da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0'


def encode(directory, text):
    model = (directory / 'model.onnx').read_bytes()
    tokenizer = (directory / 'tokenizer.json').read_bytes()
    if hashlib.sha256(model).hexdigest() != MODEL or hashlib.sha256(tokenizer).hexdigest() != TOKENIZER:
        raise ValueError('model identity changed')
    tokens = Tokenizer.from_str(tokenizer.decode())
    tokens.enable_truncation(max_length=256)
    sequence = tokens.encode(text)
    ids = np.array([sequence.ids], dtype=np.int64)
    mask = np.array([sequence.attention_mask], dtype=np.int64)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(model, options, providers=['CPUExecutionProvider'])
    hidden = session.run(None, {'input_ids': ids, 'attention_mask': mask, 'token_type_ids': np.zeros_like(ids)})[0]
    vector = (hidden[0] * mask[0, :, None]).sum(axis=0) / mask.sum()
    return (vector / np.linalg.norm(vector)).round(7).tolist()


if __name__ == '__main__':
    value = json.loads(sys.stdin.buffer.read(16385))
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > 8192:
        sys.exit(2)
    print(json.dumps(encode(Path(sys.argv[1]), value), allow_nan=False))
