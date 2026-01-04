## Usage

Usage examples

Scan all mp4s in a folder, log crossings above -6 dBFS:

```bash
python3 av-analyzer.py /path/to/mp4s --threshold-dbfs -6
```

Include the peak value and avoid repeated hits closer than 5 seconds:

```bash
python3 av-analyzer.py /path/to/mp4s --threshold-dbfs -9 --min-gap 5 --include-peak --log hits.log
```

## Install ffmpeg
On Ubuntu (including Ubuntu MATE), installing ffmpeg for development is straightforward. Below are clean, reliable options, from simplest to most flexible.

### ✅ Option 1: Install from Ubuntu repositories (recommended for most dev work)

This is enough for audio/video analysis, scripting, Python tools, etc.

```bash
sudo apt update
sudo apt install ffmpeg
```

Verify:

`ffmpeg -version`

You should see codec support and build info.

### ✅ Option 2: Install ffmpeg for Development

Development headers (for compiling against ffmpeg)

If you plan to compile C/C++ code using ffmpeg libraries:

```bash
sudo apt update
sudo apt install \
  libavcodec-dev \
  libavformat-dev \
  libavutil-dev \
  libavfilter-dev \
  libswscale-dev \
  libswresample-dev
```

Verify headers:

`pkg-config --modversion libavcodec`

### ✅ Option 3: Static build (advanced, isolated, reproducible)

Useful for:

- portable tools
- CI
- Android cross-build prep

Example (quick test binary):

```bash
mkdir -p ~/ffmpeg-bin
cd ~/ffmpeg-bin
wget https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz
tar xf ffmpeg-release-amd64-static.tar.xz
export PATH=$PWD/ffmpeg-*/:$PATH
```

Verify:

`ffmpeg -version`

Pros:
- No system pollution, no dependencies.

## 🔍 Sanity checks for your use case (audio analysis)

For your audio-level analyzer, verify these filters exist:

`ffmpeg -filters | grep -E "ebur128|volumedetect"`


Expected:

ebur128 ✅

volumedetect ✅