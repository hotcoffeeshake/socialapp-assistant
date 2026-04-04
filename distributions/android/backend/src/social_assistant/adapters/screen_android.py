from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Protocol

from social_assistant.adapters.base import UIState


class ScreenSource(Protocol):
    def capture_png_bytes(self) -> bytes:
        ...


@dataclass(slots=True)
class ADBScreenSource:
    """Capture screenshots from a connected Android device via adb."""

    device_serial: str | None = None
    adb_path: str = "adb"
    timeout_seconds: float = 10.0

    def capture_png_bytes(self) -> bytes:
        cmd = [self.adb_path]
        if self.device_serial:
            cmd.extend(["-s", self.device_serial])
        cmd.extend(["exec-out", "screencap", "-p"])

        completed = subprocess.run(
            cmd,
            capture_output=True,
            check=False,
            timeout=self.timeout_seconds,
        )
        if completed.returncode != 0:
            stderr = completed.stderr.decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"adb screencap failed: {stderr or 'unknown error'}")

        payload = completed.stdout
        png_header = b"\x89PNG\r\n\x1a\n"
        if not payload.startswith(png_header):
            # Some environments produce transformed line endings.
            payload = payload.replace(b"\r\n", b"\n")
            if not payload.startswith(png_header):
                raise RuntimeError("adb screencap output is not a valid PNG")
        return payload


@dataclass(slots=True)
class FileScreenSource:
    """Read screenshot bytes from a local PNG file (for offline tests)."""

    image_path: Path

    def capture_png_bytes(self) -> bytes:
        return self.image_path.read_bytes()


@dataclass(slots=True)
class PaddleOCRService:
    """OCR service backed by PaddleOCR (loaded lazily)."""

    lang: str = "ch"
    use_angle_cls: bool = False
    confidence_threshold: float = 0.40
    _engine: Any | None = field(default=None, init=False, repr=False)

    def extract_text(self, image_bytes: bytes) -> str:
        image_array = self._to_image_array(image_bytes)
        engine = self._get_engine()
        try:
            result = engine.ocr(image_array, cls=self.use_angle_cls)
        except TypeError:
            # PaddleOCR 3.x removed `cls` from the call signature.
            result = engine.ocr(image_array)
        lines = self._extract_lines(result)
        return "\n".join(lines)

    def _get_engine(self) -> Any:
        if self._engine is not None:
            return self._engine
        # In restricted runtimes, ~/.paddlex may be unwritable; fallback to /tmp.
        self._prepare_paddle_home()
        try:
            from paddleocr import PaddleOCR
        except Exception as exc:  # pragma: no cover - depends on local env
            raise RuntimeError(
                "PaddleOCR is not installed. Install with: "
                "python3 -m pip install 'paddleocr>=2.7.0.3' 'paddlepaddle>=3.0.0'"
            ) from exc
        self._engine = PaddleOCR(use_angle_cls=self.use_angle_cls, lang=self.lang)
        return self._engine

    def _prepare_paddle_home(self) -> None:
        # Avoid hard failing before OCR when hoster probing is blocked.
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        try:
            paddle_dir = Path.home() / ".paddlex"
            paddle_dir.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("PADDLE_PDX_HOME", str(paddle_dir))
            modelscope_cache = Path.home() / ".cache" / "modelscope"
            modelscope_cache.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("MODELSCOPE_CACHE", str(modelscope_cache))
        except Exception:
            os.environ["HOME"] = "/tmp"
            os.environ.setdefault("PADDLE_PDX_HOME", "/tmp/.paddlex")
            os.environ.setdefault("MODELSCOPE_CACHE", "/tmp/.cache/modelscope")
            try:
                Path("/tmp/.paddlex").mkdir(parents=True, exist_ok=True)
                Path("/tmp/.cache/modelscope").mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

    def _to_image_array(self, image_bytes: bytes) -> Any:
        try:
            import numpy as np
            from PIL import Image
        except Exception as exc:  # pragma: no cover - depends on local env
            raise RuntimeError(
                "Pillow and numpy are required for OCR preprocessing. "
                "Install with: python3 -m pip install Pillow numpy"
            ) from exc
        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        return np.array(image)

    def _extract_lines(self, result: Any) -> list[str]:
        lines = self._extract_lines_v3(result)
        if lines:
            return lines
        lines: list[str] = []
        self._collect_lines(result, lines)
        return lines

    def _extract_lines_v3(self, result: Any) -> list[str]:
        if not isinstance(result, list):
            return []
        lines: list[str] = []
        for item in result:
            if not isinstance(item, dict):
                continue
            texts = item.get("rec_texts")
            scores = item.get("rec_scores")
            if isinstance(texts, list):
                for idx, text_value in enumerate(texts):
                    if not isinstance(text_value, str):
                        continue
                    score = None
                    if isinstance(scores, list) and idx < len(scores):
                        score = self._as_float(scores[idx])
                    if score is not None and score < self.confidence_threshold:
                        continue
                    text = text_value.strip()
                    if text:
                        lines.append(text)
        return lines

    def _collect_lines(self, node: Any, lines: list[str]) -> None:
        text = self._maybe_extract_text(node)
        if text is not None:
            lines.append(text)
            return
        if isinstance(node, list):
            for item in node:
                self._collect_lines(item, lines)
        elif isinstance(node, tuple):
            for item in node:
                self._collect_lines(item, lines)

    def _maybe_extract_text(self, node: Any) -> str | None:
        if not isinstance(node, (list, tuple)) or len(node) != 2:
            return None
        # Pattern A: [box, (text, score)].
        if isinstance(node[1], (list, tuple)) and len(node[1]) >= 2 and isinstance(node[1][0], str):
            score = self._as_float(node[1][1])
            if score is not None and score < self.confidence_threshold:
                return None
            text = node[1][0].strip()
            return text or None
        # Pattern B: (text, score).
        if isinstance(node[0], str):
            score = self._as_float(node[1])
            if score is not None and score < self.confidence_threshold:
                return None
            text = node[0].strip()
            return text or None
        return None

    def _as_float(self, value: Any) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None


@dataclass(slots=True)
class AndroidScreenAdapter:
    """Screen-first adapter for mirrored Android window."""

    ocr: PaddleOCRService
    screen_source: ScreenSource
    roi: tuple[int, int, int, int] | None = None
    debug_roi_output_path: Path | None = None
    output_enabled: bool = False
    output_dry_run: bool = False
    input_box_tap: tuple[int, int] | None = None
    send_button_tap: tuple[int, int] | None = None
    platform: str = "android_screen"

    def platform_name(self) -> str:
        return self.platform

    def grab_screen(self) -> bytes:
        return self.screen_source.capture_png_bytes()

    def read_state(self) -> UIState:
        screen = self.grab_screen()
        prepared = self._prepare_image_for_ocr(screen)
        raw = self.ocr.extract_text(prepared)
        messages = [line.strip() for line in raw.splitlines() if line.strip()]
        contact_name = self._infer_contact_name(messages)
        contact_id = self._build_contact_id(contact_name)
        return UIState(
            platform=self.platform,
            contact_id=contact_id,
            contact_name=contact_name,
            visible_messages=messages,
            raw_text=raw,
        )

    def _prepare_image_for_ocr(self, image_bytes: bytes) -> bytes:
        try:
            from PIL import Image, ImageEnhance
        except Exception as exc:  # pragma: no cover - depends on local env
            raise RuntimeError(
                "Pillow is required for ROI crop support. "
                "Install with: python3 -m pip install Pillow"
            ) from exc

        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        if self.roi is not None:
            image = self._crop_roi(image)
        image = self._enhance_for_ocr(image, ImageEnhance)
        if self.debug_roi_output_path is not None:
            image.save(self.debug_roi_output_path)

        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()

    def _crop_roi(self, image: Any) -> Any:
        x, y, w, h = self.roi or (0, 0, image.width, image.height)
        if w <= 0 or h <= 0:
            raise ValueError("roi width and height must be positive")
        left = max(0, x)
        top = max(0, y)
        right = min(image.width, x + w)
        bottom = min(image.height, y + h)
        if right <= left or bottom <= top:
            raise ValueError("roi is outside of image bounds")
        return image.crop((left, top, right, bottom))

    def _enhance_for_ocr(self, image: Any, enhancer: Any) -> Any:
        target_min_width = 1800
        if image.width < target_min_width:
            scale = float(target_min_width) / float(max(1, image.width))
            new_w = int(image.width * scale)
            new_h = int(image.height * scale)
            image = image.resize((new_w, new_h))
        # Slight sharpening/contrast boosts improve small-font chat OCR in mirrored screens.
        image = enhancer.Contrast(image).enhance(1.15)
        image = enhancer.Sharpness(image).enhance(1.25)
        return image

    def fill_input(self, text: str) -> None:
        if not self.output_enabled:
            return
        self._tap(self.input_box_tap, "input_box_tap is required when output is enabled")
        self._input_text(text)

    def send(self) -> None:
        if not self.output_enabled:
            return
        self._tap(self.send_button_tap, "send_button_tap is required when output is enabled")

    def _tap(self, point: tuple[int, int] | None, error_message: str) -> None:
        if point is None:
            raise ValueError(error_message)
        x, y = point
        self._run_adb_shell(["input", "tap", str(x), str(y)])

    def _input_text(self, text: str) -> None:
        payload = self._encode_adb_text(text)
        self._run_adb_shell(["input", "text", payload])

    def _encode_adb_text(self, text: str) -> str:
        collapsed = " ".join(text.split())
        escaped = collapsed.replace(" ", "%s")
        # Keep behavior predictable for shell-sensitive chars.
        for token in ("&", "|", ";", "<", ">", "$", "`", '"', "'", "\\"):
            escaped = escaped.replace(token, "")
        return escaped

    def _run_adb_shell(self, subcmd: list[str]) -> None:
        if not isinstance(self.screen_source, ADBScreenSource):
            raise ValueError("output actions require --source adb")
        cmd = [self.screen_source.adb_path]
        if self.screen_source.device_serial:
            cmd.extend(["-s", self.screen_source.device_serial])
        cmd.extend(["shell", *subcmd])
        if self.output_dry_run:
            print(f"ADB_DRY_RUN {' '.join(cmd)}")
            return
        completed = subprocess.run(
            cmd,
            capture_output=True,
            check=False,
            timeout=self.screen_source.timeout_seconds,
        )
        if completed.returncode != 0:
            stderr = completed.stderr.decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"adb shell command failed: {stderr or 'unknown error'}")

    def _infer_contact_name(self, messages: list[str]) -> str | None:
        # Heuristic: find speaker prefix in lines like "Alice: ..." or "王富贵：..."
        candidates: dict[str, int] = {}
        blocked = {
            "me",
            "我",
            "you",
            "你",
            "新线程",
            "线程",
            "相关文件",
            "自动化",
            "技能",
            "通知",
            "搜索",
            "设置",
            "网络",
            "蓝牙",
            "wifi",
            "vpn",
            "home",
            "bash",
            "python",
            "review",
        }
        for line in messages:
            match = re.match(r"^\s*([^:：\[\]（）()]{1,24})\s*[:：]", line)
            if not match:
                continue
            name = match.group(1).strip()
            key = name.lower()
            if key in blocked:
                continue
            if key.startswith("me"):
                continue
            if any(token in key for token in ("文件", "线程", "review", "python", "http", "https")):
                continue
            if any(token in name for token in ("月", "日", ":", "：")) and any(ch.isdigit() for ch in name):
                continue
            if len(name) < 2:
                continue
            candidates[name] = candidates.get(name, 0) + 1
        if not candidates:
            return None
        return sorted(candidates.items(), key=lambda item: (-item[1], len(item[0])))[0][0]

    def _build_contact_id(self, contact_name: str | None) -> str | None:
        if not contact_name:
            return None
        normalized = re.sub(r"\s+", "_", contact_name.strip().lower())
        normalized = re.sub(r"[^a-z0-9_\u4e00-\u9fff-]", "", normalized)
        normalized = normalized.strip("_-")
        return normalized or None
