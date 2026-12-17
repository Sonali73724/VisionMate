"""Export lightweight mobile-ready YOLO ONNX model into assets/models/."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def export_yolo_to_onnx(model_name: str = "yolov8n.pt", imgsz: int = 320, output_dir: str = "assets/models") -> Path:
    from ultralytics import YOLO  # type: ignore

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    model = YOLO(model_name)
    exported_path = Path(
        model.export(
            format="onnx",
            imgsz=imgsz,
            simplify=True,
            opset=12,
            dynamic=False,
        )
    )
    target = out_dir / "yolov8n.onnx"
    if exported_path.resolve() != target.resolve():
        shutil.move(str(exported_path), str(target))
    print(f"Exported mobile ONNX model to: {target}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export YOLO weights to mobile ONNX format.")
    parser.add_argument("--model", default="yolov8n.pt", help="Source YOLO .pt checkpoint")
    parser.add_argument("--imgsz", type=int, default=320, help="Mobile input size (320 recommended)")
    parser.add_argument("--out", default="assets/models", help="Destination directory")
    args = parser.parse_args()
    export_yolo_to_onnx(args.model, args.imgsz, args.out)
