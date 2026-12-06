@echo off
rem Test double for claude (ASCII only on purpose: cmd.exe may misread other bytes).
rem Runs test\fake_claude.py with the Python the test found (FEEDBACK_LOOP_FAKE_PY).
rem The fake writes FEEDBACK_LOOP_FAKE_DIR\call-*.json and prints a canned JSON answer per phase.
"%FEEDBACK_LOOP_FAKE_PY%" -X utf8 -I "%~dp0fake_claude.py" %*
exit /b %ERRORLEVEL%
