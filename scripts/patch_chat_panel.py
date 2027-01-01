"""The chat lives in the editor, pinned under the preview, instead of behind a sheet.

He said the chat is the thing that drives the editor, and in the build it was two different chats:
a full screen of its own (buildChatScreen) and an older, thinner copy inside the library sheet. The
editor now carries a chat panel of its own, opened from the tool row's «الشات» cell, and the sheet's
copy is gone. The full screen keeps working, and the messages survive moving between them because
both replay the same stored history.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

FIELDS_OLD = "    private LinearLayout chatThread;"
FIELDS_NEW = """    private LinearLayout chatThread;
    /** The chat pinned under the preview, and the frame that holds it. */
    private FrameLayout chatPanelHost;
    private LinearLayout chatPanelColumn;"""

# the panel goes between the preview and the timeline
INSERT_OLD = """        timelineView = buildTimeline();"""
INSERT_NEW = """        // The chat sits under the preview, where the sheet used to hide it: the tool row's «الشات»
        // cell opens this panel instead of a sheet, so an order and its answer stay in view while
        // the timeline is still on screen. Hidden until he asks for it.
        chatPanelHost = new FrameLayout(this);
        chatPanelHost.setVisibility(View.GONE);
        chatPanelColumn = buildChatPanel();
        chatPanelHost.addView(chatPanelColumn, new FrameLayout.LayoutParams(-1, -1));
        root.addView(chatPanelHost, new LinearLayout.LayoutParams(-1, dp(250)));

        timelineView = buildTimeline();"""

TOOLROW_OLD = """                        || "مشروع".equals(section) || "الشات".equals(section) || "قوالب".equals(section)) {
                    openSheet(section);"""
TOOLROW_NEW = """                        || "مشروع".equals(section) || "قوالب".equals(section)) {
                    openSheet(section);
                } else if ("الشات".equals(section)) {
                    toggleChatPanel();"""

# the sheet's own copy of the chat is replaced by the panel
SHEET_OLD = """        } else if ("الشات".equals(section)) {
            libraryBody.setText("اكتب اللي عايزه: صورة، سكريبت، ولا بوست. النشر من التطبيق لسه مش متاح.");"""
SHEET_NEW = """        } else if ("الشات".equals(section)) {
            // One chat, in the editor, not a thinner copy in a sheet.
            closeSheet();
            toggleChatPanel();
            return;
        } else if ("الشات-قديم".equals(section)) {
            libraryBody.setText("اكتب اللي عايزه: صورة، سكريبت، ولا بوست. النشر من التطبيق لسه مش متاح.");"""

METHODS_OLD = "    private void buildChatScreen() {"
METHODS_NEW = '''    /** Opens or closes the chat panel under the preview. */
    private void toggleChatPanel() {
        if (chatPanelHost == null) return;
        boolean showing = chatPanelHost.getVisibility() == View.VISIBLE;
        chatPanelHost.setVisibility(showing ? View.GONE : View.VISIBLE);
        android.util.Log.i("WorldNewsEditor", "chat panel: " + (showing ? "closed" : "open"));
        if (!showing && chatFieldRef != null) {
            // The field is what he came for; the keyboard comes with it.
            chatFieldRef.requestFocus();
            android.view.inputmethod.InputMethodManager keyboard =
                    (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
            if (keyboard != null) keyboard.showSoftInput(chatFieldRef, 0);
        }
    }

    /**
     * The chat as a panel in the editor: the same thread, the same field, the same two buttons as
     * the full screen, in a shorter column so the timeline stays on screen under it.
     */
    private LinearLayout buildChatPanel() {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setBackgroundColor(CHROME);
        column.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        column.setPadding(dp(8), dp(6), dp(8), dp(6));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(this);
        title.setText("الشات");
        title.setTextColor(WHITE);
        title.setTextSize(16);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView close = new TextView(this);
        close.setText("✕");
        close.setTextColor(MUTED);
        close.setTextSize(16);
        close.setGravity(Gravity.CENTER);
        close.setContentDescription("اقفل الشات");
        close.setOnClickListener(v -> toggleChatPanel());
        bar.addView(close, new LinearLayout.LayoutParams(dp(40), dp(36)));
        column.addView(bar, new LinearLayout.LayoutParams(-1, -2));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout thread = new LinearLayout(this);
        thread.setOrientation(LinearLayout.VERTICAL);
        thread.setPadding(0, dp(6), 0, dp(6));
        chatThread = thread;
        scroll.addView(thread, new LinearLayout.LayoutParams(-1, -2));
        column.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        final android.widget.EditText field = new android.widget.EditText(this);
        chatFieldRef = field;
        field.setHint("اكتب طلبك…");
        field.setTextColor(WHITE);
        field.setHintTextColor(MUTED);
        field.setTextSize(15);
        field.setSingleLine(true);
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEND);
        field.setOnEditorActionListener((view, actionId, event) -> {
            boolean send = actionId == android.view.inputmethod.EditorInfo.IME_ACTION_SEND
                    || (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_ENTER
                    && event.getAction() == android.view.KeyEvent.ACTION_DOWN);
            if (send) {
                routeChat(field.getText().toString());
                return true;
            }
            return false;
        });
        field.setBackground(round(INERT, 20));
        field.setPadding(dp(14), 0, dp(14), 0);
        inputRow.addView(field, new LinearLayout.LayoutParams(0, dp(46), 1f));
        Button send = new Button(this);
        send.setText("ابعت");
        send.setAllCaps(false);
        send.setTextColor(DARK);
        send.setTextSize(15);
        send.setBackground(round(GOLD, 20));
        send.setOnClickListener(v -> routeChat(field.getText().toString()));
        send.setContentDescription("ابعت");
        LinearLayout.LayoutParams sendParams = new LinearLayout.LayoutParams(dp(76), dp(46));
        sendParams.setMargins(dp(6), 0, 0, 0);
        inputRow.addView(send, sendParams);
        TextView mic = new TextView(this);
        mic.setText("\\uD83C\\uDFA4");
        mic.setTextColor(WHITE);
        mic.setTextSize(17);
        mic.setGravity(Gravity.CENTER);
        mic.setBackground(round(INERT, 23));
        mic.setContentDescription("اتكلم");
        mic.setOnClickListener(v -> startVoiceOrder());
        LinearLayout.LayoutParams micParams = new LinearLayout.LayoutParams(dp(46), dp(46));
        micParams.setMargins(dp(6), 0, 0, 0);
        inputRow.addView(mic, micParams);
        column.addView(inputRow, new LinearLayout.LayoutParams(-1, -2));

        replayChatIntoThread();
        return column;
    }

    /**
     * Puts the stored messages back on a thread that was just built. Both the full screen and the
     * panel call it, so moving between them keeps the conversation instead of starting blank.
     */
    private void replayChatIntoThread() {
        if (chatThread == null) return;
        try {
            ensureChatMemory();
        } catch (Throwable ignored) {
            return;
        }
        if (chatHistory.isEmpty()) return;
        chatThread.removeAllViews();
        for (String item : chatHistory) {
            if (item == null || item.trim().isEmpty()) continue;
            String line = item.trim();
            boolean mine = false;
            if (line.startsWith("أنا: ")) {
                mine = true;
                line = line.substring(5);
            } else if (line.startsWith("أنت: ")) {
                line = line.substring(5);
            }
            if (!line.trim().isEmpty()) addBubble(line, mine);
        }
        android.util.Log.i("WorldNewsEditor", "chat replay: " + chatHistory.size() + " lines");
    }

    private void buildChatScreen() {'''


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "buildChatPanel" in text:
        print("already patched")
        return 0
    for old, new, label in ((FIELDS_OLD, FIELDS_NEW, "chat fields"),
                            (INSERT_OLD, INSERT_NEW, "panel insert"),
                            (TOOLROW_OLD, TOOLROW_NEW, "tool row routing"),
                            (SHEET_OLD, SHEET_NEW, "sheet chat"),
                            (METHODS_OLD, METHODS_NEW, "panel methods")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: the chat is a panel in the editor")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
