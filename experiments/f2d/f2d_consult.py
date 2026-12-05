#!/usr/bin/env python3
"""F2D · the planning consult, as a file so the answer is reviewable and re-runnable.

Claude Code is the declared primary advisor for this repository, but as of 2026-12-05 its account is at the
weekly limit (resets 2026-12-08 02:00 +03) — measured, not assumed: `claude -p "Reply with exactly: OK"
--model opus` printed «You've hit your weekly limit». The standing rule names Qwen3.8-max as the third
advisor for planning and for a second failure of the same defect, so the consult runs there and the
substitution is declared in the report rather than hidden.

Rules that are already paid for (pdf-gold-standard-gate skill):
  · `qwen/qwen3-max` is 404; the model id is `qwen/qwen3.8-max-0902`.
  · `reasoning.effort: high` can return ZERO characters (finish=length) because thinking eats the budget;
    the working shape is effort `minimal` + a 600-900s timeout + max_tokens 4000.
  · Never write the output file when the answer is empty (`if c:`) — an empty write erases a good consult.

The prompt files are NOT in the repository (F2C convention: the decision is committed, the transcript is
not); they live under `~/.hermes/cache/scratch/f2d-consults/`. A truncated answer is written WITH a
header saying so and exits non-zero, because a partial transcript that looks complete is worse than none.

Run:  .venv/bin/python experiments/f2d/f2d_consult.py \
        --prompt ~/.hermes/cache/scratch/f2d-consults/CONSULT-2-challenge.md \
        --out ~/.hermes/cache/scratch/f2d-consults/CONSULT-2-challenge.answer.md
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

MODEL = "qwen/qwen3.8-max-0902"
URL = "https://openrouter.ai/api/v1/chat/completions"


def api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if key:
        return key
    for path in (os.path.expanduser("~/.hermes/.env"),):
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                text = line.strip()
                if text.startswith("export "):
                    text = text[len("export "):].strip()
                if text.startswith("OPENROUTER_API_KEY="):
                    return text.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("no OPENROUTER_API_KEY (env or ~/.hermes/.env)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--effort", default="minimal",
                        help="OpenRouter reasoning effort (minimal is the measured working shape; "
                             "high can spend the whole budget thinking and return zero characters)")
    parser.add_argument("--max-tokens", type=int, default=4000)
    args = parser.parse_args()

    with open(args.prompt, encoding="utf-8") as fh:
        prompt = fh.read()

    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content":
             "أنت مراجع تقني عدائي (red team) لعمل هندسي على طبقة نص PDF عربية صادرة من Chrome. "
             "مهمتك إسقاط الخطة بأدلة، لا مجاملتها. كل اعتراض يجب أن يسمّي: الموضع، والسبب، والأمر الذي يحسمه. "
             "إن رأيت أن جزءًا صحيحًا فقل صحيح ولماذا، ولا تخترع عيوبًا. اكتب بالعربية، واترك المصطلحات التقنية بالإنجليزية."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": args.max_tokens,
        "reasoning": {"effort": args.effort},
    }).encode("utf-8")

    request = urllib.request.Request(URL, data=body, headers={
        "Authorization": f"Bearer {api_key()}",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(request, timeout=900) as response:
        payload = json.load(response)

    choice = payload["choices"][0]
    content = (choice.get("message", {}).get("content") or "").strip()
    finish = choice.get("finish_reason")
    print(f"finish={finish} chars={len(content)} model={payload.get('model')}")
    if not content:
        print("EMPTY ANSWER — file not written (a good previous consult must not be erased)")
        return 1
    with open(args.out, "w", encoding="utf-8") as fh:
        if finish != "stop":
            fh.write(f"<!-- TRUNCATED: finish_reason={finish} — the answer below is the whole of what "
                     f"the provider returned; it is not a complete review -->\n\n")
        fh.write(content + "\n")
    print(f"wrote {args.out}")
    return 0 if finish == "stop" else 2


if __name__ == "__main__":
    raise SystemExit(main())
