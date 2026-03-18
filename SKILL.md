---
name: tiktok-uploader
description: Upload videos to TikTok via TikTok Studio using Chrome CDP (Chrome DevTools Protocol). Use when you need to publish videos to TikTok programmatically through a logged-in Chrome browser session. Handles file upload, description/hashtag writing, privacy settings, and publishing. Requires Chrome with remote debugging (CDP) and an active TikTok login session.
---

## Prerequisites

- **Chrome with CDP** running on port 9222 (or configurable)
- **TikTok account logged in** within that Chrome instance
- **agent-browser** CLI connected to Chrome CDP
- **Python 3** with `websocket-client` package
- **Video file** ready to upload (MP4 recommended, max 30GB, up to 60 min)

### Chrome Setup (if not running)
```bash
nohup /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 '--remote-allow-origins=*' \
  --user-data-dir="$HOME/Library/Application Support/Google/Chrome-AI" \
  --no-first-run > /tmp/chrome-ai.log 2>&1 &
```

### Verify Chrome CDP
```bash
curl -s http://127.0.0.1:9222/json/version
```

### Connect agent-browser
```bash
agent-browser connect http://127.0.0.1:9222
```

## TikTok Key Concepts

### Description Field (說明) = Everything
- TikTok has **NO separate title field** — the "說明" (description) is the ONLY text area
- This is what viewers see as the caption/subtitle below the video
- **Hashtags go directly in the description** (e.g., `#Cymkube #客製化公仔`)
- Hashtags serve as both categorization AND search discovery
- Max 4000 characters
- Format: Hook text first → details → call-to-action → hashtags at the end

### Description Template
```
[Hook — 1-2 lines, attention-grabbing]

[Details — 2-4 lines, value proposition]

[CTA — link or action]

#hashtag1 #hashtag2 #hashtag3 ... (10-15 hashtags recommended)
```

### Example
```
用一張照片 做一個只屬於你的公仔

只要一張照片5天就能收到
送禮首選 獨一無二的心意
NT$799起 台灣製造
cymkube.com

#Cymkube #客製化公仔 #3D公仔 #客製化禮物 #生日禮物 #畢業禮物 #寵物公仔 #台灣製造 #BuildYourself
```

### Video Specs (TikTok Studio)
- **Max size**: 30 GB
- **Max duration**: 60 minutes
- **Format**: MP4 recommended (other common formats supported)
- **Resolution**: 1080p, 1440p, or 4K recommended
- **Aspect ratio**: 9:16 (portrait) for Shorts/Reels, 16:9 (landscape) for long-form
- **Audio**: MUST have audio track — TikTok videos without sound perform poorly

### Privacy Options
- `所有人` (Everyone) — public
- `朋友` (Friends) — friends only
- `僅自己` (Only me) — private/draft

### Publishing Options
- `現在` (Now) — publish immediately
- `排程` (Schedule) — schedule for later

## Upload Flow

### Step 1: Navigate to TikTok Studio Upload
```bash
agent-browser navigate 'https://www.tiktok.com/tiktokstudio/upload?from=webapp&lang=zh-Hant-TW'
```
Wait for page to load (may take 10-15 seconds). Verify with screenshot.

### Step 2: Upload Video File via CDP
Use the bundled script:
```bash
python3 skills/tiktok-uploader/scripts/upload.py \
  --video /path/to/video.mp4 \
  --cdp-port 9222
```

Or manually via CDP:
```python
# Find file input and inject video
ws.send({"method": "DOM.getDocument", "params": {"depth": -1}})
ws.send({"method": "DOM.querySelector", "params": {
    "nodeId": root_node_id,
    "selector": 'input[type="file"][accept="video/*"]'
}})
ws.send({"method": "DOM.setFileInputFiles", "params": {
    "nodeId": file_input_node_id,
    "files": ["/absolute/path/to/video.mp4"]
}})
```

### Step 3: Wait for Upload + Checks
- Wait ~5-10 seconds for upload to complete
- TikTok runs two automatic checks:
  1. **音樂版權檢查** (Music copyright) — ~30 seconds
  2. **內容檢查精簡版** (Content review) — ~10 minutes
- Take a screenshot to verify upload status

### Step 4: Fill Description + Hashtags
```python
# TikTok uses contenteditable div for the description
js = '''(() => {
    const ed = document.querySelectorAll('[contenteditable="true"]')[0];
    if (!ed) return 'no editor';
    ed.focus();
    document.execCommand('selectAll');
    document.execCommand('delete');
    document.execCommand('insertText', false, DESCRIPTION_TEXT);
    ed.dispatchEvent(new Event('input', {bubbles: true}));
    return 'ok';
})()'''
```

### Step 5: Dismiss Modals (if any)
TikTok sometimes shows modals like "已新增編輯功能" (New editing features). Click "知道了" (Got it):
```python
js = '''(() => {
    const btns = document.querySelectorAll('button');
    for (const b of btns) {
        if (b.textContent.trim() === '知道了') { b.click(); return 'dismissed'; }
    }
    return 'no modal';
})()'''
```

### Step 6: Publish
```python
js = '''(() => {
    const btns = document.querySelectorAll('button');
    for (const b of btns) {
        if (b.textContent.trim() === '發佈' && !b.disabled) {
            b.click(); return 'published';
        }
    }
    return 'publish button not found or disabled';
})()'''
```

### Step 7: Verify
Take screenshot to confirm:
- Video appears in 作品 (Posts) list
- Status: 內容審查中 (Content under review) is normal
- Privacy: 所有人 (Everyone) = public

## Troubleshooting

### TikTok Studio stuck on loading spinner
- Close tab and reopen after 30-60 seconds
- May be rate-limited from rapid operations
- Try: `agent-browser navigate 'about:blank'` → wait 5s → navigate back

### "no editor" when filling description
- Page may not have fully loaded the editor
- Wait longer after upload before attempting to fill
- Verify with screenshot that the description field is visible

### Video set to "僅自己" (private) after publish
- TikTok sometimes defaults to private during content review
- Usually auto-changes to public after review passes
- Can manually change via the 隱私權 dropdown in 作品 list

### Login session expired
- Need human to re-login (QR code scan recommended)
- Navigate to `https://www.tiktok.com/login` → click "使用 QR 碼" → scan with TikTok app

## Important Notes

1. **Always verify login first** before attempting upload
2. **Rate limiting**: Don't upload more than 2-3 videos in quick succession
3. **Content review**: All videos go through TikTok's content review (usually 10-30 min)
4. **Audio is critical**: TikTok videos without audio perform significantly worse
5. **Hashtag strategy**: Use 10-15 relevant hashtags mixing popular + niche
6. **Best posting times** (Taiwan): 12:00-14:00, 18:00-21:00, 20:00-22:00
