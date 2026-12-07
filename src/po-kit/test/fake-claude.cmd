@echo off
rem Test double for claude. Comments are ASCII only on purpose (cmd.exe may misread other bytes).
rem Env: PCOPT_FAKE_STDIN = file to save the prompt read from stdin,
rem      PCOPT_FAKE_ARGS  = file to save the command line arguments,
rem      PCOPT_FAKE_REPORT = UTF-8 file printed as the answer.
echo %* > "%PCOPT_FAKE_ARGS%"
findstr "^" > "%PCOPT_FAKE_STDIN%"
type "%PCOPT_FAKE_REPORT%"
exit /b 0
