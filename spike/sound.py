#!/usr/bin/python3
"""Throwaway: how loud a tone from an Android app reaches the desktop."""
import sys
sys.path.insert(0, "/spike")
from common import *
import array, math, wave

READY = pathlib.Path("/run/thor-android/ready")


def tone(path, freq=1000, peak=0.5, seconds=240, rate=48000):
    one = array.array("h", (int(round(32767 * peak * math.sin(2 * math.pi * freq * (n // 2) / rate))) for n in range(rate * 2)))
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(rate)
        for _ in range(seconds): f.writeframes(one.tobytes())


def level(what):
    subprocess.run("timeout 3 parecord -d probe.monitor --rate=48000 --channels=2 --format=float32le --raw /tmp/rec", shell=True, check=False)
    got = array.array("f"); data = pathlib.Path("/tmp/rec").read_bytes(); got.frombytes(data[:len(data) // 4 * 4])
    got = got[len(got) // 3:]
    peak = max(map(abs, got), default=0)
    print(f"LEVEL {what}: peak {20 * math.log10(peak) if peak else -999:.1f} dB of full scale; the file has {20 * math.log10(.5):.1f}", flush=True)


def main():
    begin()
    sh("pactl load-module module-null-sink sink_name=probe rate=48000; pactl set-default-sink probe; pactl set-sink-volume probe 100%; pactl info | grep -i default")
    tone("/tmp/tone.wav")
    subprocess.Popen(["paplay", "/tmp/tone.wav"]); time.sleep(2)
    level("played on the desktop itself"); sh("pkill paplay")
    sh("systemctl --user start thor-android", 90)
    d.wait("Android is ready", READY.exists, 120)
    time.sleep(10)
    sh("sudo waydroid shell -- sh -c 'cat >/data/media/0/Music/tone.wav' </tmp/tone.wav; true")
    sh("sudo cp /tmp/tone.wav ~/.local/share/waydroid/data/media/0/Music/tone.wav; sudo chmod 666 ~/.local/share/waydroid/data/media/0/Music/tone.wav; sudo ls -l ~/.local/share/waydroid/data/media/0/Music")
    stream = "dumpsys audio | grep -A8 'STREAM_MUSIC'"
    android(stream + " | head -40"); android("settings list system | grep -i volume"); android("cmd media_session volume --stream 3 --get")
    android("getprop | grep -iE 'vol|audio'")
    for p in ("READ_EXTERNAL_STORAGE", "READ_MEDIA_AUDIO"): android(f"pm grant org.lineageos.eleven android.permission.{p}")
    android("am start -a android.intent.action.VIEW -d file:///sdcard/Music/tone.wav -t audio/x-wav"); time.sleep(6)
    d.niri and sh("niri msg windows | grep -E 'Title|App'")
    subprocess.run(["grim", "-o", d.TOP, "/results/android.png"], check=False)
    flinger = "dumpsys media.audio_flinger | grep -E 'Sample rate|HAL format|Tracks|Type|Yes|yes|volume|Standby' | head -60"
    level("Android as it is"); android(flinger); sh("pactl list sink-inputs")
    for index in (10, 15):
        android(f"cmd media_session volume --stream 3 --set {index}"); time.sleep(2)
        level(f"Android's own volume at {index} of 15")
    android(stream + " | head -20"); android("settings list system | grep -i volume")
    android("logcat -d | grep -iE 'audio|eleven' | grep -E ' [EW] ' | tail -30")
    print("# still so after Android starts again")
    sh("systemctl --user restart thor-android", 90); d.wait("Android is ready", READY.exists, 120); time.sleep(5)
    android("cmd media_session volume --stream 3 --get")
    sh("systemctl --user stop thor-android", 60)


main()
