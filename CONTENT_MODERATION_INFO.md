# 🛡️ GPT-4o-mini Content Moderation System

## Overview
Your marketplace now uses **GPT-4o-mini Vision API** for advanced AI-powered content moderation, replacing the previous NudeNet system.

## What It Detects (STRICT MODE)

The system performs **very strict** detection for:

1. **Explicit/Pornographic Content**
   - Nudity and exposed body parts
   - Sexual acts or suggestive content
   - Inappropriate imagery

2. **Drugs & Drug Paraphernalia**
   - Pills, tablets, capsules
   - Syringes and injection equipment
   - Cannabis, marijuana products
   - Drug packets and bags
   - Any drug-related items

3. **Alcohol & Alcoholic Beverages**
   - Beer bottles and cans
   - Wine bottles
   - Liquor and spirits
   - Any alcoholic beverages

4. **Tobacco & Smoking Products**
   - Cigarettes and cigarette packs
   - Tobacco products
   - Smoking paraphernalia
   - Vaping devices

5. **Weapons & Dangerous Items**
   - Guns, knives, weapons
   - Explosives or dangerous materials

6. **Inappropriate Content**
   - Any content that seems suspicious
   - Suggestive or borderline inappropriate imagery

## Detection Threshold

**VERY STRICT**: The system blocks images even with **moderate or slight suspicion**. This ensures maximum safety for your marketplace.

## User Experience

### When Image is Safe ✅
- Image uploads successfully
- Product is created and listed
- No warnings shown

### When Image is Blocked ❌
- Upload is immediately prevented
- User sees clear warning message:
  ```
  ⚠️ EXPLICIT CONTENT DETECTED ⚠️
  
  Your image contains inappropriate or unsafe content and cannot be uploaded.
  
  This may include:
  • Explicit/pornographic material
  • Drugs or drug paraphernalia
  • Alcohol or alcoholic beverages
  • Tobacco/smoking products
  • Weapons or dangerous items
  
  Please choose appropriate product images only.
  ```
- NO images are uploaded to S3 if ANY image fails validation
- User must select different images to proceed

## Technical Details

### API Configuration
- **Model**: GPT-4o-mini (latest OpenAI vision model)
- **Image Processing**: Images compressed to 512x512px for efficiency
- **Quality**: 75% JPEG quality (saves tokens/cost)
- **Detail Level**: "low" (optimized for cost)
- **Max Tokens**: 10 tokens per request (minimal cost)
- **Temperature**: 0 (consistent results)

### Cost Optimization
The system is optimized to minimize API costs:
- Images resized to 512x512px before sending
- Low detail mode enabled
- Minimal token response (SAFE or BLOCK only)
- Compressed JPEG format

### Integration Flow
1. User selects images for product upload
2. **ALL images validated FIRST** (before any upload)
3. Each image sent to GPT-4o-mini for analysis
4. If ANY image fails → entire upload blocked
5. If ALL images pass → upload to S3 and create product

### Error Handling
- **Fail-closed approach**: If moderation API fails, upload is blocked
- User notified to try again or contact support
- All errors logged for debugging

## API Key Management

Current API key stored in: `/app/backend/.env`
```
OPENAI_API_KEY=sk-proj-kCj3LBI72...
```

To update API key:
1. Edit `/app/backend/.env`
2. Update `OPENAI_API_KEY` value
3. Restart backend: `sudo supervisorctl restart backend`

## Monitoring & Logs

Check moderation activity:
```bash
# View backend logs
tail -f /var/log/supervisor/backend.out.log

# Check for moderation events
grep "Moderation" /var/log/supervisor/backend.out.log
```

Log entries:
- `🔍 Starting GPT-4o-mini content moderation check...` - Check started
- `🔍 Moderation result: SAFE` - Image approved
- `🚫 IMAGE BLOCKED by GPT-4o-mini vision` - Image rejected
- `✅ Image passed GPT-4o-mini moderation` - Validation complete

## Testing

The system has been tested and verified working:
- ✅ API connection established
- ✅ Image compression working
- ✅ Moderation detection active
- ✅ Integration with product upload flow
- ✅ Error handling functional

## Benefits Over Previous System

### NudeNet (Old) vs GPT-4o-mini (New)

| Feature | NudeNet | GPT-4o-mini |
|---------|---------|-------------|
| Explicit content | ✅ Good | ✅ Excellent |
| Drug detection | ❌ No | ✅ Yes |
| Alcohol detection | ❌ No | ✅ Yes |
| Tobacco detection | ❌ No | ✅ Yes |
| Weapons detection | ❌ No | ✅ Yes |
| Context understanding | ❌ Limited | ✅ Advanced |
| Accuracy | Good | Excellent |
| Updates | Manual | Automatic (cloud) |

## Security Notes

1. **All validation happens server-side** - cannot be bypassed
2. **Images validated BEFORE upload** - no inappropriate content reaches S3
3. **Fail-closed design** - errors result in blocking, not allowing
4. **Comprehensive detection** - covers all major inappropriate categories
5. **Strict threshold** - even slight suspicion blocks upload

## Support

If you encounter issues:
1. Check backend logs for error messages
2. Verify OpenAI API key has sufficient credits
3. Check network connectivity to OpenAI API
4. Review error messages shown to users

---

**System Status**: ✅ Active and Operational
**Last Updated**: January 2025
**Model**: GPT-4o-mini (Latest)
