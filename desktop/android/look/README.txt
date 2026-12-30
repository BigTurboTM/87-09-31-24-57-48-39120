These two small apps change how Android's own prompts look: "Save password?" and the one
for the PIN. They replace a few of Android's layouts (resource overlays), nothing else, so
apps look as before. niri draws the glass behind the prompts, and has to know their sizes:
desktop/patches/niri-prompt-glass.patch.

thor-look-android.apk    for Android itself: "Save password?"
thor-look-systemui.apk   for its SystemUI: the PIN

After a change in android/, systemui/ or shared/, run build.sh and add both apps to the commit.
It needs two apps out of Waydroid's Android (lineage-20.0, from https://ota.waydro.id/system):

  debugfs -R "dump /system/framework/framework-res.apk framework-res.apk" system.img
  debugfs -R "dump /system/system_ext/priv-app/SystemUI/SystemUI.apk SystemUI.apk" system.img

Android's build tools: https://dl.google.com/android/repository/build-tools_r35_linux.zip
The font is Inter (SIL Open Font License 1.1), the file that desktop/versions.env names.
