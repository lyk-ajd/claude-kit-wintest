@echo off
rem Test double for an npm style claude.cmd (ASCII only: cmd.exe may misread other bytes).
rem Runs test\fake_claude.py with the Python the test gave (VA_FAKE_PY).
"%VA_FAKE_PY%" -X utf8 -I "%~dp0fake_claude.py" %*
exit /b %ERRORLEVEL%
