"""The model decides what to run. The app no longer filters its calls with a verb list.

The gate dropped every tool call unless the sentence carried a verb from a fixed list, so «عايز فيديو
عن كذا» came back as words and the chat promised work that never started. It is gone: whatever the
model asks to run, runs. A sentence that produces nothing now says so on screen.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

GATE_OLD = """            // Conversation is the default, and that is decided here and not only in the prompt: a
            // line that names no kind of work and no order is talk, so the agent calls the model
            // asked for are dropped and only words come back.
            final boolean explicitOrder = !OrderClassifier.CHAT.equals(hint) && namesAction(order);
            ChatAgent.Turn cleaned = turn;
            if (cleaned != null && !explicitOrder && !cleaned.getCalls().isEmpty()) {
                android.util.Log.i("WorldNewsEditor", "agent turn: " + cleaned.getCalls().size()
                        + " calls ignored - this is conversation, not an order");
                cleaned = new ChatAgent.Turn(cleaned.getText(), java.util.Collections.emptyList());
            }"""
GATE_NEW = """            // Whatever the model asked to run, runs. The gate that dropped its calls unless the
            // sentence carried a verb from a fixed list turned «عايز فيديو عن كذا» into words with
            // nothing behind them, and a chat that promises work is worse than one that asks.
            final boolean explicitOrder = !OrderClassifier.CHAT.equals(hint) || namesAction(order);
            ChatAgent.Turn cleaned = turn;
            if (cleaned != null && !cleaned.getCalls().isEmpty()) {
                android.util.Log.i("WorldNewsEditor", "agent turn: " + cleaned.getCalls().size()
                        + " calls kept (hint=" + hint + ")");
            }"""

SILENT_OLD = """                    android.util.Log.i("WorldNewsEditor",
                            "agent turn: words only, nothing runs (hint=" + hint + ")");
                    return;"""
SILENT_NEW = """                    android.util.Log.i("WorldNewsEditor",
                            "agent turn: words only, nothing runs (hint=" + hint + ")");
                    if (explicitOrder) {
                        // He asked for work and nothing ran: say it rather than leave him waiting.
                        chatAppend("مقدرتش أبدأ التنفيذ: الرد جه كلام من غير أداة. جرّب تقولها بصيغة "
                                + "أوضح زي «اعمل فيديو عن …».");
                    }
                    return;"""


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "calls kept (hint=" in text:
        print("already patched")
        return 0
    for old, new, label in ((GATE_OLD, GATE_NEW, "gate"), (SILENT_OLD, SILENT_NEW, "silent branch")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: the model's calls always run, and a dead order says so")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
