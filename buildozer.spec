[app]
title = Ma Cave
package.name = macave
package.domain = org.yannick

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf

version = 0.2
requirements = python3,kivy,certifi

orientation = portrait
fullscreen = 0

icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.jpg

android.accept_sdk_license = True
p4a.branch = v2024.01.21

android.permissions = INTERNET,CAMERA,READ_MEDIA_IMAGES,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE

# API/target Android versions (safe modern defaults as of 2026)
android.api = 34
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a

[buildozer]
log_level = 2
warn_on_root = 0
