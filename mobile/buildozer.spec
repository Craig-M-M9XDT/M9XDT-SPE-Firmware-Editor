[app]
title = M9XDT AmpSuite
package.name = ampsuite
package.domain = uk.m9xdt
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
source.exclude_patterns = test_*,__pycache__/*
version = 4.8.3
requirements = python3,kivy
orientation = portrait, landscape
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.debug_artifact = apk

[buildozer]
log_level = 2
warn_on_root = 1
