// File chạy chính của app phải là binary (không phải script) thì macOS mới tính quyền cho "Hand Scroll"
// thay vì cho python. Python chạy làm tiến trình con nên được hưởng quyền đó.
#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;

int main(void) {
    int log = open(DIR "/handscroll.log", O_WRONLY | O_CREAT | O_TRUNC, 0600);
    dup2(log, 1);
    dup2(log, 2);
    char *argv[] = {DIR "/.venv/bin/python", "-u", DIR "/handscroll.py", 0};
    pid_t pid;
    int status;
    if (posix_spawn(&pid, argv[0], 0, 0, argv, environ)) return 1;
    waitpid(pid, &status, 0);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
