# vLLM FP8 quantization test: H100 vs L40S

**Does FP8 make your GPU serve more users, and what does it cost in answer quality?**

Same model (Mistral 7B Instruct v0.3), same vLLM version (0.8.5), same load test and the same 20 quality questions, served six ways on two GPU types: BF16, FP8 weights, and FP8 weights plus an FP8 KV cache, on an H100 80GB and an L40S 48GB.

## Results at a glance

Output tokens per second (all requests together), prompts of up to 500 tokens, answers of 250 tokens:

| GPU | Precision | 1 request | 16 at once | 128 at once | Time per token, 1 request | TTFT p95, 128 at once | Quality (20 questions) |
|---|---|---:|---:|---:|---:|---:|---|
| H100 80GB | BF16 | 140 | 1,878 | 8,403 | 7.1 ms | 231 ms | baseline |
| H100 80GB | **FP8 weights** | **191** | **2,371** | **10,252** | **5.2 ms** | 266 ms | no visible change |
| H100 80GB | FP8 weights + FP8 KV | 169 | 2,040 | 7,433 | 5.9 ms | 268 ms | no visible change |
| L40S 48GB | BF16 | 48 | 582 | 2,587 | 20.7 ms | 2,591 ms | baseline |
| L40S 48GB | **FP8 weights** | **77** | **903** | **3,491** | **12.9 ms** | **1,625 ms** | no visible change |
| L40S 48GB | FP8 weights + FP8 KV | 75 | 890 | 2,890 | 13.1 ms | 3,776 ms | no visible change |

![Output tokens per second and TTFT p95 for every run](results/charts/throughput-and-ttft.png)

## What we found

1. **FP8 weights are close to a free upgrade.** +16–37% output on the H100 and +35–61% on the L40S, with one added argument and no new model download. Every new token means reading all the weights from GPU memory, and FP8 halves those bytes. The L40S has much less memory bandwidth, so it gains more.
2. **An FP8 KV cache doubled the cache but made this workload slower**, by up to 27% on the H100 and 17% on the L40S. This test never fills the KV cache, so the extra space went unused while the FP8 conversion added work. It's a capacity setting for long prompts or many users, not a speed setting. Measure it on that kind of workload before using it.
3. **On the L40S, the FP8 KV cache quietly switched the engine.** vLLM 0.8.5 fell back from V1 to V0 (with XFormers attention and chunked prefill off). After changing any flag, read the startup log.
4. **One H100 did the work of about 3–3.5 L40S in BF16**, and about 2.5–3 with FP8 weights. Decode follows memory bandwidth (3.35 TB/s against 864 GB/s); the first token follows compute.
5. **No visible quality loss.** All runs scored the same 8/10 after reading the answers. FP8 reworded most open answers without changing their meaning ([details](results/quality.md)).
6. **The test is repeatable.** A BF16 repeat nine days later matched within about 1% and gave word-for-word the same answers.

![Measured time per token against the memory-bandwidth limit](results/charts/tpot-vs-bandwidth.png)

## The runs

Each run changes one thing from the run before:

| Run | GPU | Weights | KV cache | Arguments added to vLLM |
|---|---|---|---|---|
| R0 | H100 80GB | BF16 | BF16 | none |
| R0b | H100 80GB | BF16 | BF16 | none (repeat, to check the test is stable) |
| R1 | H100 80GB | FP8 | BF16 | `--quantization=fp8` |
| R2 | H100 80GB | FP8 | FP8 | `--quantization=fp8 --kv-cache-dtype=fp8` |
| R3 | L40S 48GB | BF16 | BF16 | none |
| R4 | L40S 48GB | FP8 | BF16 | `--quantization=fp8` |
| R5 | L40S 48GB | FP8 | FP8 | `--quantization=fp8 --kv-cache-dtype=fp8` |

Full tables: [H100](results/h100-80gb.md) · [L40S](results/l40s-48gb.md) · [answer quality](results/quality.md)

![How each GPU's memory was used](results/charts/gpu-memory.png)

## How to run it yourself

You need a Kubernetes or OpenShift cluster with an NVIDIA GPU and `kubectl` (or `oc`). The load test is the same as in [vllm-capacity-test](https://github.com/sagirk07/vllm-capacity-test); its scripts are included here so this repo works on its own.

**1. Start the vLLM server** for the first run. Edit the places marked `EDIT` in `k8s/vllm-deployment.yaml` (GPU type, image, model folder, volume), then:

```bash
kubectl apply -n <namespace> -f k8s/vllm-deployment.yaml
kubectl logs -n <namespace> deploy/vllm -f        # wait for "Application startup complete", then Ctrl+C
```

**2. Start the test pod** (CPU only, same vLLM image). Edit `k8s/bench-pod.yaml`, then:

```bash
kubectl apply -n <namespace> -f k8s/bench-pod.yaml
```

vLLM 0.8.5 only: the image lacks two packages the load test needs. Install them without changing any package already in the image:

```bash
kubectl exec -n <namespace> vllm-bench -- sh -c "pip freeze | grep -v '@' > /tmp/constraints.txt && pip install --user -c /tmp/constraints.txt pandas datasets"
```

**3. Set your values** at the top of `scripts/sweep.sh` (namespace, pod, Service URL, model name, tokenizer path).

**4. For each run:**

```bash
# a) change one thing in k8s/vllm-deployment.yaml (GPU type, or un-comment the FP8 lines), then apply it
kubectl apply -n <namespace> -f k8s/vllm-deployment.yaml

# b) check what vLLM actually started: engine (V1/V0), quantization, weights memory, KV cache size
kubectl logs -n <namespace> deploy/vllm | grep -iE 'Initializing a V|Falling back|model loading took|kv cache size|maximum concurrency|Application startup complete'

# c) empty the test pod's results, then run the load test (about 5 minutes on an H100)
kubectl exec -n <namespace> vllm-bench -- sh -c 'rm -rf /tmp/results/*'
OUT_DIR=results/R1-h100-fp8 bash scripts/sweep.sh            # on OpenShift: KUBECTL=oc OUT_DIR=... bash scripts/sweep.sh

# d) run the quality check while the same server is running
kubectl exec -i -n <namespace> vllm-bench -- python3 - R1-h100-fp8 < scripts/quality.py > results/R1-h100-fp8/quality.json
```

Wait for **Application startup complete** before step c, or the first levels of the load test will fail.

**5. Compare the answers** of all runs with the first one:

```bash
python3 scripts/compare.py results R0-h100-bf16 > results/compare.txt
```

(No Python on your machine? `scripts/compare.py` explains how to run it inside the test pod.)

## Repo layout

```
k8s/vllm-deployment.yaml   example vLLM server (one GPU) with the FP8 lines to switch on
k8s/bench-pod.yaml         test-client pod (CPU only, same vLLM image)
scripts/sweep.sh           load test at 1, 4, 16, 32, 64 and 128 concurrent requests
scripts/summarize.py       summary table (used by sweep.sh)
scripts/quality.py         20 questions at temperature 0: 10 scored, 10 open
scripts/compare.py         compares every run's answers with the baseline run
results/                   full result tables and charts
```

## Notes

- Tested with vLLM 0.8.5. FP8 support, engine fallbacks and defaults change between versions: newer releases may run an FP8 KV cache on the V1 engine on more GPUs. Check the vLLM docs for your version, and re-run the test after an upgrade.
- `--quantization=fp8` quantizes a BF16 model while loading, with no calibration. Pre-quantized FP8 checkpoints and calibrated KV-cache scales may give different speed and quality.
- The quality check is a smoke test: 10 scored questions catch a big drop, not a small one. Evaluate on your own use case before production.
- GPU figures (H100 SXM: 3.35 TB/s, 989/1,979 dense BF16/FP8 TFLOPS; L40S: 864 GB/s, 362/733) are from NVIDIA's datasheets.
- Results depend on GPU, model, vLLM version, settings and workload. Treat them as an illustration, not a guarantee.

## License

MIT. Created by Sagir Pathan.
