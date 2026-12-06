"""Mark what-if steps the facts don't clearly back (5.7), with LettuceDetect (MIT, KRLabsOrg).

LettuceDetect reads the facts and one step and says which of the step's words aren't in them.
It only warns: a doubtful step stays in the story, marked yellow, so the user can check it
against the facts shown under it. Its tests (plan 5.7/1) caught made-up steps well but also
flag fair general lines, which is why it never removes anything.

The model (300 MB, fp16 ONNX exported from revision bbd77832, same flags as the original) and
its tokenizer are on the 5.6.0 release. The installer fetches them; otherwise the app does,
the first time a what-if is checked. Runs on the processor with onnxruntime, about a second
a step. Without the files (offline, download failed), steps are simply not marked.
"""
from __future__ import annotations

import os
import threading
from string import Template

from . import writer

RELEASE = ("https://github.com/bodrumundenizi-beep/free-ai-video-generator/releases/download/"
           "v5.6.0/")
WEIGHTS = writer.Model("fact checker", "lettucedetect-base-fp16.onnx", RELEASE + "lettucedetect-base-fp16.onnx",
                       299_734_767, "375bdce4696d437539a9353fd591491363d5e1a5eb7af794ffd78b5da1a69076", "MIT")
WORDS = writer.Model("fact checker's word list", "lettucedetect-tokenizer.json",
                     RELEASE + "lettucedetect-tokenizer.json", 3_583_228,
                     "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30", "MIT")
FILES = (WEIGHTS, WORDS)

# Word for word lettucedetect/prompts/qa_prompt_en.txt (0.2.3, MIT): the model was trained on it.
PROMPT = Template(
    "Briefly answer the following question:\n${question}\nBear in mind that your response should be "
    "strictly based on the following ${num_passages} passages:\n${context}\nIn case the passages do not "
    'contain the necessary information to answer the question, please reply with: "Unable to answer '
    'based on given passages."\noutput:')
MAX_TOKENS = 4096    # the model's limit; 12 facts and a step are ~600
SURE = 0.5           # a word counts as not in the facts from this confidence up
DOUBTFUL = 0.3       # a step is marked when this share of its letters isn't in the facts (plan 5.7/1)

_lock = threading.Lock()
_model = None        # (onnxruntime session, tokenizer), loaded on first use
_failed = False      # fetched once per run at most: offline, every story would wait for it


def installed() -> bool:
    return all(writer.installed(m) for m in FILES)


def ready(should_stop=None, status=lambda text: None) -> bool:
    """Whether the checker can run, fetching its files the first time (writer.download: resumes,
    checks the SHA-256). False when they can't be fetched; Stopped passes through."""
    global _failed
    if installed():
        return True
    if _failed:
        return False
    status("Downloading the fact checker (300 MB, only once)...")
    try:
        for m in FILES:
            writer.download(should_stop=should_stop, model=m)
    except writer.WriterError:
        _failed = True
        return False
    return True


def _load():
    global _model
    with _lock:
        if _model is None:
            import onnxruntime as ort
            from tokenizers import Tokenizer
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = max(1, (os.cpu_count() or 2) // 2)   # leave the PC usable
            session = ort.InferenceSession(writer.model_path(WEIGHTS), opts, providers=["CPUExecutionProvider"])
            _model = (session, Tokenizer.from_file(writer.model_path(WORDS)))
        return _model


def unbacked(question: str, facts: list[str], step: str) -> list[tuple[int, int]]:
    """The (start, end) letter spans of ``step`` that the facts don't back. As LettuceDetect's
    TransformerDetector.predict(output_format="spans") with confidence >= SURE."""
    import numpy as np
    session, words = _load()
    context = "\n".join(f"passage {i + 1}: {f}" for i, f in enumerate(facts))
    prompt = PROMPT.substitute(question=question, num_passages=len(facts), context=context)
    enc = words.encode(prompt, step)
    ids, offsets, part = enc.ids, enc.offsets, enc.sequence_ids
    if len(ids) > MAX_TOKENS:   # ponytail: not checked rather than cut; what-ifs use 12 short facts
        return []
    feed = {"input_ids": np.array([ids], dtype=np.int64),
            "attention_mask": np.ones((1, len(ids)), dtype=np.int64)}
    logits = session.run(None, feed)[0][0].astype(np.float32)
    odds = np.exp(logits - logits.max(axis=-1, keepdims=True))
    sure = odds[:, 1] / odds.sum(axis=-1)
    spans: list[list[int]] = []
    open_span = False
    for i, (start, end) in enumerate(offsets):
        if part[i] != 1 or start == end:
            continue
        if sure[i] >= SURE:   # two labels: the same as "predicted not backed"
            if open_span:
                spans[-1][1] = end
            else:
                spans.append([start, end])
            open_span = True
        else:
            open_span = False
    return [(a, b) for a, b in spans]


def doubtful(question: str, facts: list[str], step: str) -> bool:
    letters = sum(b - a for a, b in unbacked(question, facts, step))
    return letters / max(len(step), 1) >= DOUBTFUL
