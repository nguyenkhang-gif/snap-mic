"""Compare Vision (2D) and MediaPipe (3D) on the same frames, taken from a running Hand Scroll.

Result (2026-12-30): pinch vs overlap separation was 68% for Vision and 62% for MediaPipe, which used ~4.6x the CPU.
To rerun: create .venv-mp with mediapipe, pyobjc-framework-Vision and -Quartz, and put hand_landmarker.task in it.

    .venv-mp/bin/python compare.py record DIR   # spoken prompts for 3 poses, saves frames to DIR
    .venv-mp/bin/python compare.py analyze DIR
"""
import math
import os
import subprocess
import sys
import time
import urllib.request

PHASES = {
    "kep": "Real pinch: fingertips touching, drag up and down",
    "che": "Overlap the two fingers as seen by the camera, without touching",
    "mo": "Open your fingers",
}
SECONDS, PREP = 8, 4


def say(text):
    print(text, flush=True)
    subprocess.run(["say", text])


def record(folder):
    os.makedirs(folder, exist_ok=True)
    for name, prompt in PHASES.items():
        say(prompt)
        time.sleep(PREP)
        say("start")
        stream = urllib.request.urlopen("http://127.0.0.1:8801/stream", timeout=10)
        start, last, count = time.time(), 0, 0
        while time.time() - start < SECONDS:
            line = stream.readline()
            if line.startswith(b"Content-Length"):
                stream.readline()
                data = stream.read(int(line.split()[1]))
                if time.time() - last >= 0.1:
                    with open(f"{folder}/{name}-{count:03}.jpg", "wb") as f:
                        f.write(data)
                    last, count = time.time(), count + 1
        stream.close()
        print(name, count, "frames")
    say("done")


def ratio(thumb, index, wrist, knuckle):
    size = math.dist(wrist, knuckle)
    return math.dist(thumb, index) / size if size else None


def analyze(folder):
    import mediapipe as mp
    import Quartz
    import Vision
    from Foundation import NSURL
    from mediapipe.tasks.python import BaseOptions, vision

    request = Vision.VNDetectHumanHandPoseRequest.alloc().init()
    request.setMaximumHandCount_(1)
    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=os.path.join(os.path.dirname(__file__), ".venv-mp/hand_landmarker.task")),
        num_hands=1))

    def run_vision(path):
        source = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(path), None)
        image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)
        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)
        handler.performRequests_error_([request], None)
        if not request.results():
            return None
        points, _ = request.results()[0].recognizedPointsForJointsGroupName_error_(
            Vision.VNHumanHandPoseObservationJointsGroupNameAll, None)
        width, height = Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image)
        found = []
        for joint in ("ThumbTip", "IndexTip", "Wrist", "MiddleMCP"):
            p = points.get(getattr(Vision, "VNHumanHandPoseObservationJointName" + joint))
            if p is None or p.confidence() <= 0.3:
                return None
            found.append((p.location().x * width, p.location().y * height))
        return ratio(*found)

    def run_mediapipe(path):
        result = landmarker.detect(mp.Image.create_from_file(path))
        if not result.hand_world_landmarks:
            return None
        hand = result.hand_world_landmarks[0]
        return ratio(*[(hand[i].x, hand[i].y, hand[i].z) for i in (4, 8, 0, 9)])

    for label, run in (("Vision 2D", run_vision), ("MediaPipe 3D", run_mediapipe)):
        values, spent, total = {name: [] for name in PHASES}, 0.0, 0
        for file in sorted(os.listdir(folder)):
            name = file.split("-")[0]
            if name in values:
                t = time.process_time()
                values[name].append(run(os.path.join(folder, file)))
                spent, total = spent + time.process_time() - t, total + 1
        print(f"\n{label}: CPU {1000 * spent / total:.1f} ms/frame")
        for name, v in values.items():
            got = sorted(x for x in v if x is not None)
            if got:
                q = lambda f: got[int(f * (len(got) - 1))]
                print(f"  {name:4} seen {len(got)}/{len(v)}  pinch ratio p10={q(.1):.2f} median={q(.5):.2f} p90={q(.9):.2f}")
            else:
                print(f"  {name:4} no hand ({len(v)} frames)")
        # ngưỡng tốt nhất để tách "kẹp thật" khỏi "che nhau": 50% = đoán mò, 100% = tách hoàn toàn
        real = [x for x in values["kep"] if x is not None]
        fake = [x for x in values["che"] if x is not None]
        if real and fake:
            score, cut = max(((sum(x < c for x in real) / len(real) + sum(x >= c for x in fake) / len(fake)) / 2, c)
                             for c in real + fake)
            print(f"  pinch vs overlap separation: {score:.0%} at threshold {cut:.2f}")


if __name__ == "__main__":
    {"record": record, "analyze": analyze}[sys.argv[1]](sys.argv[2])
