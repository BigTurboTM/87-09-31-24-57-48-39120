#!/bin/bash
h() { echo; echo "=== $*"; }
h packages; rpm -qa | grep -iE 'pipewire|wireplumber|bluez|ldac|aptx|aac|lc3|opus|sbc|lsp|ladspa|lv2|easyeffects|pulse|alsa|calf|webrtc|libmysofa|waydroid|gbinder' | sort
h bluez5 codecs; ls -l /usr/lib64/spa-0.2/bluez5/
h pipewire modules; ls /usr/lib64/pipewire-0.3/ /usr/lib64/spa-0.2/filter-graph /usr/lib64/spa-0.2/audioconvert 2>&1
h plugins; ls /usr/lib64/ladspa /usr/lib64/lv2 2>&1
h config; find /etc/pipewire /etc/wireplumber /usr/share/pipewire /usr/share/wireplumber /etc/bluetooth /usr/lib/systemd/user /etc/skel /usr/share/alsa/ucm2 -type f 2>/dev/null | grep -iE 'pipewire|wireplumber|blue|sm8550|qcs8550|ayn|thor|filter' | head -200
for f in $(find /etc/pipewire /etc/wireplumber /usr/share/pipewire/*.conf.d /usr/share/wireplumber/wireplumber.conf.d /etc/bluetooth -type f 2>/dev/null); do h "$f"; cat "$f"; done
h wireplumber.conf; cat /usr/share/wireplumber/wireplumber.conf
h wp bluetooth scripts; ls -R /usr/share/wireplumber/scripts | head -120
h autoswitch; cat /usr/share/wireplumber/scripts/device/autoswitch-bluetooth-profile.lua
h routes; grep -rn 'default-sink-volume\|bluetooth' /usr/share/wireplumber/scripts | head -40
h filter-chain examples; ls /usr/share/pipewire/filter-chain
h builtin filters; strings /usr/lib64/spa-0.2/filter-graph/libspa-filter-graph-plugin-builtin.so | grep -E '^(bq_|copy|mixer|sr|delay|linear|clamp|exp|log|mult|sine|max|dcblock|ramp|param_eq|debug|pipe|zeroramp|noisegate|busy|null|recip|convolver)' | sort -u
strings /usr/lib64/pipewire-0.3/libpipewire-module-filter-chain.so | grep -iE 'bq_|noisegate|param_eq' | sort -u
h waydroid; grep -rniE 'pulse|audio|volume' /usr/lib/waydroid | cut -c1-240 | head -60
h units; systemctl --global list-unit-files 2>/dev/null | grep -iE 'pipe|wire|pulse|filter'
h presets; ls /usr/libexec/armada | head -100
