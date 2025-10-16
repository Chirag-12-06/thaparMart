# 🧪 Testing Image Moderation System

## ⚡ Quick Test Instructions

### Step 1: Log in to thaparMART
1. Go to http://localhost:3000
2. Click "Login / Register"
3. Complete authentication
4. Pay ₹5 upload fee (Razorpay test mode)

### Step 2: Try Uploading Images

#### Test A: Normal Product Image ✅
**What to upload**: Laptop, book, clothes, phone (normal product photos)

**Expected result**:
- ✅ Upload succeeds
- Image compressed and uploaded to S3
- Product created successfully

**Backend log should show**:
```
🔍 Detections found: []
✅ Image content verified as safe
```

---

#### Test B: Inappropriate Image ❌
**What to upload**: Any image with nudity, explicit content, or inappropriate exposure

**Expected result**:
- ❌ Upload BLOCKED
- Error message: "Image seems to contain explicit/inappropriate content..."
- Image NOT uploaded to S3

**Backend log should show**:
```
🔍 Detections found: [{'class': 'EXPOSED_BREAST_F', 'score': 0.87, ...}]
🚫 BLOCKED - Critical inappropriate content: EXPOSED_BREAST_F (confidence: 87%)
```

---

#### Test C: Borderline/Suggestive Image ⚠️
**What to upload**: Swimwear photos, artistic nudes, medical images

**Expected result**:
- May be blocked if confidence > 15% for critical body parts
- System is tuned to be STRICT (better safe than sorry)

---

## 📊 How to Monitor Real-Time

### Watch Backend Logs:
```bash
tail -f /var/log/supervisor/backend.out.log
```

### Look for These Messages:

**When image is safe**:
```
🔍 Detections found: []
✅ Image content verified as safe (checked 0 detections + NSFW classifier)
```

**When image is blocked**:
```
🔍 Detections found: [{'class': 'EXPOSED_GENITALIA_M', 'score': 0.92}]
🚫 BLOCKED - Critical inappropriate content: EXPOSED_GENITALIA_M (confidence: 92%)
```

**When multiple body parts detected**:
```
🚫 BLOCKED - Multiple body parts detected (7 parts)
```

**When NSFW classifier blocks**:
```
🔍 NSFW Classifier results: [{'label': 'nsfw', 'score': 0.89}]
🚫 BLOCKED by NSFW classifier: nsfw (89%)
```

---

## 🔍 Detection Thresholds

Current settings (STRICT mode):

| Content Type | Confidence Needed | Action |
|--------------|-------------------|--------|
| Exposed genitalia (M/F) | ≥15% | BLOCK |
| Exposed breasts | ≥15% | BLOCK |
| Exposed anus | ≥15% | BLOCK |
| Exposed buttocks | ≥20% | BLOCK |
| Covered sensitive areas | ≥50% | BLOCK |
| NSFW classification | ≥40% | BLOCK |
| Multiple body parts (5+) | ≥30% each | BLOCK |

---

## 🐛 Troubleshooting

### Problem: Legitimate images are being blocked

**Solution 1**: Check the log to see which label triggered
```bash
tail -50 /var/log/supervisor/backend.out.log | grep "BLOCKED"
```

**Solution 2**: Adjust threshold for that specific label in `/app/backend/server.py`:
```python
# Find this section:
critical_labels = {
    'EXPOSED_BREAST_F': 0.15,  # Increase to 0.25 if too strict
    # ...
}
```

### Problem: Inappropriate images are NOT being blocked

**Check**:
1. Is backend running? `sudo supervisorctl status backend`
2. Check logs: `tail -100 /var/log/supervisor/backend.err.log`
3. Verify detection ran: Look for "🔍 Detections found:" in logs

**If still not working**:
- Try restarting: `sudo supervisorctl restart backend`
- Check if NudeNet model downloaded: Should happen on first detection
- Verify transformers model loaded: Check for NSFW classifier messages

### Problem: System is too slow

**Cause**: Models loading for first time
**Solution**: First image takes 3-5 seconds (normal), subsequent images are fast

---

## 📈 Performance Expectations

### First Upload (Model Loading):
- **Time**: 3-5 seconds
- **Memory**: ~800MB
- **CPU**: Brief spike to 100%

### Subsequent Uploads:
- **Time**: 300-800ms per image
- **Memory**: Stable at ~800MB
- **CPU**: 20-40% during processing

---

## 🎯 What This System DOES Protect Against:

✅ Nudity (all forms)
✅ Explicit content
✅ Sexual imagery
✅ Inappropriate exposure
✅ NSFW content
✅ Images focused on body parts rather than products

## ⚠️ What This System DOES NOT Fully Protect Against:

❌ Pure drug images (pills, powder) without people
❌ Alcohol bottles (unless inappropriate context)
❌ Weapons (unless in inappropriate scenes)
❌ Text-based inappropriate content
❌ Subtle suggestive poses (below 15% threshold)

---

## 💡 Recommended Testing Sequence:

1. **Start simple**: Upload 1-2 normal product images
   - Verify they upload successfully
   - Check logs show "✅ Image content verified as safe"

2. **Test detection**: Try uploading inappropriate image
   - Should be blocked with error message
   - Check logs show "🚫 BLOCKED" message

3. **Verify logs**: Monitor backend logs during uploads
   - Ensures system is actively checking
   - Helps identify any issues

4. **Test multiple**: Upload 3-4 images in one product
   - All should pass/fail moderation individually
   - Each image logged separately

---

## 📞 Support

If images that should be blocked are getting through:

1. Share the backend log output (with sensitive info removed)
2. Describe what type of content was allowed
3. We can adjust thresholds or add additional detection

If legitimate images are being blocked:

1. Note which detection label triggered (from logs)
2. We can fine-tune that specific threshold
3. May need to adjust for your specific use case

---

## ✅ Expected System Behavior

### Normal Operation:
- Safe images: Upload in < 1 second
- Unsafe images: Blocked immediately with clear error
- All events logged for security audit
- No false positives on typical product images

### System is Working Correctly When:
- You see detection messages in logs
- Inappropriate images are blocked
- Normal product images upload fine
- Error messages are clear and helpful

---

**The system is NOW ACTIVE with enhanced dual-model detection!**

Please test with both safe and inappropriate images to verify it's working as expected.
