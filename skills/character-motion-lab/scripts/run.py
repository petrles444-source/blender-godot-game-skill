"""Run in host Python. Serial, bounded Blender and Godot checks, no working project needed."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None

HERE = Path(__file__).resolve().parent


def executable(env_name, command, folder, pattern):
    override = os.environ.get(env_name)
    if override:
        path = Path(override)
        if not path.is_file():
            raise FileNotFoundError(path)
        return str(path.resolve())
    matches = sorted(folder.glob(pattern), key=lambda p: tuple(map(int, re.findall(r"\d+", str(p)))))
    if matches:
        return str(matches[-1])
    path = shutil.which(command)
    if not path:
        raise FileNotFoundError(f"Set {env_name} to the executable")
    return path


def run(cmd, token, timeout, workdir, threads):
    env = {**os.environ, "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    started = time.monotonic()
    peak = 0
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(cmd, cwd=workdir, env=env, stdout=log, stderr=subprocess.STDOUT,
                              creationflags=flags) as job:
            try:
                monitor = psutil.Process(job.pid) if psutil else None
                if monitor and sys.platform == "win32":
                    available = monitor.cpu_affinity()
                    monitor.cpu_affinity(available[:threads])
                while job.poll() is None:
                    if time.monotonic()-started > timeout:
                        raise TimeoutError(f"{token} exceeded {timeout} seconds")
                    if monitor:
                        try:
                            peak = max(peak, monitor.memory_info().rss)
                        except psutil.NoSuchProcess:
                            break
                    time.sleep(0.08)
            except BaseException:
                if job.poll() is None:
                    job.kill()
                raise
        log.seek(0)
        text = log.read().decode("utf-8", "replace")
    print(text.strip())
    if job.returncode or token not in text or re.search(r"(?m)^\s*(SCRIPT ERROR|ERROR|FATAL):", text):
        raise RuntimeError(f"Check failed for {token} (exit {job.returncode})")
    stats = {"seconds": round(time.monotonic()-started, 3),
             "sampled_peak_mib": round(peak/1048576, 1) if peak else None,
             "metrics": [line for line in text.splitlines() if line.startswith(("MOTION_", "IK goal"))]}
    print(token, stats["seconds"], "s", stats["sampled_peak_mib"], "MiB")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--verify", type=Path, help="Check a previous job")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--target", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--recipe", type=Path)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--soles", action="store_true")
    parser.add_argument("--blend", action="store_true")
    for option in ("--start", "--end", "--max-frames"):
        parser.add_argument(option, type=int)
    args = parser.parse_args()
    extra = [key for key, enabled in (("--soles", args.soles), ("--blend", args.blend)) if enabled]
    for key, value in (("--start", args.start), ("--end", args.end), ("--max-frames", args.max_frames)):
        if value is not None:
            extra.extend([key, str(value)])
    if args.threads < 1 or args.timeout < 1:
        parser.error("Use positive limits")
    if args.verify and (extra or args.source or args.target or args.out or args.recipe or args.inspect):
        parser.error("Use --verify JOB [--render] separately")
    if args.self_test and (args.verify or args.out or args.target or args.source or args.recipe or extra):
        parser.error("Use --self-test separately")
    if not args.self_test and not args.verify and not (args.out and args.target and (args.inspect or args.source or args.recipe)):
        parser.error("Specify --out, --target and --source, --recipe or --inspect")
    if args.video:
        args.render = True
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            parser.error("Use --render for snapshots or provide ffmpeg on PATH")
    if args.inspect and args.render:
        parser.error("Inspection does not bake frames")
    if not psutil:
        print("No psutil: thread settings only, no CPU affinity or memory sampling")
    if not args.verify:
        blender = executable("BLENDER_EXE", "blender", Path("C:/Program Files/Blender Foundation"),
                             "Blender */blender.exe")
        base = [blender, "-b", "--factory-startup", "--disable-autoexec", "-t", str(args.threads),
                "--python-exit-code", "1", "-P"]
    report = {}
    with tempfile.TemporaryDirectory(prefix="motion-") as tmp:
        work = Path(tmp)
        if not args.inspect:
            godot = executable("GODOT_BIN", "godot", Path.home()/"Desktop/godot", "Godot*win64_console.exe")
            # The Windows console wrapper starts a child. Monitor the engine itself.
            if godot.lower().endswith("_console.exe"):
                binary = Path(godot[:-12]+".exe")
                if binary.is_file():
                    godot = str(binary)
            (work/"project.godot").write_text(
                'config_version=5\n[application]\nconfig/name="MotionLab"\n[threading]\n'
                f'worker_pool/max_threads={args.threads}\n', encoding="utf-8")
            engine = [godot, "--path", tmp, "--single-threaded-scene"]
        if args.self_test:
            run([*base, str(HERE/"limb_geometry.py")], "IK tests passed", args.timeout, work, args.threads)
            run([*engine, "--headless", "--script", str(HERE/"test_ik.gd"), "--quit-after", "60"],
                "GODOT_IK_PASS", args.timeout, work, args.threads)
            return
        output = (args.verify or args.out).resolve()
        if not args.verify:
            cmd = [*base, str(HERE/"motion_bake.py"), "--", "--target", str(args.target.resolve(strict=True)),
                   "--out", str(output)]
            for flag, path in (("--source", args.source), ("--recipe", args.recipe)):
                if path:
                    cmd.extend([flag, str(path.resolve(strict=True))])
            if args.inspect:
                cmd.append("--inspect")
            report["blender"] = run(cmd+extra, "MOTION_REPORT", args.timeout, work, args.threads)
        if not args.inspect:
            display = ["--rendering-method", "gl_compatibility", "--resolution", "640x640",
                       "--max-fps", "24"] if args.render else ["--headless"]
            cmd = [*engine, *display, "--script", str(HERE/"verify_motion.gd"), "--", str(output)]
            if args.render:
                cmd.append("--render")
            if args.video:
                if (output/"preview.mp4").exists():
                    raise FileExistsError("Use a new folder for the video preview")
                cmd.extend(["--sequence", str(work/"frames")])
            report["godot"] = run(cmd, "MOTION_PASS", args.timeout, work, args.threads)
            if args.video:
                fps = json.loads((output/"motion.json").read_text(encoding="utf-8"))["fps"]
                encoder = [ffmpeg, "-n", "-loglevel", "error", "-progress", "pipe:1", "-threads", "1",
                           "-framerate", str(fps), "-i", str(work/"frames/%06d.png"), "-c:v", "libx264",
                           "-threads", str(args.threads), "-preset", "veryfast", "-crf", "17",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output/"preview.mp4")]
                report["video"] = run(encoder, "progress=end", args.timeout, work, args.threads)
        if not args.verify:
            (output/"run.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        print("CHECKED", output)


if __name__ == "__main__":
    main()
