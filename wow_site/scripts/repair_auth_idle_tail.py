"""修正待機或成功影片左側尾巴的合成殘影，保留來源影片。

用法：python scripts/repair_auth_idle_tail.py --ffmpeg /path/to/ffmpeg
成功影片加上 --clip success。
只讀取小範圍尾巴影格；背景取自同一影片尾巴移開時的畫面。
"""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import numpy as np


def repair(ffmpeg: str, assets: Path, clip: str = "idle") -> None:
    source = assets / f"cat-{clip}.mp4"
    destination = assets / f"cat-{clip}-opaque-tail.mp4"
    info = subprocess.run([ffmpeg, "-i", str(source)], capture_output=True).stderr.decode(errors="replace")
    match = re.search(r", ([\d.]+) fps", info)
    if not match:
        raise ValueError("Cannot determine input frame rate")
    fps = match.group(1)
    # 包含尾巴往左擺動的位置，不修改頭、身體、門的其他區域。
    x, y, width, height = 320, 735, 224 if clip == "success" else 160, 150
    raw = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(source), "-vf", f"crop={width}:{height}:{x}:{y}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, height, width, 3).astype(np.float32)
    luminance = frames @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    background = luminance.max(axis=0)
    # 影片的靜態背景只會有少量壓縮雜訊；較大的變暗區才是擺動的尾巴。
    coverage = np.clip((background - luminance - 8) / 10, 0, 1)
    coverage = coverage * coverage * (3 - 2 * coverage)
    if clip == "success":
        # 回頭與跨門時尾巴的淡色區會移動，遮罩跟隨尾巴，而非只限制在門左緣。
        times = np.arange(len(frames)) / float(fps)
        tip_x = np.interp(times, [0.28, 0.38, 0.5, 0.65, 0.85, 1.1], [468, 453, 438, 427, 427, 447])
        tip_y = np.interp(times, [0.28, 0.38, 0.5, 0.65, 0.85, 1.1], [763, 777, 798, 830, 854, 856])
        columns = (x + np.arange(width))[None, None, :]
        rows = (y + np.arange(height))[None, :, None]
        dx, dy = 525 - tip_x[:, None, None], 856 - tip_y[:, None, None]
        along = np.clip(((columns - tip_x[:, None, None]) * dx + (rows - tip_y[:, None, None]) * dy)
                        / (dx * dx + dy * dy), 0, 1)
        distance = np.sqrt((columns - tip_x[:, None, None] - along * dx) ** 2
                           + (rows - tip_y[:, None, None] - along * dy) ** 2)
        envelope = np.clip((29 - distance) / 3, 0, 1)
        spread = frames.max(axis=-1) - frames.min(axis=-1)
        neutral_fur = (frames[..., 1] <= frames[..., 0] + 9) & (spread < 35)
        coverage = (luminance < 75) * envelope * neutral_fur
        coverage[(times < 0.28) | (times > 1.1)] = 0
        coverage *= rows <= 873
    # 去除壓縮雜訊與門框細邊，避免把背景的小幅明暗變化塗成黑點。
    def neighborhood(mask: np.ndarray, *, dilate: bool) -> np.ndarray:
        radius = 3
        padded = np.pad(mask, ((0, 0), (radius, radius), (radius, radius)), constant_values=False)
        result = np.zeros_like(mask) if dilate else np.ones_like(mask)
        for row in range(2 * radius + 1):
            for column in range(2 * radius + 1):
                window = padded[:, row:row + height, column:column + width]
                if dilate:
                    result |= window
                else:
                    result &= window
        return result

    silhouette = neighborhood(neighborhood(coverage > 0.3, dilate=False), dilate=True)
    # 每幀只保留最大相連區塊（尾巴），捨棄不相連的門框陰影。
    for mask in silhouette:
        flat = mask.ravel()
        seen = np.zeros_like(flat)
        largest: list[int] = []
        for seed in np.flatnonzero(flat):
            if seen[seed]:
                continue
            component = [int(seed)]
            seen[seed] = True
            for point in component:
                row, column = divmod(point, width)
                for neighbor in (point - width if row else -1,
                                 point + width if row + 1 < height else -1,
                                 point - 1 if column else -1,
                                 point + 1 if column + 1 < width else -1):
                    if neighbor >= 0 and flat[neighbor] and not seen[neighbor]:
                        seen[neighbor] = True
                        component.append(neighbor)
            if len(component) > len(largest):
                largest = component
        flat[:] = False
        flat[largest] = True
    if clip == "success":
        # 以相連的黑毛輪廓向外補齊淡色邊緣，避免背景差分把開門陰影當尾巴。
        coverage = neighborhood(silhouette, dilate=True).astype(np.float32) * envelope
        coverage[(times < 0.28) | (times > 1.1)] = 0
        coverage *= rows <= 873
    else:
        coverage *= silhouette
    # 透明殘影位於門左緣；右側本來正常的毛色與門框保持原樣。
    if clip == "idle":
        coverage *= np.clip((445 - (x + np.arange(width))) / 10, 0, 1)[None, None, :]
    # 邊界平順收尾；尾巴維持自然近黑色，而非降低整段影片透明度。
    border = np.minimum(np.arange(width), np.arange(width)[::-1])
    coverage *= np.clip(border / 6, 0, 1)[None, None, :]
    black = np.minimum(frames, np.array([22, 18, 15], dtype=np.float32))
    repaired = np.rint(frames * (1 - coverage[..., None]) + black * coverage[..., None]).astype(np.uint8)
    with tempfile.TemporaryDirectory(prefix="wow-tail-") as temporary:
        patch = Path(temporary) / "tail.rgb"
        patch.write_bytes(repaired.tobytes())
        subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(source), "-f", "rawvideo", "-pixel_format", "rgb24",
             "-video_size", f"{width}x{height}", "-framerate", fps, "-i", str(patch),
             "-filter_complex", f"[0:v][1:v]overlay={x}:{y}:shortest=1[out]", "-map", "[out]",
             "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             "-y", str(destination)], check=True,
        )
    print(f"Repaired {len(frames)} frames at {fps} fps: {destination.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg"))
    parser.add_argument("--clip", choices=("idle", "success"), default="idle")
    args = parser.parse_args()
    if not args.ffmpeg:
        parser.error("Provide --ffmpeg with the path to an installed FFmpeg executable")
    repair(args.ffmpeg, Path(__file__).resolve().parents[1] / "frontend/public/auth-scene/assets", args.clip)
