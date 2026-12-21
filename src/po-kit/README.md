# PC 최적화 (윈도우판)

이 PC 의 저장 공간 · 메모리 · 성능을 매주 한 번 점검하고, 안전한 것만 휴지통으로 정리하는 에이전트입니다. 맥의 mac-optimizer 와 같은 틀이고, 윈도우 도구(작업 스케줄러 · PowerShell)로 짰습니다.

## 하는 일
- 매주 월요일 10:00 `run.ps1` 이 디스크 · 메모리 · CPU · 시작 프로그램 · 업데이트 · 백신 상태를 재고, Claude(`claude -p`)가 읽고 보고서를 씁니다.
- 매일 12:30 `tools\daily.ps1` 이 비용 없이 남은 공간 추세와 폴더별 크기를 기록하고, 공간이 부족해지거나 폴더 하나가 갑자기 커지면 무엇이 늘었는지와 함께 알립니다.
- 정리는 Claude 가 아니라 `tools\clean.ps1` 만 합니다. Claude 는 명령 도구를 받지 않고, 보고서 끝 「정리:」 블록에 적은 항목 이름만 `run.ps1` 이 골라 실행합니다.
- 지우는 것은 모두 휴지통으로 옮깁니다. 영구 삭제는 하지 않습니다. 휴지통을 비우기 전에는 공간이 돌아오지 않습니다(저장소 센스를 켜 두면 알아서 비웁니다).
- 절대 하지 않는 것: 문서 · 사진 · 코드 · 설정 파일 삭제, 토큰 · 비밀 파일 열기와 이동, 다른 프로그램 끄기, 업데이트 설치.

## 파일
| 파일 | 하는 일 |
|---|---|
| `run.ps1` | 주간 실행. `-Dry` 는 정리 블록을 기록만 함(Claude 는 한 번 부르므로 비용이 듭니다) |
| `prompt.md` | Claude 에게 주는 판단 기준 |
| `tools\clean.ps1` | 정리 도구. 항목: temp, npm, pnpm, docker, downloads, safe(temp · npm, 남은 공간이 20% 미만일 때만 pnpm 까지). `-n` 은 미리보기 |
| `tools\daily.ps1` · `history.ps1` | 매일 추세 기록과 경보. `state\ISSUE.md` 의 「## 논의 메모」 절은 매일 다시 써도 남기고 닫을 때 `issues.log` 로 옮김 |
| `tools\sizes.ps1` · `sizes-diff.ps1` | 폴더별 크기 기록(`state\sizes\<날짜>.tsv`)과 늘어난 곳 알림, 두 날 비교(`-Dry` 는 재기만 하고 기록 안 함) |
| `tools\worktrees.ps1` | 다 쓴 git 작업 폴더를 찾아 보고만 함(지우지 않음). 실행 전체 1시간 상한(PC 가 잠든 시간도 셈), 시간 안에 다 못 잰 크기는 「못 잼(○GB 이상)」으로 쓰고 지난 값을 붙임 |
| `tools\lib.ps1` | 위 스크립트들이 같이 쓰는 함수 |
| `install.ps1` | 설치 · 갱신 · 해제 |
| `test\ci.ps1` | 자동 시험(GitHub Actions) |

## 설치
PowerShell 에서 이 폴더로 가서 먼저 미리보기를 봅니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -n
```

괜찮으면 설치합니다. 관리자 권한은 필요 없습니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

설치 위치는 `%USERPROFILE%\Agents\pc-optimizer` 이고, 작업 스케줄러 `\pc-optimizer\` 아래에 weekly · daily 가 등록됩니다. 주간 Claude 점검 없이 매일 추세만 쓰려면 `-Skip weekly` 를 붙입니다.

설치 직후 한 번 시험합니다(Claude 를 한 번 부르므로 비용이 듭니다).

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Agents\pc-optimizer\run.ps1" -Dry
```

보고서는 설치 위치의 `reports\<날짜>-dry.md` 에 생깁니다.

## 이 PC 에 맞게 고치는 곳
- `tools\clean.ps1` 맨 위 `$Protect`: 사용자 폴더 바로 아래의 토큰 · 비밀 파일 이름. 여기 적은 이름은 어느 항목에서도 옮기지 않고 Claude 에게도 알립니다.
- `tools\clean.ps1` 맨 위 `$EnableDownloads`: 다운로드 폴더 정리는 기본 꺼짐입니다. 30일 넘은 파일을 휴지통으로 옮기려면 `$true` 로 바꿉니다.
- `tools\sizes.ps1` 맨 위 `$GrowGB` · `$Grow7GB` · `$DockerGB`: 폴더 하나가 하루 · 3~7일에 얼마나 늘면 알릴지(기본 3 · 5GB), Docker 안 쓰는 볼륨 기준(기본 5GB). 재는 폴더를 바꾸려면 `state\sizes-roots.txt` 를 만듭니다(한 줄에 `묶음 이름<탭>경로<탭>뺄 이름`, 자세한 꼴은 `tools\sizes.ps1` 머리 주석).
- 갱신(`install.ps1` 다시 실행)하면 바뀐 파일은 `state\backup\<시각>\` 에 먼저 복사해 둡니다. 거기서 고친 줄을 새 파일에 다시 얹습니다.

## 되돌리기
- 작업 빼기: `install.ps1 -Uninstall` (설치 폴더와 보고서는 남깁니다).
- 잘못 옮겨진 파일은 휴지통에서 복원합니다.
- 설치 폴더를 지우려면 탐색기에서 휴지통으로 옮깁니다.

## 알아둘 점
- 사람 계정으로 로그인해 있을 때만 돕니다(휴지통 이동이 서비스 계정에서는 안 됩니다). PC 가 꺼져 있었으면 켜진 뒤 돕니다.
- 알림은 BurntToast 모듈이 있을 때만 뜨고, 없으면 로그와 보고서에만 남습니다.
- 윈도우 10 이상, Windows PowerShell 5.1 또는 PowerShell 7 에서 돕니다.
