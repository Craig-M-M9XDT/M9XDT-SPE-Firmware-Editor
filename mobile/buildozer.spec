[app]
title = M9XDT AmpSuite
package.name = ampsuite
package.domain = uk.m9xdt
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
source.exclude_patterns = test_*,__pycache__/*
version = 4.8.3
# Kivy 2.3.1 does not support Python 3.14; p4a's default is 3.14.2.
# Pin both target and build-time Python to the same compatible release.
requirements = python3==3.11.14,hostpython3==3.11.14,kivy==2.3.1
orientation = portrait, landscape
fullscreen = 0
android.permissions = INTERNET
p4a.branch = v2026.05.09
p4a.bootstrap = sdl2
android.ndk = 28c
android.api = 35
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.debug_artifact = apk

[buildozer]
log_level = 2
warn_on_root = 1
