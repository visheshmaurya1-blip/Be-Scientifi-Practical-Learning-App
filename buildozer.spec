[app]
title = Be Scientific
package.name = bescientific
package.domain = org.bescientific
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,json
source.exclude_dirs = .git,.venv,venv,__pycache__,.pytest_cache,tests,be_scientific/tests,be_scientific/server,bescientific_backend,ai tutor and carriculum,components,models,screens,services,utils,.buildozer,bin,dist,build
source.exclude_patterns = *.db,*.pyc,*.pyo,*.md,requirements*.txt,buildozer.spec,Animated Medical Laboratory*
version = 1.1.0
icon.filename = %(source.dir)s/assets/be_scientific.png

# Keep these dependencies aligned with the unified root desktop app (KivyMD 2.x).
requirements = python3,kivy==2.3.2,materialyoucolor,libcairo,pycairo,pillow,materialshapes,asyncgui,asynckivy,kivymd==2.0.0,pymunk,plyer,requests,urllib3,idna,charset-normalizer,certifi,openssl,sqlite3

orientation = all
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.ndk = 28c
android.minapi = 24
android.archs = arm64-v8a
android.allow_backup = True
android.accept_sdk_license = True
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
