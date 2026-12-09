@echo off
rem The agents' trace viewer in one command (ADR-0191 amendment 12): see scripts\agent-dashboard.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0agent-dashboard.ps1" %*
