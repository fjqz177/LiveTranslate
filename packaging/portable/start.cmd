@echo off
rem LiveTranslate portable launcher (plan §4.9: the only surviving launcher).
rem Keeps all settings/models/logs next to the app (portable mode).
set "LIVETRANSLATE_PORTABLE=1"
start "" "%~dp0LiveTranslate\LiveTranslate.exe"
