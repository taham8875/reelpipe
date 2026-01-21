# Test Fixtures

This directory contains test video and audio files for integration testing.

## Required Test Files

For full integration testing, you'll need to provide:

### Sample Videos

1. `short_video.mp4` - A 30-60 second video with clear speech
   - Used for: Quick integration tests
   - Requirements: Contains speech, any resolution

2. `arabic_video.mp4` - A short video with Arabic speech
   - Used for: RTL text rendering tests
   - Requirements: Arabic language content

3. `silent_video.mp4` - A video with sections of silence
   - Used for: Silence detection tests
   - Requirements: Mix of speech and 2+ second silent gaps

4. `no_speech.mp4` - A video with no speech (music only)
   - Used for: Edge case testing
   - Requirements: No detectable speech

## File Size Guidelines

Keep test files small (< 10MB each) to maintain fast test execution.

## Generating Test Files

You can generate synthetic test files using FFmpeg:

```bash
# Create a 30-second test video with synthetic audio
ffmpeg -f lavfi -i testsrc=duration=30:size=1280x720:rate=30 \
       -f lavfi -i sine=frequency=440:duration=30 \
       -c:v libx264 -c:a aac -shortest short_video.mp4

# Create a silent video
ffmpeg -f lavfi -i testsrc=duration=10:size=1280x720:rate=30 \
       -f lavfi -i anullsrc=duration=10 \
       -c:v libx264 -c:a aac -shortest silent_video.mp4
```

## Note

Test video files are not committed to the repository due to size.
CI/CD pipelines should generate or download test files as needed.
