@echo off
chcp 65001 >nul
title Installer Ava
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer-ava.ps1"
