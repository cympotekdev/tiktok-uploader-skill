#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["websocket-client>=1.6.0"]
# ///
"""
TikTok Video Uploader via Chrome CDP

Uploads a video to TikTok Studio through a Chrome browser with remote debugging enabled.
Requires an active TikTok login session in the Chrome instance.

Usage:
    uv run upload.py --video /path/to/video.mp4 --description "caption text #hashtags"
    uv run upload.py --video /path/to/video.mp4 --description-file desc.txt
    uv run upload.py --video /path/to/video.mp4  # uses default description

Options:
    --video         Path to video file (required)
    --description   Description text with hashtags (optional)
    --description-file  Read description from file (optional)
    --cdp-port      Chrome CDP port (default: 9222)
    --publish       Auto-publish after upload (default: prompt)
    --dry-run       Upload and fill description but don't publish
"""

import argparse
import json
import os
import sys
import time
import urllib.request

try:
    import websocket
except ImportError:
    print("ERROR: websocket-client not installed. Run: pip install websocket-client")
    sys.exit(1)


def get_tiktok_tab(cdp_port: int) -> str | None:
    """Find the TikTok Studio tab's WebSocket URL."""
    try:
        tabs = json.loads(
            urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list").read()
        )
        for t in tabs:
            if "tiktokstudio" in t.get("url", ""):
                return t["webSocketDebuggerUrl"]
    except Exception as e:
        print(f"ERROR: Cannot connect to Chrome CDP on port {cdp_port}: {e}")
    return None


def cdp_eval(ws, expression: str, timeout: int = 30) -> str | None:
    """Evaluate JS expression via CDP and return result value."""
    msg_id = int(time.time() * 1000) % 100000
    ws.send(
        json.dumps(
            {
                "id": msg_id,
                "method": "Runtime.evaluate",
                "params": {"expression": expression},
            }
        )
    )
    # Read frames until we get our response
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = json.loads(ws.recv())
            if r.get("id") == msg_id:
                return r.get("result", {}).get("result", {}).get("value")
        except websocket.WebSocketTimeoutException:
            continue
    return None


def upload_video(ws, video_path: str) -> bool:
    """Upload video file via DOM.setFileInputFiles."""
    msg_id = 1001
    # Get document
    ws.send(json.dumps({"id": msg_id, "method": "DOM.getDocument", "params": {"depth": -1}}))
    doc = None
    for _ in range(10):
        r = json.loads(ws.recv())
        if r.get("id") == msg_id:
            doc = r
            break

    if not doc:
        print("ERROR: Could not get DOM document")
        return False

    root_node = doc["result"]["root"]["nodeId"]

    # Find file input
    msg_id = 1002
    ws.send(
        json.dumps(
            {
                "id": msg_id,
                "method": "DOM.querySelector",
                "params": {
                    "nodeId": root_node,
                    "selector": 'input[type="file"][accept="video/*"]',
                },
            }
        )
    )
    node_result = None
    for _ in range(10):
        r = json.loads(ws.recv())
        if r.get("id") == msg_id:
            node_result = r
            break

    if not node_result or not node_result.get("result", {}).get("nodeId"):
        print("ERROR: File input not found. Is the upload page loaded?")
        return False

    node_id = node_result["result"]["nodeId"]
    print(f"  File input found (nodeId: {node_id})")

    # Set file
    msg_id = 1003
    ws.send(
        json.dumps(
            {
                "id": msg_id,
                "method": "DOM.setFileInputFiles",
                "params": {"nodeId": node_id, "files": [video_path]},
            }
        )
    )

    # Read response (may get DOM events first)
    for _ in range(10):
        try:
            r = json.loads(ws.recv())
            if r.get("id") == msg_id:
                if "error" in r:
                    print(f"ERROR: {r['error']}")
                    return False
                break
        except:
            break

    print("  Video file injected successfully")
    return True


def fill_description(ws, description: str) -> bool:
    """Fill the description/caption field."""
    js = (
        "(() => {"
        '  const ed = document.querySelectorAll(\'[contenteditable="true"]\')[0];'
        '  if (!ed) return "no editor";'
        "  ed.focus();"
        '  document.execCommand("selectAll");'
        '  document.execCommand("delete");'
        '  document.execCommand("insertText", false, '
        + json.dumps(description)
        + ");"
        '  ed.dispatchEvent(new Event("input", {bubbles: true}));'
        '  return "ok:" + ed.textContent.substring(0, 40);'
        "})()"
    )
    result = cdp_eval(ws, js)
    if result and result.startswith("ok"):
        print(f"  Description filled: {result}")
        return True
    else:
        print(f"  WARNING: Description fill result: {result}")
        return False


def dismiss_modals(ws) -> None:
    """Dismiss any TikTok modals (e.g., new features announcement)."""
    js = """(() => {
        const btns = document.querySelectorAll('button');
        const dismissed = [];
        for (const b of btns) {
            const t = b.textContent.trim();
            if (t === '知道了' || t === 'Got it') {
                b.click();
                dismissed.push(t);
            }
        }
        return dismissed.length > 0 ? 'dismissed: ' + dismissed.join(', ') : 'no modals';
    })()"""
    result = cdp_eval(ws, js)
    if result and result != "no modals":
        print(f"  {result}")


def click_publish(ws) -> bool:
    """Click the publish button."""
    js = """(() => {
        const btns = document.querySelectorAll('button');
        for (const b of btns) {
            const t = b.textContent.trim();
            if ((t === '發佈' || t === 'Post' || t === 'Publish') && !b.disabled) {
                b.click();
                return 'published: ' + t;
            }
        }
        return 'publish button not found or disabled';
    })()"""
    result = cdp_eval(ws, js)
    if result and "published" in result:
        print(f"  ✅ {result}")
        return True
    else:
        print(f"  ❌ {result}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Upload video to TikTok via CDP")
    parser.add_argument("--video", required=True, help="Path to video file")
    parser.add_argument("--description", default=None, help="Description text with hashtags")
    parser.add_argument("--description-file", default=None, help="Read description from file")
    parser.add_argument("--cdp-port", type=int, default=9222, help="Chrome CDP port")
    parser.add_argument("--publish", action="store_true", help="Auto-publish")
    parser.add_argument("--dry-run", action="store_true", help="Don't actually publish")
    args = parser.parse_args()

    # Validate video file
    video_path = os.path.abspath(args.video)
    if not os.path.exists(video_path):
        print(f"ERROR: Video file not found: {video_path}")
        sys.exit(1)

    size_mb = os.path.getsize(video_path) / (1024 * 1024)
    print(f"📹 Video: {video_path} ({size_mb:.1f} MB)")

    # Get description
    description = args.description
    if args.description_file:
        with open(args.description_file, "r", encoding="utf-8") as f:
            description = f.read().strip()
    if not description:
        description = os.path.splitext(os.path.basename(video_path))[0]
        print(f"  ⚠️ No description provided, using filename: {description}")

    print(f"📝 Description: {description[:80]}...")

    # Check for TikTok Studio tab
    print(f"\n🔍 Looking for TikTok Studio tab (CDP port {args.cdp_port})...")
    ws_url = get_tiktok_tab(args.cdp_port)

    if not ws_url:
        print("  TikTok Studio tab not found. Opening upload page...")
        os.system(
            f"agent-browser navigate "
            f"'https://www.tiktok.com/tiktokstudio/upload?from=webapp&lang=zh-Hant-TW'"
        )
        print("  Waiting 15s for page load...")
        time.sleep(15)
        ws_url = get_tiktok_tab(args.cdp_port)
        if not ws_url:
            print("ERROR: Could not find TikTok Studio tab after navigation")
            sys.exit(1)

    print(f"  ✅ Found TikTok Studio tab")

    # Connect WebSocket
    ws = websocket.create_connection(ws_url, timeout=30)

    # Step 1: Upload
    print("\n📤 Step 1: Uploading video...")
    if not upload_video(ws, video_path):
        ws.close()
        sys.exit(1)

    # Step 2: Wait for upload processing
    print("\n⏳ Step 2: Waiting for upload to process...")
    time.sleep(8)

    # Step 3: Dismiss modals
    print("\n🔲 Step 3: Dismissing modals...")
    dismiss_modals(ws)

    # Step 4: Fill description
    print("\n📝 Step 4: Filling description + hashtags...")
    # Retry a few times in case editor isn't ready
    for attempt in range(3):
        if fill_description(ws, description):
            break
        print(f"  Retrying in 3s... (attempt {attempt + 1}/3)")
        time.sleep(3)

    # Step 5: Publish
    if args.dry_run:
        print("\n🏁 Dry run complete. Video uploaded and description filled. NOT publishing.")
    elif args.publish:
        print("\n🚀 Step 5: Publishing...")
        time.sleep(2)
        click_publish(ws)
    else:
        print("\n⏸️ Video ready. Use --publish to auto-publish, or publish manually.")

    ws.close()
    print("\n✅ Done!")


if __name__ == "__main__":
    main()
