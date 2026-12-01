# Coca-Cola documentary video generator

This repository renders a narrated, documentary-style 16:9 video in GitHub Actions. The current episode is a long-form Hinglish history of Coca-Cola.

## What the render includes
- Hindi male narration using Microsoft Edge TTS voice `hi-IN-MadhurNeural`
- Wikimedia Commons still images where search results are available
- Gentle pan/zoom motion, 720p output, and no subtitles or on-screen captions
- An image attribution report alongside the MP4

The video is assembled from still images with motion effects. It is **not** a fully AI-generated live-action film. Image search results are automated and must be reviewed for relevance, historical accuracy and licence compliance before publishing.

## Generate
The GitHub Actions workflow starts automatically when the video source files are updated on `main`. It can also be started manually from the repository's **Actions** tab using **Build documentary video**. The current episode input is `cocacola`.

When the run completes:
1. Open the successful workflow run in **Actions**.
2. Download the `cocacola-documentary-video` artifact.
3. Extract it and review `cocacola_documentary.mp4` and `image_attributions.txt`.

## Important notes
- GitHub Actions and Microsoft Edge TTS have usage, availability and rate limits. This is not an unlimited guaranteed free video service.
- The narration is an educational draft. Check names, dates, claims and pronunciation against reliable independent sources before publication.
- Wikimedia Commons search can return unsuitable images. Check every image's actual content and licence, and replace any unsuitable material before publishing.
- No background music is added, avoiding unlicensed music.
- This workflow does not upload or publish to YouTube. You review and upload the finished video yourself.

## Local rendering (optional)
Install Python 3.11+, FFmpeg and the packages in `requirements.txt`, then run:
```bash
EPISODE=cocacola python build.py
```
