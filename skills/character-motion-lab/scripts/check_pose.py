"""Use the motion runner's isolated Blender process and limits."""
import sys
import tempfile
from pathlib import Path

from run import HERE, executable, run


def main():
    if "--out" not in sys.argv or not ("--asset" in sys.argv or "--rigify" in sys.argv):
        raise SystemExit("Use --asset FILE [--frame N] [--apply pose.json] OR --rigify human|quadruped --out NEW [--blend]")
    args = sys.argv[1:]
    for key in ("--asset", "--apply", "--out"):
        if key in args:
            i = args.index(key)+1
            args[i] = str(Path(args[i]).resolve())
    blender = executable("BLENDER_EXE", "blender", Path("C:/Program Files/Blender Foundation"), "Blender */blender.exe")
    with tempfile.TemporaryDirectory() as work:
        run([blender, "-b", "--factory-startup", "--disable-autoexec", "-t", "2", "--python-exit-code", "1",
             "-P", str(HERE/"pose_lab.py"), "--", *args], "POSE_PASS", 180, work, 2)


if __name__ == "__main__":
    main()
