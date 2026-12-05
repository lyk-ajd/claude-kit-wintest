#!/usr/bin/env bash
# ci.ps1 이 부름: 꾸러미($1)를 시험 폴더($2)에 푼다(윈도우 경로를 Git Bash 경로로 바꿔서)
set -eu
tar -xzf "$(cygpath -u "$1")" -C "$(cygpath -u "$2")"
