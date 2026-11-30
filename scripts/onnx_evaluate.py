"""Export the FashionSigLIP vision tower to ONNX, verify parity with PyTorch and benchmark both runtimes.

Usage (from the repository root):
    backend/.venv/Scripts/python scripts/onnx_evaluate.py            # Windows
    backend/.venv/bin/python scripts/onnx_evaluate.py                # Linux/macOS

Outputs:
    <MODEL_CACHE_DIR>/onnx/fashion_siglip_vision.onnx (+ .meta.json used by the API to decide whether ONNX is used)
    docs/benchmarks/onnx_results.json and docs/benchmarks/ONNX_RESULTS.md

Parity inputs are self-generated garment drawings and noise images (no licensed photo dataset is bundled), so
the parity check validates numerical equivalence of the two runtimes, not model accuracy.
"""

from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

import numpy as np  # noqa: E402
import onnx  # noqa: E402
import onnxruntime as ort  # noqa: E402
import torch  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from app.computer_vision.embedder import ONNX_FILENAME, ONNX_META_FILENAME, FashionEncoder  # noqa: E402
from app.core.config import get_settings  # noqa: E402

PARITY_MIN_COSINE = 0.9999
PARITY_MAX_ABS = 1e-3


class VisionTower(torch.nn.Module):
    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, pixel_values: torch.Tensor) -> torch.Tensor:
        return self.model.encode_image(pixel_values)


def test_images(n: int = 24) -> list[Image.Image]:
    rng = np.random.default_rng(0)
    images = []
    for i in range(n):
        if i % 3 == 2:
            images.append(Image.fromarray(rng.integers(0, 255, (300, 260, 3), dtype=np.uint8)))
            continue
        img = Image.new("RGB", (400, 400), tuple(int(v) for v in rng.integers(180, 250, 3)))
        d = ImageDraw.Draw(img)
        color = tuple(int(v) for v in rng.integers(0, 255, 3))
        if i % 3 == 0:
            d.polygon([(120, 80), (280, 80), (330, 140), (300, 160), (280, 140), (280, 340), (120, 340), (120, 140),
                       (100, 160), (70, 140)], fill=color)
        else:
            d.polygon([(140, 50), (260, 50), (275, 360), (215, 360), (200, 150), (185, 360), (125, 360)], fill=color)
        images.append(img)
    return images


def bench(fn, batch: np.ndarray | torch.Tensor, runs: int) -> dict[str, float]:  # type: ignore[no-untyped-def]
    for _ in range(3):
        fn(batch)
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        fn(batch)
        times.append((time.perf_counter() - start) * 1000)
    times.sort()
    return {"mean_ms": round(statistics.mean(times), 2), "p50_ms": round(times[len(times) // 2], 2),
            "p95_ms": round(times[int(len(times) * 0.95) - 1], 2), "runs": runs}


def main() -> None:
    settings = get_settings()
    out_dir = settings.model_cache_dir / "onnx"
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / ONNX_FILENAME
    torch.set_num_threads(4)
    print("Loading PyTorch model...")
    encoder = FashionEncoder(settings.cv_model_name, backend="torch")
    tower = VisionTower(encoder.model).eval()
    images = test_images()
    pixels = torch.stack([encoder.preprocess(i) for i in images])

    print("Exporting to ONNX...")
    export_error = None
    t0 = time.perf_counter()
    try:
        torch.onnx.export(tower, (pixels[:1],), str(onnx_path), input_names=["pixel_values"],
                          output_names=["image_embeds"], dynamic_axes={"pixel_values": {0: "batch"},
                                                                       "image_embeds": {0: "batch"}},
                          opset_version=17, dynamo=False)
    except Exception as exc:  # noqa: BLE001 - report export failures honestly
        export_error = f"{type(exc).__name__}: {exc}"
    export_seconds = round(time.perf_counter() - t0, 1)
    results: dict[str, object] = {"model": settings.cv_model_name, "export_seconds": export_seconds,
                                  "export_error": export_error, "created_at": datetime.now(UTC).isoformat()}
    if export_error is None:
        model = onnx.load(str(onnx_path))
        onnx.checker.check_model(model)
        ops = sorted({n.op_type for n in model.graph.node})
        results |= {"onnx_opset": 17, "onnx_file_mb": round(onnx_path.stat().st_size / 1e6, 1), "onnx_ops": ops}

        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.intra_op_num_threads = 4
        session = ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])

        with torch.inference_mode():
            torch_out = tower(pixels).float().numpy()
        onnx_out = session.run(None, {"pixel_values": pixels.numpy()})[0]
        t_norm = torch_out / np.linalg.norm(torch_out, axis=1, keepdims=True)
        o_norm = onnx_out / np.linalg.norm(onnx_out, axis=1, keepdims=True)
        cos = (t_norm * o_norm).sum(axis=1)
        max_abs = float(np.abs(torch_out - onnx_out).max())
        parity = bool(cos.min() >= PARITY_MIN_COSINE and max_abs <= PARITY_MAX_ABS)
        # Zero-shot label agreement on the same inputs (end-to-end behavioural parity).
        from app.computer_vision.zero_shot import ZeroShotClassifier

        zs = ZeroShotClassifier(encoder, settings.model_cache_dir)
        agree = sum(zs.predict(t, "subcategory").label == zs.predict(o, "subcategory").label
                    for t, o in zip(t_norm, o_norm, strict=True))
        results |= {"parity": {"inputs": len(images), "min_cosine": float(cos.min()), "mean_cosine": float(cos.mean()),
                               "max_abs_diff": max_abs, "top1_label_agreement": f"{agree}/{len(images)}",
                               "thresholds": {"min_cosine": PARITY_MIN_COSINE, "max_abs": PARITY_MAX_ABS},
                               "passed": parity}}

        print("Benchmarking...")
        one, eight = pixels[:1], pixels[:8]

        def torch_fn(x: torch.Tensor) -> None:
            with torch.inference_mode():
                tower(x)

        results["latency"] = {
            "pytorch_batch1": bench(torch_fn, one, 20), "onnx_batch1": bench(
                lambda x: session.run(None, {"pixel_values": x}), one.numpy(), 20),
            "pytorch_batch8": bench(torch_fn, eight, 8), "onnx_batch8": bench(
                lambda x: session.run(None, {"pixel_values": x}), eight.numpy(), 8),
        }

        # Optional dynamic INT8 quantisation: reported, never used automatically.
        try:
            from onnxruntime.quantization import QuantType, quantize_dynamic

            q_path = out_dir / "fashion_siglip_vision.int8.onnx"
            quantize_dynamic(str(onnx_path), str(q_path), weight_type=QuantType.QInt8)
            q_session = ort.InferenceSession(str(q_path), options, providers=["CPUExecutionProvider"])
            q_out = q_session.run(None, {"pixel_values": pixels.numpy()})[0]
            q_norm = q_out / np.linalg.norm(q_out, axis=1, keepdims=True)
            q_cos = (t_norm * q_norm).sum(axis=1)
            q_agree = sum(zs.predict(t, "subcategory").label == zs.predict(q, "subcategory").label
                          for t, q in zip(t_norm, q_norm, strict=True))
            results["int8_dynamic"] = {
                "file_mb": round(q_path.stat().st_size / 1e6, 1), "min_cosine_vs_fp32_torch": float(q_cos.min()),
                "mean_cosine_vs_fp32_torch": float(q_cos.mean()), "top1_label_agreement": f"{q_agree}/{len(images)}",
                "batch1": bench(lambda x: q_session.run(None, {"pixel_values": x}), one.numpy(), 20),
                "used_in_production": False}
        except Exception as exc:  # noqa: BLE001
            results["int8_dynamic"] = {"error": f"{type(exc).__name__}: {exc}"}

        lat = results["latency"]
        meta = {"parity_passed": parity, "model": settings.cv_model_name, "created_at": results["created_at"],
                "faster_at_batch1": lat["onnx_batch1"]["mean_ms"] < lat["pytorch_batch1"]["mean_ms"],
                "faster_at_batch8": lat["onnx_batch8"]["mean_ms"] < lat["pytorch_batch8"]["mean_ms"]}
        (out_dir / ONNX_META_FILENAME).write_text(json.dumps(meta, indent=2))
    results["environment"] = {
        "platform": platform.platform(), "processor": platform.processor(), "cpu_count": os.cpu_count(),
        "python": platform.python_version(), "torch": torch.__version__, "onnx": onnx.__version__,
        "onnxruntime": ort.__version__, "torch_threads": torch.get_num_threads(), "ort_intra_op_threads": 4,
        "device": "CPU only (no GPU)"}
    bench_dir = REPO / "docs" / "benchmarks"
    bench_dir.mkdir(parents=True, exist_ok=True)
    (bench_dir / "onnx_results.json").write_text(json.dumps(results, indent=2))
    write_markdown(results, bench_dir / "ONNX_RESULTS.md")
    print(json.dumps(results, indent=2))


def write_markdown(r: dict, path: Path) -> None:  # type: ignore[type-arg]
    lines = ["# ONNX evaluation: FashionSigLIP vision tower", "",
             f"Generated by `scripts/onnx_evaluate.py` on {r['created_at']} (measured, not estimated).", ""]
    env = r["environment"]
    lines += ["## Environment", "", *(f"- **{k}**: {v}" for k, v in env.items()), ""]
    if r.get("export_error"):
        lines += ["## Export failed", "", f"`{r['export_error']}`", "",
                  "The API keeps using the PyTorch backend (automatic fallback)."]
        path.write_text("\n".join(lines))
        return
    p = r["parity"]
    lines += ["## Export", "", f"- Opset 17, file size {r['onnx_file_mb']} MB, exported in {r['export_seconds']} s",
              f"- Operators: {', '.join(r['onnx_ops'])}", "",
              "## Output parity (same preprocessed inputs)", "",
              f"- Inputs: {p['inputs']} self-generated images (garment drawings + noise)",
              f"- Min / mean cosine similarity: {p['min_cosine']:.7f} / {p['mean_cosine']:.7f}",
              f"- Max absolute difference: {p['max_abs_diff']:.2e}",
              f"- Zero-shot top-1 label agreement: {p['top1_label_agreement']}",
              f"- **Parity check passed: {p['passed']}** (thresholds: cosine >= {p['thresholds']['min_cosine']}, "
              f"max abs <= {p['thresholds']['max_abs']})", "", "## Latency (CPU)", "",
              "| Runtime | Batch | mean ms | p50 ms | p95 ms | runs |", "|---|---|---|---|---|---|"]
    for key, label in (("pytorch_batch1", "PyTorch"), ("onnx_batch1", "ONNX Runtime"), ("pytorch_batch8", "PyTorch"),
                       ("onnx_batch8", "ONNX Runtime")):
        v = r["latency"][key]
        lines.append(f"| {label} | {key[-1]} | {v['mean_ms']} | {v['p50_ms']} | {v['p95_ms']} | {v['runs']} |")
    b1, o1 = r["latency"]["pytorch_batch1"]["mean_ms"], r["latency"]["onnx_batch1"]["mean_ms"]
    lines += ["", f"Measured speed-up at batch 1 (mean): {b1 / o1:.2f}x "
                  f"({'ONNX faster' if o1 < b1 else 'ONNX not faster'} on this machine).", ""]
    q = r.get("int8_dynamic", {})
    if "error" in q:
        lines += ["## INT8 dynamic quantisation", "", f"Failed: `{q['error']}`"]
    elif q:
        lines += ["## INT8 dynamic quantisation (evaluated, not used)", "",
                  f"- File size {q['file_mb']} MB; min/mean cosine vs FP32 PyTorch {q['min_cosine_vs_fp32_torch']:.4f} / "
                  f"{q['mean_cosine_vs_fp32_torch']:.4f}; zero-shot agreement {q['top1_label_agreement']}",
                  f"- Batch-1 mean latency {q['batch1']['mean_ms']} ms", ""]
    path.write_text("\n".join(lines))


if __name__ == "__main__":
    main()
