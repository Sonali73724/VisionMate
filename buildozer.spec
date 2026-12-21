[app]
title = VisionMate
package.name = visionmate
package.domain = org.visionmate.assistive

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,wav,json,onnx,xml,txt
source.exclude_dirs = tests,__pycache__,.git,.pytest_cache,venv,.venv,.github,bin,p4a-recipes

version = 1.0.0

# App icon & loading presplash branding
icon.filename = %(source.dir)s/assets/icons/app_icon.png
icon.adaptive_foreground.filename = %(source.dir)s/assets/icons/icon_fg.png
icon.adaptive_background.filename = %(source.dir)s/assets/icons/icon_bg.png
presplash.filename = %(source.dir)s/assets/icons/presplash.png
android.presplash_color = #090716

# Mobile-optimized Python dependencies (OpenCV DNN runs exported yolov8n.onnx natively)
requirements = python3,kivy==2.3.1,kivymd==2.0.0,materialshapes,materialyoucolor,asynckivy,asyncgui,exceptiongroup,opencv,numpy,pillow,plyer,pyjnius,android,requests,urllib3,certifi,charset-normalizer,idna

orientation = portrait
fullscreen = 0

# Android runtime & manifest permissions
android.permissions = CAMERA,RECORD_AUDIO,VIBRATE,ACCESS_FINE_LOCATION,ACCESS_COARSE_LOCATION,SEND_SMS,CALL_PHONE,INTERNET,WAKE_LOCK
android.extra_manifest_xml = android_extra_manifest.xml

# Native Android ML Kit Text Recognition for fast on-device OCR
android.enable_androidx = True
android.gradle_dependencies = com.google.mlkit:text-recognition:16.0.0

# Android SDK / NDK targets (matches p4a RECOMMENDED_NDK_VERSION = 28c)
android.api = 33
android.minapi = 24
android.ndk = 28c
android.archs = arm64-v8a
android.allow_backup = True
android.accept_sdk_license = True
p4a.branch = master
p4a.local_recipes = ./p4a-recipes

[buildozer]
log_level = 2
warn_on_root = 1
