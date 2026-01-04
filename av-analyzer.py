#!/usr/bin/env python3
import argparse
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


# ebur128 lines often contain: "t: 12.345" and "LU Peak: -5.8 dBFS"
_T_RE = re.compile(r"\bt:\s*(\d+(?:\.\d+)?)\b")
# _PEAK_RE = re.compile(r"\b(?:LU\s*Peak|Peak):\s*(-?\d+(?:\.\d+)?)\s*dBFS\b", re.IGNORECASE)
_PEAK_RE = re.compile(
    r"\b(?:LU\s*Peak|Peak|TPK|FTPK|True\s*Peak)\s*:\s*(-?\d+(?:\.\d+)?)\s*dBFS\b",
    re.IGNORECASE
)

def seconds_to_hms(seconds: float) -> str:
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}"


@dataclass(frozen=True)
class Hit:
    t_sec: float
    peak_dbfs: float


@dataclass(frozen=True)
class FileStats:
    min_peak_dbfs: Optional[float]
    max_peak_dbfs: Optional[float]
    num_samples: int  # how many peak samples we parsed


@dataclass(frozen=True)
class AnalyzeResult:
    stats: FileStats
    hits: list[Hit]


def analyze_file_with_ebur128(
    media_path: Path,
    threshold_dbfs: float,
    min_gap_seconds: float,
) -> AnalyzeResult:
    """
    Uses ffmpeg ebur128 to:
      - collect peak samples (min/max over time)
      - detect threshold crossings (peak > threshold_dbfs) with de-dupe gap
    """

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-i", str(media_path),
        "-af", "ebur128=peak=true",
        "-f", "null",
        "-",
    ]

    proc = subprocess.run(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    if proc.returncode != 0:
        # Keep a short diagnostic snippet
        diag = "\n".join(proc.stderr.splitlines()[-30:])
        # You can print or log it
        # print(f"[ffmpeg failed] {media_path.name}\n{diag}")
        return AnalyzeResult(stats=FileStats(None, None, 0), hits=[])

    min_peak: Optional[float] = None
    max_peak: Optional[float] = None
    num_samples = 0

    hits: list[Hit] = []
    last_hit_t: Optional[float] = None

    for line in proc.stderr.splitlines():
        t_m = _T_RE.search(line)
        p_m = _PEAK_RE.search(line)
        if not t_m or not p_m:
            continue

        t = float(t_m.group(1))
        peak = float(p_m.group(1))
        num_samples += 1

        # stats
        if min_peak is None or peak < min_peak:
            min_peak = peak
        if max_peak is None or peak > max_peak:
            max_peak = peak

        # crossings: "louder than threshold" => peak > threshold (less negative)
        if peak > threshold_dbfs:
            if last_hit_t is None or (t - last_hit_t) >= min_gap_seconds:
                last_hit_t = t
                hits.append(Hit(t_sec=t, peak_dbfs=peak))

    return AnalyzeResult(stats=FileStats(min_peak, max_peak, num_samples), hits=hits)


def find_media_files(folder: Path, exts: list[str]) -> list[Path]:
    exts_norm = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts}
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts_norm]
    return sorted(files)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Scan media files for audio peak threshold crossings and log per-file min/max peak."
    )
    ap.add_argument("folder", type=Path, help="Folder containing media files (e.g., mp4).")
    ap.add_argument("--threshold-dbfs", type=float, default=-6.0,
                    help="Threshold in dBFS. Example: -6 means 'peak louder than -6 dBFS'. Default: -6.0")
    ap.add_argument("--log", type=Path, default=Path("audio_threshold_hits.log"),
                    help="Output log file path. Default: audio_threshold_hits.log")
    ap.add_argument("--ext", nargs="*", default=[".mp4"],
                    help="File extensions to scan. Default: .mp4")
    ap.add_argument("--min-gap", type=float, default=2.0,
                    help="Minimum seconds between logged hits per file. Default: 2.0")
    ap.add_argument("--include-peak", action="store_true",
                    help="Also write the detected peak dBFS for each hit line.")
    ap.add_argument("--log-summary", action="store_true",
                    help="Write a per-file summary line with min/max peak to the log.")
    ap.add_argument("--quiet", action="store_true",
                    help="Less console output.")
    args = ap.parse_args()

    folder: Path = args.folder
    if not folder.exists() or not folder.is_dir():
        raise SystemExit(f"Folder does not exist or is not a directory: {folder}")

    files = find_media_files(folder, args.ext)
    total = len(files)
    if total == 0:
        print("No matching files found.")
        return 0

    args.log.parent.mkdir(parents=True, exist_ok=True)

    # Append so multiple runs are preserved; switch to "w" if you want overwrite per run.
    with args.log.open("a", encoding="utf-8") as logf:
        logf.write(f"# Scan folder={folder} threshold_dbfs={args.threshold_dbfs} min_gap={args.min_gap}\n")

        for i, media in enumerate(files, start=1):
            pct = (i / total) * 100.0
            if not args.quiet:
                print(f"[{i}/{total}] ({pct:6.2f}%) scanning: {media.name}")

            result = analyze_file_with_ebur128(media, args.threshold_dbfs, args.min_gap)

            # Optional per-file summary in the log
            if args.log_summary:
                if result.stats.num_samples == 0 or result.stats.max_peak_dbfs is None:
                    logf.write(f"{media.name}, SUMMARY, no-audio-or-parse-failed\n")
                else:
                    logf.write(
                        f"{media.name}, SUMMARY, "
                        f"min_peak={result.stats.min_peak_dbfs:.2f} dBFS, "
                        f"max_peak={result.stats.max_peak_dbfs:.2f} dBFS\n"
                    )

            # Threshold hits
            for hit in result.hits:
                ts = seconds_to_hms(hit.t_sec)
                if args.include_peak:
                    logf.write(f"{media.name}, {ts}, peak={hit.peak_dbfs:.2f} dBFS\n")
                else:
                    logf.write(f"{media.name}, {ts}\n")

            if not args.quiet:
                if result.stats.num_samples == 0:
                    print(f"    -> no audio parsed / ffmpeg failed (0 samples)")
                else:
                    print(
                        f"    -> hits={len(result.hits)}  "
                        f"min_peak={result.stats.min_peak_dbfs:.2f} dBFS  "
                        f"max_peak={result.stats.max_peak_dbfs:.2f} dBFS"
                    )

    print(f"Done. Wrote results to: {args.log}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())