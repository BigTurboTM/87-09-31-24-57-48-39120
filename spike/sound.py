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


DATA = "~/.local/share/waydroid/data/data/org.lineageos.eleven"
FLINGER = "dumpsys media.audio_flinger | grep -E 'Stream volumes|Tracks|G db|  yes|FULL' | head -30"


def play(what):
    d.wait("Android is ready", READY.exists, 120)
    time.sleep(6)
    sh(f"sudo cp /tmp/tone.opus {DATA}/tone.opus; sudo chmod 644 {DATA}/tone.opus")
    android("cmd media_session volume --stream 3 --get")
    android("am start -a android.intent.action.VIEW -d file:///data/data/org.lineageos.eleven/tone.opus -t audio/ogg"); time.sleep(6)
    level(what); android(FLINGER); sh("pactl list sink-inputs | grep -E 'Specification|Volume|application.name|Mute'")


def main():
    begin()
    sh("pactl load-module module-null-sink sink_name=probe rate=48000; pactl set-default-sink probe; pactl set-sink-volume probe 100%")
    tone("/tmp/tone.wav")
    sh("opusenc --quiet --bitrate 160 /tmp/tone.wav /tmp/tone.opus; ls -l /tmp/tone.*")
    subprocess.Popen(["paplay", "/tmp/tone.wav"]); time.sleep(2)
    level("played on the desktop itself"); sh("pkill paplay")
    sh("systemctl --user start thor-android", 90)
    play("Android as it is")
    android("logcat -d | grep -iE 'AudioPreview|MediaPlayer|NuPlayer' | tail -20")
    print("# with this branch")
    sh("sudo install -m 0755 /repo/rootfs/usr/libexec/thor/android-windows /usr/libexec/thor/android-windows; systemctl --user restart thor-android", 90)
    play("with this branch")
    sh("journalctl -b -u thor-android-windows --no-pager -o cat | tail -20; systemctl --user stop thor-android", 60)


main()
