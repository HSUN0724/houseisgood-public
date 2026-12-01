# User-provided foliage

Source: `C:\Users\noddy\Downloads\植物.png`.

Project copy: `public/decor/user-leaf-corner.png`.

SHA-256 of both original and project copy:
`71026F558343B84E707640D72FBBC6D36A6BEB9885196B444420C36E09D04844`

The original PNG is copied without pixel changes or image generation. CSS mirrors the same file for the right corner. A display-only SVG color matrix turns near-white paper transparent, preserving leaf colors across both themes. The alpha formula is `clamp(8 × (0.94 − luminance), 0, 1)` in sRGB. `PageFoliage` places it above the footer and reveals it only after scrolling to the page bottom. Auth pages are excluded.
