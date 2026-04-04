from __future__ import annotations

from dataclasses import dataclass
import subprocess

from social_assistant.adapters.autoglm_controller import AutoGLMController
from social_assistant.adapters.base import UIState
from social_assistant.core.llm import LLMClient


@dataclass(slots=True)
class AndroidWatcher:
    adb_path: str = "adb"
    use_adb_keyboard: bool = True
    adbk_ime_id: str = "com.android.adbkeyboard/.AdbIME"
    vision_client: LLMClient | None = None

    def _run(self, args: list[str], *, check: bool = True, timeout: float = 20.0) -> subprocess.CompletedProcess[bytes]:
        cmd = [self.adb_path, *args]
        return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)

    def launch_package(self, package_name: str) -> None:
        # Monkey launch is robust across most apps without activity name.
        self._run(["shell", "monkey", "-p", package_name, "-c", "android.intent.category.LAUNCHER", "1"], check=False)

    def capture_screenshot_png(self) -> bytes:
        # exec-out keeps png binary unchanged.
        proc = self._run(["exec-out", "screencap", "-p"], check=True)
        data = bytes(proc.stdout or b"")
        if not data:
            raise RuntimeError("adb screencap returned empty bytes")
        return data

    def read_state(
        self,
        *,
        package_name: str,
        profile_id: str | None = None,
        profile_name: str | None = None,
        language_hint: str = "zh",
    ) -> UIState:
        self.launch_package(package_name)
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

    def fill_input(self, text: str) -> None:
        payload = text.strip()
        if not payload:
            return
        if self.use_adb_keyboard:
            # Requires ADB Keyboard app installed and selected IME.
            self._run(["shell", "ime", "set", self.adbk_ime_id], check=False)
            self._run(["shell", "am", "broadcast", "-a", "ADB_INPUT_TEXT", "--es", "msg", payload], check=False)
            return
        # Fallback: keyevents not implemented for arbitrary text in MVP.
        raise RuntimeError("adb keyboard is disabled; cannot fill arbitrary text")

    def send(self) -> None:
        # Enter key as generic send action.
        self._run(["shell", "input", "keyevent", "66"], check=False)
