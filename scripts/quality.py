#!/usr/bin/env python3
"""Quality smoke check: the same 20 questions at temperature 0, sent one at a time.

10 scored questions have one correct answer (checked with a regex).
10 open questions are saved in full, so you can compare runs with compare.py.

Run it inside the test pod, so it reaches the vLLM Service directly:
  kubectl exec -i -n <namespace> vllm-bench -- python3 - R1-h100-fp8 < scripts/quality.py > results/R1-h100-fp8/quality.json
A short summary goes to the screen; the full answers go to the JSON file.

Settings (environment variables inside the pod, all optional):
  VLLM_URL        default http://vllm:8000/v1/chat/completions
  MODEL_NAME      default mistral-7b (your --served-model-name)
  OPENAI_API_KEY  sent as the API key if your server uses --api-key
To change one from the command line:
  kubectl exec -i -n <namespace> vllm-bench -- env VLLM_URL=http://my-vllm:8000/v1/chat/completions python3 - R1 < scripts/quality.py > quality.json
Uses only the Python standard library.
"""
import json
import os
import re
import sys
import time
import urllib.request

URL = os.environ.get("VLLM_URL", "http://vllm:8000/v1/chat/completions")
MODEL = os.environ.get("MODEL_NAME", "mistral-7b")
KEY = os.environ.get("OPENAI_API_KEY", "")
LABEL = sys.argv[1] if len(sys.argv) > 1 else "run"

# 10 questions with one correct answer (scored)
SCORED = [
    ("What is 17 multiplied by 23?", r"\b391\b"),
    ("What is 144 divided by 12?", r"\b12\b"),
    ("A shop sells pens at 3 riyals each. How much do 14 pens cost, in riyals?", r"\b42\b"),
    ("What is the capital of Japan?", r"\btokyo\b"),
    ("How many days are there in a leap year?", r"\b366\b"),
    ("What is the chemical symbol for gold?", r"\bau\b"),
    ("A train travels at 60 km per hour for 2.5 hours. How many km does it travel?", r"\b150\b"),
    ("What is 15 percent of 200?", r"\b30\b"),
    ("Which planet is known as the Red Planet?", r"\bmars\b"),
    ("What is the square root of 81?", r"\b9\b"),
]
# 10 open questions (compare the answers between runs)
OPEN = [
    "Explain what a Kubernetes Service does, in two sentences.",
    "Write a short, polite email declining a meeting invitation.",
    "Give three benefits of using GPUs for AI inference, as bullet points.",
    "What is the difference between a process and a thread?",
    "Give three tips to reduce energy use in an office.",
    "Translate into French: The meeting starts at ten o'clock tomorrow.",
    "Write a Python function that checks whether a number is prime.",
    "Explain what an API is to a non-technical manager.",
    "List the steps to troubleshoot a slow website.",
    "What are the risks of storing passwords in plain text?",
]
PREFIX = "Answer with only the final answer, no explanation. "


def ask(question, max_tokens):
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": question}],
        "temperature": 0,
        "max_tokens": max_tokens,
    }).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {KEY}",
    })
    start = time.time()
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.load(resp)
    answer = data["choices"][0]["message"]["content"].strip()
    return answer, data["usage"]["completion_tokens"], round(time.time() - start, 2)


def say(text):
    print(text, file=sys.stderr, flush=True)


results, score = [], 0
say(f"Quality check {LABEL}: {len(SCORED)} scored + {len(OPEN)} open questions")
for i, (question, pattern) in enumerate(SCORED, 1):
    answer, tokens, secs = ask(PREFIX + question, 32)
    ok = re.search(pattern, answer, re.IGNORECASE) is not None
    score += ok
    results.append({"id": f"S{i}", "type": "scored", "question": question, "answer": answer,
                    "correct": ok, "tokens": tokens, "seconds": secs})
    say(f"  S{i:<2} {'OK  ' if ok else 'WRONG'} {answer[:60]}")
for i, question in enumerate(OPEN, 1):
    answer, tokens, secs = ask(question, 256)
    results.append({"id": f"O{i}", "type": "open", "question": question, "answer": answer,
                    "tokens": tokens, "seconds": secs})
    say(f"  O{i:<2} {tokens:>3} tokens  {answer[:60].replace(chr(10), ' ')}")
say(f"Score: {score}/{len(SCORED)}  (read the answers too: a regex can pass a wrong answer)")
json.dump({"label": LABEL, "model": MODEL, "score": score, "total": len(SCORED),
           "results": results}, sys.stdout, indent=2, ensure_ascii=False)
print()
