from __future__ import annotations

import base64
from dataclasses import dataclass
import re
import subprocess
import time
from xml.etree import ElementTree as ET

from social_assistant.adapters.autoglm_controller import AutoGLMController
from social_assistant.adapters.base import UIState
from social_assistant.core.llm import LLMClient


@dataclass(slots=True)
class AndroidWatcher:
    adb_path: str = "adb"
    use_adb_keyboard: bool = True
    adbk_ime_id: str = "com.android.adbkeyboard/.AdbIME"
    vision_client: LLMClient | None = None
    _last_user_ime: str | None = None

    def _run(self, args: list[str], *, check: bool = True, timeout: float = 20.0) -> subprocess.CompletedProcess[bytes]:
        cmd = [self.adb_path, *args]
        return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)

    def launch_package(self, package_name: str) -> None:
        # Monkey launch is robust across most apps without activity name.
        self._run(["shell", "monkey", "-p", package_name, "-c", "android.intent.category.LAUNCHER", "1"], check=False)

    def _top_resumed_package(self) -> str | None:
        proc = self._run(["shell", "dumpsys", "activity", "activities"], check=False, timeout=10.0)
        out = self._decode(proc)
        for line in out.splitlines():
            if "topResumedActivity=" not in line:
                continue
            m = re.search(r"\s([a-zA-Z0-9._]+)/[A-Za-z0-9._$]+", line)
            if m:
                return m.group(1).strip()
        return None

    def is_package_foreground(self, package_name: str) -> bool:
        top_pkg = self._top_resumed_package()
        return bool(top_pkg and top_pkg == package_name)

    def capture_screenshot_png(self) -> bytes:
        # exec-out keeps png binary unchanged.
        proc = self._run(["exec-out", "screencap", "-p"], check=True)
        data = bytes(proc.stdout or b"")
        if not data:
            raise RuntimeError("adb screencap returned empty bytes")
        return data

    @staticmethod
    def _decode(proc: subprocess.CompletedProcess[bytes]) -> str:
        return (bytes(proc.stdout or b"") + b"\n" + bytes(proc.stderr or b"")).decode("utf-8", errors="ignore")

    def _screen_size(self) -> tuple[int, int] | None:
        proc = self._run(["shell", "wm", "size"], check=False)
        out = self._decode(proc)
        m = re.search(r"(\d+)\s*x\s*(\d+)", out)
        if not m:
            return None
        w = int(m.group(1))
        h = int(m.group(2))
        if w <= 0 or h <= 0:
            return None
        return (w, h)

    def _tap_probable_input(self) -> None:
        size = self._screen_size()
        if size is None:
            return
        w, h = size
        x = max(1, int(w * 0.5))
        y = max(1, int(h * 0.93))
        self._run(["shell", "input", "tap", str(x), str(y)], check=False)

    @staticmethod
    def _parse_bounds(bounds: str) -> tuple[int, int, int, int] | None:
        m = re.match(r"^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$", str(bounds).strip())
        if not m:
            return None
        x1, y1, x2, y2 = (int(m.group(i)) for i in range(1, 5))
        if x2 <= x1 or y2 <= y1:
            return None
        return (x1, y1, x2, y2)

    @staticmethod
    def _bounds_center(bounds: tuple[int, int, int, int]) -> tuple[int, int]:
        x1, y1, x2, y2 = bounds
        return ((x1 + x2) // 2, (y1 + y2) // 2)

    def _dump_ui_xml(self) -> str | None:
        # uiautomator dump writes XML to /sdcard; then we read it back.
        dump = self._run(["shell", "uiautomator", "dump", "/sdcard/window_dump.xml"], check=False, timeout=15.0)
        dump_out = self._decode(dump).lower()
        if dump.returncode != 0 or "error" in dump_out:
            return None
        read = self._run(["shell", "cat", "/sdcard/window_dump.xml"], check=False, timeout=10.0)
        xml_text = self._decode(read)
        if read.returncode != 0 or "<hierarchy" not in xml_text:
            return None
        return xml_text

    def _find_send_tap_point(self, xml_text: str) -> tuple[int, int] | None:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return None
        keywords = ("发送", "send")
        candidates: list[tuple[int, tuple[int, int]]] = []
        for node in root.iter("node"):
            bounds_raw = node.attrib.get("bounds", "")
            bounds = self._parse_bounds(bounds_raw)
            if bounds is None:
                continue
            text = (node.attrib.get("text") or "").strip().lower()
            desc = (node.attrib.get("content-desc") or "").strip().lower()
            resid = (node.attrib.get("resource-id") or "").strip().lower()
            klass = (node.attrib.get("class") or "").strip().lower()
            clickable = (node.attrib.get("clickable") or "").strip().lower() == "true"
            if not clickable:
                continue
            score = 0
            has_keyword = False
            if any(k in text for k in keywords):
                score += 100
                has_keyword = True
            if any(k in desc for k in keywords):
                score += 90
                has_keyword = True
            if "send" in resid or "发送" in resid:
                score += 80
                has_keyword = True
            if not has_keyword:
                continue
            if "button" in klass:
                score += 30
            elif "textview" in klass:
                score += 15
            x, y = self._bounds_center(bounds)
            # Favor controls near bottom-right where IM send usually lives.
            score += min(20, x // 50) + min(20, y // 100)
            candidates.append((score, (x, y)))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    @staticmethod
    def _ui_root_package(xml_text: str) -> str | None:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return None
        first = root.find("node")
        if first is None:
            return None
        pkg = (first.attrib.get("package") or "").strip()
        return pkg or None

    @staticmethod
    def _has_probable_chat_input(xml_text: str) -> bool:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return False
        for node in root.iter("node"):
            klass = (node.attrib.get("class") or "").lower()
            resid = (node.attrib.get("resource-id") or "").lower()
            focusable = (node.attrib.get("focusable") or "").lower() == "true"
            enabled = (node.attrib.get("enabled") or "").lower() == "true"
            if not enabled:
                continue
            if "edittext" in klass:
                return True
            if ("input" in resid or resid.endswith("_et") or resid.endswith(":id/et")) and focusable:
                return True
        return False

    def _tap_send_from_ui_dump(self) -> bool:
        xml_text = self._dump_ui_xml()
        if not xml_text:
            return False
        root_pkg = self._ui_root_package(xml_text)
        if root_pkg == "com.android.systemui":
            # Notification/control center overlay can mask the app UI.
            self._run(["shell", "input", "keyevent", "4"], check=False)
            time.sleep(0.2)
            xml_text = self._dump_ui_xml() or xml_text
        point = self._find_send_tap_point(xml_text)
        if point is None:
            return False
        x, y = point
        self._run(["shell", "input", "tap", str(x), str(y)], check=False)
        return True

    def _current_ime(self) -> str | None:
        proc = self._run(["shell", "settings", "get", "secure", "default_input_method"], check=False)
        out = self._decode(proc).strip()
        if not out or out.lower() == "null":
            return None
        return out.splitlines()[0].strip() or None

    def _find_user_ime(self) -> str | None:
        proc = self._run(["shell", "ime", "list", "-s"], check=False)
        out = self._decode(proc).strip()
        for line in out.splitlines():
            ime = line.strip()
            if ime and ime != self.adbk_ime_id:
                return ime
        return None

    @staticmethod
    def _escape_for_adb_input(text: str) -> str:
        # adb input text only works reliably for ASCII. Shell-escape special chars.
        result = []
        for ch in text:
            if ch == " ":
                result.append("%s")
            elif ch in ("\n", "\t"):
                result.append(" ")
            elif ord(ch) > 127:
                # Non-ASCII (CJK etc.) cannot be reliably sent via `adb input text`
                # on modern Android. Caller should use ADB Keyboard broadcast instead.
                result.append(ch)
            elif ch in ("\\", '"', "'", "&", "|", ";", "<", ">", "(", ")", "$", "`"):
                result.append(f"\\{ch}")
            else:
                result.append(ch)
        return "".join(result)

    def _wait_for_ime(self, ime_id: str, *, timeout_seconds: float = 1.6) -> bool:
        deadline = time.time() + max(0.2, timeout_seconds)
        while time.time() < deadline:
            if self._current_ime() == ime_id:
                return True
            time.sleep(0.08)
        return self._current_ime() == ime_id

    def read_state(
        self,
        *,
        package_name: str,
        profile_id: str | None = None,
        profile_name: str | None = None,
        language_hint: str = "zh",
    ) -> UIState:
        if not self.is_package_foreground(package_name):
            self.launch_package(package_name)
            time.sleep(0.6)
        image_bytes = self.capture_screenshot_png()

        if self.vision_client is not None and self.vision_client.is_ready():
            controller = AutoGLMController(client=self.vision_client)
            return controller.parse_screenshot(
                image_bytes=image_bytes,
                language_hint=language_hint,
                contact_id=profile_id,
                contact_name=profile_name,
            )

        return UIState(
            platform="android_adb",
            contact_id=profile_id,
            contact_name=profile_name,
            visible_messages=[],
            raw_text="",
            latest_message=None,
            latest_speaker=None,
        )

    def clear_input(self) -> None:
        """Best-effort clear of the focused input box (CTRL_A + DEL)."""
        self._tap_probable_input()
        time.sleep(0.25)
        self._run(["shell", "input", "keyevent", "KEYCODE_CTRL_A"], check=False)
        time.sleep(0.1)
        self._run(["shell", "input", "keyevent", "KEYCODE_DEL"], check=False)
        time.sleep(0.1)

    def _read_edittext_content(self, *, retries: int = 2, delay_seconds: float = 0.08) -> str | None:
        """Read text currently in the focused/first EditText via uiautomator dump."""
        loops = max(1, retries)
        for idx in range(loops):
            xml_text = self._dump_ui_xml()
            if xml_text:
                try:
                    root = ET.fromstring(xml_text)
                except ET.ParseError:
                    root = None
                if root is not None:
                    for node in root.iter("node"):
                        klass = (node.attrib.get("class") or "").lower()
                        if "edittext" in klass:
                            return node.attrib.get("text") or ""
            if idx < loops - 1:
                time.sleep(max(0.02, delay_seconds))
        return None

    def _broadcast_adb_keyboard(self, action: str, *, msg: str | None = None) -> tuple[bool, str]:
        args = ["shell", "am", "broadcast", "-a", action]
        if msg is not None:
            args.extend(["--es", "msg", msg])
        proc = self._run(args, check=False)
        out = self._decode(proc)
        ok = proc.returncode == 0 and "broadcast completed" in out.lower()
        return ok, out

    def _clear_input_for_fill(self) -> None:
        # Soul occasionally ignores a single CTRL_A+DEL; do two passes.
        for _ in range(2):
            self._run(["shell", "input", "keyevent", "KEYCODE_CTRL_A"], check=False)
            time.sleep(0.08)
            self._run(["shell", "input", "keyevent", "KEYCODE_DEL"], check=False)
            time.sleep(0.08)
        if self._current_ime() == self.adbk_ime_id:
            self._broadcast_adb_keyboard("ADB_CLEAR_TEXT")
            time.sleep(0.1)

    def _verify_payload_written(self, payload: str, *, timeout_seconds: float = 1.2) -> tuple[bool, str | None]:
        if not payload:
            return False, None
        token = payload if len(payload) <= 4 else payload[:10]
        deadline = time.time() + max(0.2, timeout_seconds)
        last_actual: str | None = None
        while time.time() < deadline:
            actual = self._read_edittext_content(retries=2, delay_seconds=0.06)
            if actual is not None:
                last_actual = actual
                # Require payload to be at the start to avoid stale-prefix concat.
                if actual.startswith(token):
                    return True, actual
            time.sleep(0.1)
        return False, last_actual

    def _restore_ime(self, restore_ime_to: str | None) -> None:
        target = (
            restore_ime_to
            if restore_ime_to
            else self._last_user_ime
            if self._last_user_ime
            else self._find_user_ime()
        )
        if target and target != self.adbk_ime_id:
            self._run(["shell", "ime", "set", target], check=False)
            time.sleep(0.12)

    def fill_input(self, text: str) -> bool:
        payload = text.strip()
        if not payload:
            return False
        # Step 1: tap and focus EditText with CURRENT (user's) IME.
        self._tap_probable_input()
        time.sleep(0.25)
        errors: list[str] = []
        prev_ime = self._current_ime()
        if prev_ime is not None and prev_ime != self.adbk_ime_id:
            self._last_user_ime = prev_ime
        restore_ime_to: str | None = None
        if self.use_adb_keyboard:
            # Requires ADB Keyboard app installed. Enable first to survive `ime reset`.
            self._run(["shell", "ime", "enable", self.adbk_ime_id], check=False)
            ime_proc = self._run(["shell", "ime", "set", self.adbk_ime_id], check=False)
            ime_out = self._decode(ime_proc)
            ime_ok = (
                ime_proc.returncode == 0
                and "unknown id" not in ime_out.lower()
                and "not found" not in ime_out.lower()
                and self._wait_for_ime(self.adbk_ime_id)
            )
            if ime_ok:
                if prev_ime and prev_ime != self.adbk_ime_id:
                    restore_ime_to = prev_ime
                payload_b64 = base64.b64encode(payload.encode("utf-8")).decode("ascii")
                strategies: list[tuple[str, str]] = [
                    ("ADB_INPUT_B64", payload_b64),
                    ("ADB_INPUT_TEXT", payload),
                ]
                for action, msg in strategies:
                    for _ in range(2):
                        # Re-tap to restore EditText focus after IME switch.
                        self._tap_probable_input()
                        time.sleep(0.18)
                        self._clear_input_for_fill()
                        ok, out = self._broadcast_adb_keyboard(action, msg=msg)
                        if not ok:
                            errors.append(f"{action.lower()}_broadcast_failed: {out.strip()[:180]}")
                            continue
                        verified, actual = self._verify_payload_written(payload)
                        if verified:
                            self._restore_ime(restore_ime_to)
                            return True
                        if actual is None:
                            errors.append("no_edittext_found")
                        else:
                            errors.append(f"adb_keyboard_text_not_verified: edittext={actual!r:.60}")
            else:
                errors.append(f"adb_keyboard_ime_set_failed: {ime_out.strip()[:180]}")

        # Last-resort fallback for environments without ADB Keyboard reliability.
        self._tap_probable_input()
        time.sleep(0.16)
        self._clear_input_for_fill()
        escaped = self._escape_for_adb_input(payload)
        proc = self._run(["shell", "input", "text", escaped], check=False)
        self._restore_ime(restore_ime_to)
        out = self._decode(proc).strip()[:200]
        if "NullPointerException" in out or "null array" in out:
            errors.append("no_edittext_found")
            raise RuntimeError("; ".join(errors))
        if proc.returncode == 0:
            verified, actual = self._verify_payload_written(payload, timeout_seconds=0.8)
            if verified:
                return True
            if actual is None:
                errors.append("no_edittext_found")
            else:
                errors.append(f"adb_input_text_not_verified: edittext={actual!r:.60}")
            raise RuntimeError("; ".join(errors))
        errors.append(f"adb_input_text_failed: {out}")
        raise RuntimeError("; ".join(errors) if errors else "failed to fill input text")

    def send(self) -> None:
        self._tap_probable_input()
        # Primary path: tap explicit "发送/Send" button from UI tree.
        if self._tap_send_from_ui_dump():
            return
        # If UI tree is available but chat input is not visible, fail fast to avoid false success.
        xml_text = self._dump_ui_xml()
        if xml_text and not self._has_probable_chat_input(xml_text):
            raise RuntimeError("chat_input_not_detected")
        # Secondary path: IME send action for apps binding IME_ACTION_SEND.
        if self.use_adb_keyboard:
            self._run(["shell", "am", "broadcast", "-a", "ADB_ACTION_SEND"], check=False)
        # Fallback: enter key.
        proc = self._run(["shell", "input", "keyevent", "66"], check=False)
        # Final fallback: bottom-right tap for custom send icon buttons.
        size = self._screen_size()
        if size is not None:
            w, h = size
            x = max(1, int(w * 0.95))
            y = max(1, int(h * 0.93))
            self._run(["shell", "input", "tap", str(x), str(y)], check=False)
        if proc.returncode != 0:
            raise RuntimeError(self._decode(proc).strip()[:200] or "send keyevent failed")
