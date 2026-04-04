from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from social_assistant.adapters.android_watcher import AndroidWatcher


class AndroidWatcherSendTapTest(unittest.TestCase):
    def test_find_send_tap_point_prefers_send_text(self) -> None:
        xml = """
        <hierarchy rotation="0">
          <node index="0" text="" resource-id="" class="android.widget.FrameLayout" package="com.project.yueyueproject" clickable="false" bounds="[0,0][1080,2400]">
            <node index="1" text="发送" resource-id="com.project.yueyueproject:id/send_btn" class="android.widget.TextView" clickable="true" bounds="[911,2090][1052,2203]" />
            <node index="2" text="更多" resource-id="com.project.yueyueproject:id/more_btn" class="android.widget.ImageButton" clickable="true" bounds="[850,2090][900,2203]" />
          </node>
        </hierarchy>
        """.strip()
        watcher = AndroidWatcher()
        point = watcher._find_send_tap_point(xml)
        self.assertEqual(point, ((911 + 1052) // 2, (2090 + 2203) // 2))

    def test_find_send_tap_point_returns_none_without_keyword(self) -> None:
        xml = """
        <hierarchy rotation="0">
          <node index="0" text="" resource-id="" class="android.widget.FrameLayout" clickable="false" bounds="[0,0][1080,2400]">
            <node index="1" text="更多" resource-id="com.example:id/more" class="android.widget.ImageButton" clickable="true" bounds="[900,2000][1000,2100]" />
          </node>
        </hierarchy>
        """.strip()
        watcher = AndroidWatcher()
        self.assertIsNone(watcher._find_send_tap_point(xml))

    def test_detects_systemui_root_package(self) -> None:
        xml = """
        <hierarchy rotation="0">
          <node index="0" text="" resource-id="com.android.systemui:id/legacy_window_root" class="android.widget.FrameLayout" package="com.android.systemui" clickable="false" bounds="[0,0][1080,2400]"/>
        </hierarchy>
        """.strip()
        self.assertEqual(AndroidWatcher._ui_root_package(xml), "com.android.systemui")

    def test_has_probable_chat_input_with_edittext(self) -> None:
        xml = """
        <hierarchy rotation="0">
          <node index="0" text="" resource-id="" class="android.widget.FrameLayout" package="com.project.yueyueproject" clickable="false" bounds="[0,0][1080,2400]">
            <node index="1" text="" resource-id="com.project.yueyueproject:id/input_et" class="android.widget.EditText" enabled="true" focusable="true" clickable="true" bounds="[80,2060][900,2200]" />
          </node>
        </hierarchy>
        """.strip()
        self.assertTrue(AndroidWatcher._has_probable_chat_input(xml))


if __name__ == "__main__":
    unittest.main()
