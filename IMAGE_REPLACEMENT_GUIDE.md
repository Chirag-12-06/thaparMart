# 📸 Image Replacement Guide for thaparMART

## 🎯 Quick Overview
All images on the frontend are centralized in **one single location** for easy replacement:
- **File Location**: `/app/frontend/src/App.js`
- **Object Name**: `IMAGE_CONFIG` (lines 21-97)

Simply replace any URL with your own image URL - that's it! 🎉

---

## 📍 Image Sections & Locations

### 1. 🎬 HERO SECTION - Background Carousel
**Location in code**: `IMAGE_CONFIG.heroCarousel` (4 images)
**Purpose**: Rotating background images on homepage hero section
**Format**: Large landscape images (1920px width recommended)

```javascript
heroCarousel: [
  'your-image-url-1',  // Image 1
  'your-image-url-2',  // Image 2
  'your-image-url-3',  // Image 3
  'your-image-url-4'   // Image 4
]
```

---

### 2. 🤝 TRUSTED BY THAPAR COMMUNITY
**Location in code**: `IMAGE_CONFIG.trustSection` (6 images)
**Purpose**: Trust section grid display (3 columns × 2 rows)
**Format**: Medium size images (500px width recommended)

```javascript
trustSection: [
  'your-image-url-1',  // Top Left
  'your-image-url-2',  // Top Center
  'your-image-url-3',  // Top Right
  'your-image-url-4',  // Bottom Left
  'your-image-url-5',  // Bottom Center
  'your-image-url-6'   // Bottom Right
]
```

**Layout Preview**:
```
┌─────────┬─────────┬─────────┐
│ Image 1 │ Image 2 │ Image 3 │
├─────────┼─────────┼─────────┤
│ Image 4 │ Image 5 │ Image 6 │
└─────────┴─────────┴─────────┘
```

---

### 3. 📋 HOW IT WORKS - Process Steps
**Location in code**: `IMAGE_CONFIG.processSteps` (4 images)
**Purpose**: Visual steps showing: Register → Pay ₹5 → Upload → Connect
**Format**: Medium size images (400px width recommended)

```javascript
processSteps: [
  'your-image-url-1',  // Step 1: Register
  'your-image-url-2',  // Step 2: Pay ₹5
  'your-image-url-3',  // Step 3: Upload
  'your-image-url-4'   // Step 4: Connect
]
```

---

### 4. 🎓 OUR VIBRANT COMMUNITY - Gallery Grid
**Location in code**: `IMAGE_CONFIG.galleryGrid` (30 images)
**Purpose**: Masonry gallery with mixed rectangular and square images
**Format**: Medium size images (600px width recommended)

**Special Layout Rules**:
- **LARGE images (2×2 grid)**: Positions 0, 5, 11, 17, 23
- **TALL images (1×2 grid)**: Positions 2, 8, 14, 20, 26
- **SQUARE images (1×1 grid)**: All other positions

```javascript
galleryGrid: [
  // Row 1
  'url',  // 0 - LARGE 2×2
  'url',  // 1 - Square
  'url',  // 2 - TALL 1×2
  'url',  // 3 - Square
  'url',  // 4 - Square
  'url',  // 5 - LARGE 2×2
  
  // Row 2
  'url',  // 6 - Square
  'url',  // 7 - Square
  'url',  // 8 - TALL 1×2
  'url',  // 9 - Square
  'url',  // 10 - Square
  'url',  // 11 - LARGE 2×2
  
  // ... continues for all 30 images
]
```

**Visual Layout**:
```
┌─────────┬───┬─────┬───┬───┬─────────┐
│         │   │  T  │   │   │         │
│ LARGE   │ □ │  A  │ □ │ □ │ LARGE   │
│  2×2    │   │  L  │   │   │  2×2    │
│         │   │  L  │   │   │         │
└─────────┴───┴─────┴───┴───┴─────────┘

(LARGE = bigger images, TALL = vertical rectangles, □ = squares)
```

---

## 🔧 How to Replace Images

### Step-by-Step Instructions:

1. **Open the file**: `/app/frontend/src/App.js`

2. **Find IMAGE_CONFIG object** (around line 21-97)

3. **Locate the section** you want to change (hero, trust, process, gallery)

4. **Replace the URL**:
   ```javascript
   // BEFORE
   'https://images.unsplash.com/photo-1234567890?w=600&q=80'
   
   // AFTER
   'https://your-website.com/your-image.jpg'
   ```

5. **Save the file** - Changes will auto-reload! ✨

---

## 💡 Pro Tips

✅ **Image Format**: JPG, PNG, WebP all work
✅ **Image Size**: Larger images = slower loading (optimize before upload)
✅ **URL Requirements**: Must be publicly accessible HTTPS URL
✅ **Aspect Ratio**: Try to match existing image dimensions for best results
✅ **Testing**: Check responsive design on mobile after replacing images

---

## 📊 Total Image Count

| Section | Count | Size per Image |
|---------|-------|----------------|
| Hero Carousel | 4 | ~1920×1080px |
| Trust Section | 6 | ~500×400px |
| Process Steps | 4 | ~400×300px |
| Gallery Grid | 30 | ~600×600px |
| **TOTAL** | **44** | - |

---

## 🚀 Quick Reference

**File**: `/app/frontend/src/App.js`  
**Lines**: 21-97  
**Object**: `IMAGE_CONFIG`

**One-line summary**: Replace any URL in IMAGE_CONFIG with your own image URL! 🎨

---

## ❓ Need Help?

If you're stuck or need assistance:
1. Check that your image URL is publicly accessible
2. Make sure the URL starts with `https://`
3. Verify the image loads in your browser first
4. Clear browser cache if changes don't appear

---

*Last Updated: January 2025*
*App Version: thaparMART v1.0*
