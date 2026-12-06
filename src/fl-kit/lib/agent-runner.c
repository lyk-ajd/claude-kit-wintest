// agent-runner: launchd 가 실행하는 에이전트 전용 실행 파일.
// macOS 권한(전체 디스크 접근 등)을 /bin/zsh 전체가 아니라 "이 에이전트"에만 주기 위해 존재한다.
//   <에이전트>/bin/<이름>-runner <에이전트 폴더 안의 스크립트> [인자...]
// - 스크립트는 자기 에이전트 폴더 안의 것만 실행한다 (다른 용도로 권한을 빌려 쓰지 못하게).
// - exec 하지 않고 자식으로 실행한 뒤 기다린다: macOS 는 권한을 "책임 프로세스"(= 이 실행 파일) 기준으로
//   판단하므로, 자식 zsh·clean.sh 가 이 실행 파일에 준 권한을 그대로 쓴다.
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
extern char **environ;

int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "사용법: %s <스크립트> [인자...]\n", argv[0]); return 2; }
  char self[PATH_MAX], selfreal[PATH_MAX], home[PATH_MAX], script[PATH_MAX];
  uint32_t n = sizeof self;
  if (_NSGetExecutablePath(self, &n) != 0 || !realpath(self, selfreal)) return 2;
  // <에이전트>/bin/<runner> → <에이전트>
  strlcpy(home, dirname(dirname(selfreal)), sizeof home);
  if (!realpath(argv[1], script)) { perror(argv[1]); return 2; }
  size_t hl = strlen(home);
  if (strncmp(script, home, hl) != 0 || script[hl] != '/') {
    fprintf(stderr, "거부: 에이전트 폴더(%s) 밖의 스크립트 %s\n", home, script);
    return 2;
  }
  char **args = calloc(argc + 2, sizeof *args);
  args[0] = "/bin/zsh"; args[1] = script;
  for (int i = 2; i < argc; i++) args[i] = argv[i];
  setenv("AGENT_HOME", home, 1);
  pid_t pid;
  int rc = posix_spawn(&pid, "/bin/zsh", NULL, NULL, args, environ);
  if (rc != 0) { fprintf(stderr, "실행 실패: %s\n", strerror(rc)); return 2; }
  int st;
  while (waitpid(pid, &st, 0) < 0) {}
  return WIFEXITED(st) ? WEXITSTATUS(st) : 1;
}
