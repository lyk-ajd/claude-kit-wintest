// vm-copy: 아이폰 음성 메모(iCloud 로 이 맥에 내려온 것)를 업무 비서의 받는 칸으로 "복사만" 하는 실행 파일.
//   launchd(voicememo.plist)가 1분마다 이것 하나만 실행한다. 사람은 "전체 디스크 접근 권한"을 이 파일에만 준다.
//   권한을 받는 파일이라 일부러 좁게 만든다:
//   - 다른 프로그램 · 스크립트를 실행하지 않는다. 인자 · 환경 변수를 읽지 않는다(경로는 계정 홈에서 정해진 곳만).
//   - 읽는 곳: 음성 메모 녹음 폴더의 .m4a · .qta 보통 파일과 그 목록 DB(읽기 전용으로 열지만 sqlite 가 옆 -shm 공유 파일은 건드릴 수 있음).
//   - install.sh 가 hardened runtime(codesign -o runtime)으로 서명한다: 다른 프로그램이 DYLD_INSERT_LIBRARIES · 디버거로
//     이 프로세스에 코드를 끼워 넣지 못하게(그러지 않으면 권한을 통째로 빌려 씀). 파일을 바꾸면 macOS 가 권한을 풀어 준다.
//   - 쓰는 곳: ~/Agents/voice-archive/state 의 vm-stage/(복사본), vm-copied.txt(복사한 이름), vm-status(상태 한 줄),
//     vm-since(없을 때 지금 시각), vm-recopy/(다시 복사한 이름의 표시 파일을 지우기만).
//     가는 길의 폴더 · 파일이 바로가기(심볼릭 링크)나 다른 곳에 걸린 파일(hard link)이면 쓰지 않는다(권한을 빌려 다른 곳에 쓰지 못하게).
//   받아쓰기 · 바꾸기(.qta) · 옮기기는 권한 없는 tools/fetch-voicememos.sh 가 run.sh process 안에서 한다.
// 설치 시각(state/vm-since) 전 녹음(DB 녹음 시각, 없으면 파일 시각)은 언제 내려오든 "본 것"으로만 적고 복사하지 않는다.
// 복사본을 소리로 못 읽으면 fetch-voicememos.sh 가 state/vm-recopy/<이름>(그때 원본 시각)을 남긴다. 원본 시각이 그와
// 달라지면(녹음이 이어졌거나 다 받음) 한 번 더 복사하고 표시를 지운다. 같으면 그대로 둔다(고친 녹음을 두 번 처리하지 않게).
// 원본은 건드리지 않는다(iCloud 로 아이폰과 이어져 있어 지우면 아이폰에서도 사라짐).
// 만들기: cc -O2 -o bin/voice-archive-vmcopy lib/vm-copy.c -lsqlite3 (시험판은 -DVM_TEST, VM_TEST_HOME 을 홈으로 씀)
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <math.h>
#include <pwd.h>
#include <sqlite3.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define STABLE 60    // 크기 · 시각이 이 초만큼 그대로여야 다 받은 파일로 본다
#define MAXNAME 200
#define CF_EPOCH 978307200.0  // 2001-01-01 UTC (음성 메모 DB 의 날짜 기준)

static const char *SRC_NEW = "Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings";
static const char *SRC_OLD = "Library/Containers/com.apple.VoiceMemos/Data/Library/Application Support/Recordings";
static int statefd = -1;

typedef struct { char **name; double *when; char *gone; size_t n, cap; } list_t;

static void add(list_t *l, const char *s, double when, char gone) {
  if (l->n == l->cap) {
    l->cap = l->cap ? l->cap * 2 : 256;
    l->name = realloc(l->name, l->cap * sizeof *l->name);
    l->when = realloc(l->when, l->cap * sizeof *l->when);
    l->gone = realloc(l->gone, l->cap);
    if (!l->name || !l->when || !l->gone) exit(2);
  }
  l->name[l->n] = strdup(s); l->when[l->n] = when; l->gone[l->n] = gone;
  if (!l->name[l->n]) exit(2);
  l->n++;
}

static long find(const list_t *l, const char *s) {
  for (size_t i = 0; i < l->n; i++) if (strcmp(l->name[i], s) == 0) return (long)i;
  return -1;
}

// base 아래 rel 을 한 칸씩 바로가기 없이 연다. mk 면 없는 칸을 만든다(0700). 실패하면 -1, errno 그대로.
static int open_chain(int base, const char *rel, int mk) {
  char buf[PATH_MAX]; strlcpy(buf, rel, sizeof buf);
  int fd = dup(base);
  if (fd < 0) return -1;
  char *save = NULL;
  for (char *p = strtok_r(buf, "/", &save); p; p = strtok_r(NULL, "/", &save)) {
    int nfd = openat(fd, p, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (nfd < 0 && errno == ENOENT && mk && (mkdirat(fd, p, 0700) == 0 || errno == EEXIST))
      nfd = openat(fd, p, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    int e = errno; close(fd); errno = e;
    if (nfd < 0) return -1;
    fd = nfd;
  }
  return fd;
}

// state 안 파일을 새로 쓴다: 임시 이름을 지우고 O_EXCL 로 만든 뒤 바꿔 넣는다(바로가기 · 걸린 파일을 따라가지 않게).
static int put_file(int dirfd, const char *name, const char *body) {
  char tmp[MAXNAME + 16]; snprintf(tmp, sizeof tmp, ".%s.tmp", name);
  unlinkat(dirfd, tmp, 0);
  int fd = openat(dirfd, tmp, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
  if (fd < 0) return -1;
  size_t len = strlen(body); int ok = write(fd, body, len) == (ssize_t)len;
  if (close(fd)) ok = 0;
  if (!ok || renameat(dirfd, tmp, dirfd, name)) { unlinkat(dirfd, tmp, 0); return -1; }
  return 0;
}

static void status(const char *fmt, ...) {
  char line[256], out[300]; va_list ap;
  va_start(ap, fmt); vsnprintf(line, sizeof line, fmt, ap); va_end(ap);
  snprintf(out, sizeof out, "%ld %s\n", (long)time(NULL), line);
  put_file(statefd, "vm-status", out);
}

// 연 파일이 다른 곳에 걸린 파일(hard link)이 아닌 보통 파일인지
static int plain(int fd) {
  struct stat st;
  return fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_nlink == 1;
}

// state/vm-copied.txt 를 읽는다. 없으면 0, 있으면 1, 못 읽으면 -1.
static int load_copied(list_t *l) {
  int fd = openat(statefd, "vm-copied.txt", O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
  if (fd < 0) return errno == ENOENT ? 0 : -1;
  struct stat st;
  if (!plain(fd) || fstat(fd, &st) || st.st_size > 16 * 1024 * 1024) { close(fd); return -1; }
  char *buf = malloc((size_t)st.st_size + 1); if (!buf) exit(2);
  ssize_t got = 0, r;
  while (got < st.st_size && (r = read(fd, buf + got, (size_t)(st.st_size - got))) > 0) got += r;
  close(fd); buf[got] = 0;
  char *save = NULL;
  for (char *p = strtok_r(buf, "\n", &save); p; p = strtok_r(NULL, "\n", &save)) add(l, p, NAN, 0);
  free(buf);
  return 1;
}

// state 안 작은 숫자 파일(초). 없거나 이상하면 0.
static long read_num(int dirfd, const char *name) {
  int fd = openat(dirfd, name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
  if (fd < 0) return 0;
  if (!plain(fd)) { close(fd); return 0; }
  char b[32] = {0}; ssize_t r = read(fd, b, sizeof b - 1); close(fd);
  return r > 0 ? strtol(b, NULL, 10) : 0;
}

// state/vm-since: 설치 시각(초). install.sh 가 처음 한 번 적고, 없으면 여기서 지금 시각으로 적는다.
static long load_since(time_t now) {
  long v = read_num(statefd, "vm-since");
  if (v > 0) return v;
  char b[32]; snprintf(b, sizeof b, "%ld\n", (long)now);
  put_file(statefd, "vm-since", b);
  return (long)now;
}

// 음성 메모 목록 DB: 녹음 시각(ZDATE)과 "최근 삭제됨"(ZEVICTIONDATE). 꼴이 다르거나 못 열면 1(그러면 파일만 보고 다 복사).
static int load_db(const char *dbpath, list_t *db) {
  sqlite3 *h = NULL; sqlite3_stmt *q = NULL;
  if (sqlite3_open_v2(dbpath, &h, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK) { sqlite3_close(h); return 1; }
  sqlite3_busy_timeout(h, 2000);
  int with_gone = 1;
  if (sqlite3_prepare_v2(h, "SELECT ZPATH, ZDATE, ZEVICTIONDATE FROM ZCLOUDRECORDING", -1, &q, NULL) != SQLITE_OK) {
    with_gone = 0;
    if (sqlite3_prepare_v2(h, "SELECT ZPATH, ZDATE, NULL FROM ZCLOUDRECORDING", -1, &q, NULL) != SQLITE_OK) { sqlite3_close(h); return 1; }
  }
  int rc;
  while ((rc = sqlite3_step(q)) == SQLITE_ROW) {
    const char *p = (const char *)sqlite3_column_text(q, 0);
    if (!p || !*p) continue;
    const char *b = strrchr(p, '/'); b = b ? b + 1 : p;
    double when = sqlite3_column_type(q, 1) == SQLITE_NULL ? NAN : sqlite3_column_double(q, 1) + CF_EPOCH;
    add(db, b, when, (char)(with_gone && sqlite3_column_type(q, 2) != SQLITE_NULL));
  }
  sqlite3_finalize(q); sqlite3_close(h);
  return rc == SQLITE_DONE ? (with_gone ? 0 : 2) : 1;
}

static int copy_one(int srcfd, int stagefd, const char *nm) {
  char tmp[MAXNAME + 16]; snprintf(tmp, sizeof tmp, ".tmp-%s", nm);
  int in = openat(srcfd, nm, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
  if (in < 0) return -1;
  struct stat st;
  if (fstat(in, &st) || !S_ISREG(st.st_mode)) { close(in); return -1; }
  unlinkat(stagefd, tmp, 0);
  int out = openat(stagefd, tmp, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
  if (out < 0) { close(in); return -1; }
  static char buf[1 << 16]; ssize_t r; int ok = 1;
  while (ok && (r = read(in, buf, sizeof buf)) != 0) {
    if (r < 0) { if (errno != EINTR) ok = 0; continue; }
    for (ssize_t off = 0; off < r;) {
      ssize_t w = write(out, buf + off, (size_t)(r - off));
      if (w < 0) { if (errno == EINTR) continue; ok = 0; break; }
      off += w;
    }
  }
  struct timespec ts[2] = { st.st_atimespec, st.st_mtimespec };
  if (ok) futimens(out, ts);
  if (close(out)) ok = 0;
  close(in);
  if (!ok || renameat(stagefd, tmp, stagefd, nm)) { unlinkat(stagefd, tmp, 0); return -1; }
  return 0;
}

int main(void) {
  umask(077);
  struct passwd *pw = getpwuid(getuid());
  if (!pw || !pw->pw_dir) return 2;
  const char *home = pw->pw_dir;
#ifdef VM_TEST
  const char *th = getenv("VM_TEST_HOME");
  if (th && *th) home = th;
#endif
  int hfd = open(home, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
  if (hfd < 0) return 2;
  statefd = open_chain(hfd, "Agents/voice-archive/state", 1);
  if (statefd < 0) return 2;
  int stagefd = open_chain(statefd, "vm-stage", 1);
  if (stagefd < 0) { status("err stage %d", errno); return 2; }

  // 녹음 폴더: 소노마 이후 자리, 없으면 옛 자리
  const char *rel = SRC_NEW;
  int srcfd = open_chain(hfd, SRC_NEW, 0), e1 = errno, e2 = 0;
  if (srcfd < 0 && e1 == ENOENT) {
    srcfd = open_chain(hfd, SRC_OLD, 0); e2 = errno;
    if (srcfd >= 0) rel = SRC_OLD;
  }
  if (srcfd < 0) {
    int perm = e1 == EPERM || e1 == EACCES || e2 == EPERM || e2 == EACCES;
    if (perm) status("noperm");
    else if (e1 == ENOENT && (e2 == ENOENT || e2 == 0)) status("nodir");
    else status("err src %d", e1);
    return 0;
  }
  DIR *d = fdopendir(dup(srcfd));
  if (!d) { status(errno == EPERM || errno == EACCES ? "noperm" : "err list %d", errno); return 0; }

  list_t copied = {0}, db = {0};
  if (load_copied(&copied) < 0) { status("err copied list"); return 2; }  // 목록을 못 읽은 채 돌면 다 다시 복사함
  // 목록 DB 는 sqlite 가 경로로 열어서, 그 전에 DB 와 딸린 -wal · -shm 이 바로가기가 아닌 보통 파일인지 본다
  int dbstate = 1;  // 0 다 앎, 2 삭제 표시 모름, 1 DB 못 씀
  {
    struct stat ds; int okdb = fstatat(srcfd, "CloudRecordings.db", &ds, AT_SYMLINK_NOFOLLOW) == 0 && S_ISREG(ds.st_mode);
    const char *side[] = { "CloudRecordings.db-wal", "CloudRecordings.db-shm" };
    for (int i = 0; okdb && i < 2; i++)
      if (fstatat(srcfd, side[i], &ds, AT_SYMLINK_NOFOLLOW) == 0 && !S_ISREG(ds.st_mode)) okdb = 0;
    if (okdb) {
      char dbpath[PATH_MAX]; snprintf(dbpath, sizeof dbpath, "%s/%s/CloudRecordings.db", home, rel);
      dbstate = load_db(dbpath, &db);
    }
  }
  time_t now = time(NULL);
  long since = load_since(now);
  int refd = open_chain(statefd, "vm-recopy", 0);  // 없으면 -1

  int listfd = openat(statefd, "vm-copied.txt", O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
  if (listfd < 0) { status("err copied %d", errno); return 2; }
  if (!plain(listfd)) { close(listfd); status("err copied link"); return 2; }
  int ncopy = 0, nbase = 0, nfail = 0, ngone = 0, nre = 0, rerr = 0;
  for (;;) {
    errno = 0;  // 안에서 부른 다른 함수의 errno 가 readdir 오류로 읽히지 않게 매번
    struct dirent *ent = readdir(d);
    if (!ent) { rerr = errno; break; }
    const char *nm = ent->d_name;
    size_t len = strlen(nm);
    if (nm[0] == '.' || len < 5 || len > MAXNAME || strchr(nm, '\n')) continue;
    if (strcasecmp(nm + len - 4, ".m4a") && strcasecmp(nm + len - 4, ".qta")) continue;
    struct stat st;
    if (fstatat(srcfd, nm, &st, AT_SYMLINK_NOFOLLOW) || !S_ISREG(st.st_mode)) continue;
    int listed = find(&copied, nm) >= 0, again = 0;
    if (listed) {  // 복사한 것: 못 읽어 다시 복사해 달라는 표시가 있고 원본이 그 뒤 바뀌었을 때만 한 번 더
      if (refd < 0) continue;
      struct stat ms;
      if (fstatat(refd, nm, &ms, AT_SYMLINK_NOFOLLOW) || !S_ISREG(ms.st_mode)) continue;
      long was = read_num(refd, nm);
      if (was && was == (long)st.st_mtime) continue;  // 원본이 그대로: 다시 복사해도 같은 복사본
      again = 1;
    }
    long k = find(&db, nm);
    double when = k >= 0 ? db.when[k] : NAN;
    if (!listed) {
      // 설치 전 녹음은 본 것으로만(녹음 시각은 DB, 없으면 파일 시각). 첫 실행 뒤 늦게 내려온 예전 녹음도 같음
      double t = isnan(when) ? (double)st.st_mtime : when;
      if (t < (double)since) { dprintf(listfd, "%s\n", nm); add(&copied, nm, NAN, 0); nbase++; continue; }
    }
    if (st.st_size <= 0 || now - st.st_mtime < STABLE) continue;  // 아직 받는 중이거나 녹음 중
    if (k >= 0 && db.gone[k]) { ngone++; continue; }               // 최근 삭제됨(되살리면 그때 복사)
    if (copy_one(srcfd, stagefd, nm)) { nfail++; continue; }
    if (!isnan(when)) {  // 녹음 시각을 옆에 적어 둔다(파일 이름 시각은 시간대가 확실하지 않음)
      char side[MAXNAME + 16], body[32];
      snprintf(side, sizeof side, ".when-%s", nm); snprintf(body, sizeof body, "%ld\n", (long)when);
      put_file(stagefd, side, body);
    }
    if (again) { unlinkat(refd, nm, 0); nre++; }
    else { dprintf(listfd, "%s\n", nm); add(&copied, nm, NAN, 0); }
    ncopy++;
  }
  closedir(d); close(listfd);
  if (refd >= 0) close(refd);
  if (rerr == EPERM || rerr == EACCES) { status("noperm"); return 0; }
  const char *dbw = dbstate == 0 ? "" : dbstate == 2 ? " db-nogone" : " nodb";
  status("ok copied=%d again=%d fail=%d deleted=%d old=%d%s", ncopy, nre, nfail, ngone, nbase, dbw);
  return 0;
}
