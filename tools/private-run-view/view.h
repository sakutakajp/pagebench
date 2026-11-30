/* Called before the handshake and before Chrome, in the unit's own mount namespace. */
#include <limits.h>
#include <linux/stat.h>

struct view_id { unsigned long long dev, ino; };

struct covered_dir { const char *path, *fault; int required, verified; };
static struct covered_dir covers[] = {
    {"/sys", "MASK_SYS", 1, 0},
    {"/run/systemd/incoming", "MASK_INCOMING", 1, 0},
    {"/run/credentials", "MASK_CREDENTIALS", 0, 0},
    {"/run/user", "MASK_USER", 0, 0},
    {"/dev/hugepages", "MASK_HUGEPAGES", 0, 0},
    {"/dev/mqueue", "MASK_MQUEUE", 0, 0}
};

static int same_inode(const struct stat *s, struct view_id id) {
    return s->st_dev == id.dev && s->st_ino == id.ino && S_ISDIR(s->st_mode);
}

/* Match the visible kernel mount by ID. No relying on longest-path guessing or EACCES.
 * For the system manager mask, also exclude stacked/descendant mounts at this leaf. */
static int mount_record(FILE *f, const char *path, unsigned long long wanted, int mask) {
    char line[8192], point[4096], root[4096], options[256];
    unsigned long long id;
    size_t n = strlen(path);
    unsigned int count = 0, exact = 0;
    while (fgets(line, sizeof line, f)) {
        if (++count > 4096 || !strchr(line, '\n') ||
            sscanf(line, "%llu %*s %*s %4095s %4095s %255s", &id, root, point, options) != 4)
            return 0;
        if (mask && !strncmp(point, path, n) && point[n] == '/') return 0;
        if (strcmp(point, path)) {
            if (id == wanted) return 0;
            continue;
        }
        if (++exact != 1 || id != wanted || strncmp(options, "ro,", 3)) return 0;
        if (mask && (strcmp(root, "/systemd/inaccessible/dir") || !strstr(line," - tmpfs ")))
            return 0;
    }
    return !ferror(f) && exact == 1;
}

static int attest_mount(const char *path, const struct stat *s, struct view_id id, int mask) {
    struct statvfs fs;
    struct statx sx = {0};
    if (!same_inode(s,id) || (mask && (s->st_uid || s->st_gid || (s->st_mode & 07777))) ||
        statvfs(path, &fs) || !(fs.f_flag & ST_RDONLY) ||
        statx(AT_FDCWD, path, AT_SYMLINK_NOFOLLOW, STATX_MNT_ID, &sx) ||
        !(sx.stx_mask & STATX_MNT_ID)) return 0;
    FILE *f = fopen("/proc/self/mountinfo", "r");
    if (!f) return 0;
    int ok = mount_record(f, path, sx.stx_mnt_id, mask);
    fclose(f);
    return ok;
}

static unsigned int visited;
static void walk_view(const char *path, unsigned int depth) {
    struct stat s;
    if (++visited > 4096 || depth > 64) stop("WALK_LIMIT");
    if (lstat(path, &s)) stop("WALK_STAT");
    if (S_ISSOCK(s.st_mode)) stop("WALK_SOCKET");
    if (S_ISLNK(s.st_mode)) {
        struct stat target;
        if (stat(path, &target)) {
            if (errno != ENOENT) stop("WALK_LINK");
        } else if (S_ISSOCK(target.st_mode)) stop("WALK_SOCKET");
        else if (S_ISDIR(target.st_mode)) {
            char dest[32];
            ssize_t n = readlink(path, dest, sizeof dest);
            if (strcmp(path, "/dev/fd") || n != 13 || memcmp(dest, "/proc/self/fd", 13))
                stop("WALK_LINK");
        }
        return;
    }
    if (!S_ISDIR(s.st_mode)) return;
    for (size_t i = 0; i < sizeof covers / sizeof *covers; ++i)
        if (covers[i].verified && !strcmp(path, covers[i].path)) return;
    DIR *dir = opendir(path);
    if (!dir) stop("WALK_UNREADABLE");
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) {
            if (errno) stop("WALK_ERROR");
            break;
        }
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        char child[PATH_MAX];
        int size = snprintf(child, sizeof child, "%s/%s", path, entry->d_name);
        if (size < 0 || (size_t)size >= sizeof child) stop("WALK_LIMIT");
        walk_view(child, depth + 1);
    }
    if (closedir(dir)) stop("WALK_ERROR");
}

static void host_view(void) {
    unsigned long long net, mnt;
    struct view_id mask, seed;
    struct stat s;
    FILE *f = fopen("/boundary", "r");
    if (!f || fscanf(f, "%llu %llu %llu %llu %llu %llu", &net, &mnt,
                     &mask.dev, &mask.ino, &seed.dev, &seed.ino) != 6 || fgetc(f) != EOF)
        stop("MASK_REFERENCE");
    fclose(f);
    if (lstat("/run/systemd", &s) || !attest_mount("/run/systemd", &s, seed, 0))
        stop("RUN_SEED");
    for (size_t i = 0; i < sizeof covers / sizeof *covers; ++i) {
        struct covered_dir *c = &covers[i];
        if (lstat(c->path, &s)) {
            if (c->required || errno != ENOENT) stop(c->fault);
            continue;
        }
        if (!attest_mount(c->path, &s, mask, 1)) stop(c->fault);
        c->verified = 1;
    }
    static const struct { const char *path, *fault; } endpoints[] = {
        {"/dev/log","FIX_DEVLOG"}, {"/run/dbus/system_bus_socket","FIX_DBUS"},
        {"/run/systemd/private","FIX_MANAGER"}, {"/run/systemd/journal/socket","FIX_JOURNAL"},
        {"/run/containerd/containerd.sock","FIX_CONTAINER"}, {"/run/docker.sock","FIX_DOCKER"},
        {"/etc/resolv.conf","FIX_RESOLVER"}, {"/sys/class/net","FIX_SYSNET"}
    };
    for (size_t i = 0; i < sizeof endpoints / sizeof *endpoints; ++i) {
        if (stat(endpoints[i].path, &s) == 0) stop(endpoints[i].fault);
        if (errno == ENOENT) continue;
        if (errno == EACCES && !strcmp(endpoints[i].path,"/sys/class/net") && covers[0].verified)
            continue;
        stop(endpoints[i].fault);
    }
    const char *trees[] = {"/run","/dev","/tmp","/var/tmp","/work"};
    for (size_t i = 0; i < sizeof trees / sizeof *trees; ++i) walk_view(trees[i], 0);
}
