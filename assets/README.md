# Assets Directory

This directory contains visual assets for the SwitchOne README.

## Project Demo GIF

**Required**: `project-demo.gif`

### How to Create the Demo GIF

1. **Start SwitchOne**:
   ```bash
   # Windows
   run.bat

   # macOS/Linux
   bash run.sh
   ```

2. **Record a screen capture** showing:
   - Opening http://localhost:8000
   - **Overview tab**: Metrics, charts, tier distribution, savings
   - **Playground tab**: Enter a prompt, show routing decision and answer
   - **Request Log tab**: Browse filtered requests
   - **Providers tab**: Show provider status and configuration

3. **Recommended tools** for creating GIF:
   - **Windows**: ScreenToGif (https://www.screentogif.com/)
   - **macOS**: Gifox (https://gifox.app/) or Kap (https://getkap.co/)
   - **Linux**: Peek (https://github.com/phw/peek)
   - **Online**: CloudConvert (screen recording → GIF conversion)

4. **Specifications**:
   - **Dimensions**: 900px width (or wider, will be constrained in README)
   - **Duration**: 15-30 seconds
   - **Frame rate**: 10-15 fps (keeps file size reasonable)
   - **File size**: Aim for <5MB for fast GitHub loading. The pre-commit large-file check
     (1 MB limit) skips `assets/project-demo.gif`, so use exactly that filename.

5. **Save the GIF**:
   - Filename: `project-demo.gif`
   - Location: This directory (`assets/`)

### Alternative: Use a Hosted GIF

If you prefer to host the GIF externally:

1. Upload to Imgur, Giphy, or your own hosting
2. Update README.md line with the demo GIF to use the hosted URL:
   ```markdown
   <img src="https://your-hosted-url.com/demo.gif" alt="..." />
   ```

### Current Status

⚠️ **Not added yet**: the demo image in the main README is commented out until
`assets/project-demo.gif` exists. After adding the GIF, uncomment the two `<p>` blocks
under "Project Demonstration" in README.md.
