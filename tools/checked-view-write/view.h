/* Metadata only until every mount and fixed endpoint has passed. No permission
 * decision can be made from the diagnostic frame. */
#include <limits.h>
#include <linux/stat.h>
#define BIT(i) (1u << (i))
#define DEFERRED BIT(24)

struct view_id { unsigned long long dev, ino; };
enum { MISSING, LOOKUP, TYPE, INODE, OWNER_MODE, FLAGS_UNAVAILABLE, WRITABLE, ID_UNAVAILABLE,
       TABLE_UNREADABLE, TABLE_INVALID, NO_RECORD, STACKED, WRONG_ID, OPTIONS, DESCENDANTS,
       MASK_SOURCE, BACKING };
enum { TREE_STAT, TREE_SOCKET, TREE_UNREADABLE, TREE_LINK, TREE_LIMIT, TREE_READ };
struct cover { const char *path; int required, verified; };
static struct cover covers[] = {
    {"/sys",1,0}, {"/run/systemd/incoming",1,0}, {"/run/credentials",0,0},
    {"/run/user",0,0}, {"/dev/hugepages",0,0}, {"/dev/mqueue",0,0}
};
enum { NM = 7, NE = 8, NT = 5 };
struct findings { unsigned field[NM+NE+NT]; };

static unsigned mount_record(FILE *f,const char *path,unsigned long long wanted,int mask) {
    char line[8192],point[4096],root[4096],options[256],fstype[64];
    unsigned long long id;
    unsigned problems=0,count=0,exact=0;
    size_t n=strlen(path);
    while (fgets(line,sizeof line,f)) {
        char *separator=strstr(line," - ");
        if (++count>4096 || !strchr(line,'\n') || !separator ||
            sscanf(line,"%llu %*s %*s %4095s %4095s %255s",&id,root,point,options)!=4 ||
            sscanf(separator+3,"%63s",fstype)!=1)
            return problems | BIT(TABLE_INVALID);
        if (mask && !strncmp(point,path,n) && point[n]=='/') problems |= BIT(DESCENDANTS);
        if (strcmp(point,path)) {
            if (wanted && id==wanted) problems |= BIT(WRONG_ID);
            continue;
        }
        if (++exact>1) problems |= BIT(STACKED);
        if (wanted && id!=wanted) problems |= BIT(WRONG_ID);
        if (strncmp(options,"ro,",3)) problems |= BIT(OPTIONS);
        if (mask && strcmp(root,"/systemd/inaccessible/dir")) problems |= BIT(MASK_SOURCE);
        if (mask && strcmp(fstype,"tmpfs")) problems |= BIT(BACKING);
    }
    if (ferror(f)) problems |= BIT(TABLE_UNREADABLE);
    if (!exact) problems |= BIT(NO_RECORD);
    return problems;
}

static unsigned attest(const char *path,struct view_id expected,int mask,int required,int *verified) {
    struct stat s;
    *verified=0;
    if (lstat(path,&s)) {
        if (errno==ENOENT) return required ? BIT(MISSING) : 0;
        return BIT(LOOKUP);
    }
    if (!S_ISDIR(s.st_mode)) return BIT(TYPE); /* never follow a substitute link */
    unsigned p=0;
    if (s.st_dev!=expected.dev || s.st_ino!=expected.ino) p |= BIT(INODE);
    if (mask && (s.st_uid || s.st_gid || (s.st_mode & 07777))) p |= BIT(OWNER_MODE);
    struct statvfs fs;
    if (statvfs(path,&fs)) p |= BIT(FLAGS_UNAVAILABLE);
    else if (!(fs.f_flag & ST_RDONLY)) p |= BIT(WRITABLE);
    struct statx sx={0};
    unsigned long long id=0;
    if (statx(AT_FDCWD,path,AT_SYMLINK_NOFOLLOW,STATX_MNT_ID,&sx) ||
        !(sx.stx_mask & STATX_MNT_ID) || !sx.stx_mnt_id) p |= BIT(ID_UNAVAILABLE);
    else id=sx.stx_mnt_id;
    FILE *f=fopen("/proc/self/mountinfo","r");
    if (!f) p |= BIT(TABLE_UNREADABLE);
    else {
        p |= mount_record(f,path,id,mask);
        fclose(f);
    }
    *verified=p==0;
    return p;
}

static unsigned visited;
static unsigned walk_view(const char *path,unsigned depth) {
    struct stat s;
    if (++visited>4096 || depth>64) return BIT(TREE_LIMIT);
    if (lstat(path,&s)) return BIT(TREE_STAT);
    if (S_ISSOCK(s.st_mode)) return BIT(TREE_SOCKET);
    if (S_ISLNK(s.st_mode)) {
        struct stat target;
        if (stat(path,&target)) return errno==ENOENT ? 0 : BIT(TREE_LINK);
        if (S_ISSOCK(target.st_mode)) return BIT(TREE_SOCKET);
        if (S_ISDIR(target.st_mode)) {
            char dest[32];
            if (strcmp(path,"/dev/fd") || readlink(path,dest,sizeof dest)!=13 ||
                memcmp(dest,"/proc/self/fd",13)) return BIT(TREE_LINK);
        }
        return 0;
    }
    if (!S_ISDIR(s.st_mode)) return 0;
    for (size_t i=0;i<sizeof covers/sizeof *covers;++i)
        if (covers[i].verified && !strcmp(path,covers[i].path)) return 0;
    DIR *dir=opendir(path);
    if (!dir) return BIT(TREE_UNREADABLE);
    unsigned problems=0;
    for (;;) {
        errno=0;
        struct dirent *e=readdir(dir);
        if (!e) {
            if (errno) problems |= BIT(TREE_READ);
            break;
        }
        if (!strcmp(e->d_name,".") || !strcmp(e->d_name,"..")) continue;
        char child[PATH_MAX];
        int len=snprintf(child,sizeof child,"%s/%s",path,e->d_name);
        if (len<0 || (size_t)len>=sizeof child) { problems |= BIT(TREE_LIMIT); break; }
        problems |= walk_view(child,depth+1);
        if (problems & BIT(TREE_LIMIT)) break;
    }
    if (closedir(dir)) problems |= BIT(TREE_READ);
    return problems;
}

static unsigned endpoint(const char *path,int beneath_mask) {
    struct stat s;
    if (!stat(path,&s)) return 1;
    return errno==ENOENT || (errno==EACCES && beneath_mask) ? 0 : 2;
}

static void reject_view(const struct findings *r) {
    char frame[5+9*(NM+NE+NT)+2]="PBV1";
    size_t len=4;
    for (size_t i=0;i<NM+NE+NT;i++) {
        if (snprintf(frame+len,sizeof frame-len," %08x",r->field[i])!=9) stop("VIEW_FRAME");
        len+=9;
    }
    frame[len++]='\n';
    /* A short or failed report is still a refusal. Never emit a second frame. */
    ssize_t written=write(STDOUT_FILENO,frame,len);
    _exit(written==(ssize_t)len ? 1 : 2);
}

static void host_view(void) {
    unsigned long long net,mnt;
    struct view_id mask,seed;
    FILE *f=fopen("/boundary","r");
    if (!f || fscanf(f,"%llu %llu %llu %llu %llu %llu",&net,&mnt,&mask.dev,&mask.ino,
                     &seed.dev,&seed.ino)!=6 || fgetc(f)!=EOF) stop("MASK_REFERENCE");
    fclose(f);
    struct findings r={0};
    int seeded=0;
    r.field[0]=attest("/run/systemd",seed,0,1,&seeded);
    for (unsigned i=0;i<NM-1;i++) {
        struct cover *c=&covers[i];
        r.field[1+i]=!seeded && i==1 ? DEFERRED : attest(c->path,mask,1,c->required,&c->verified);
    }
    static const char *fixed[NE]={"/dev/log","/run/dbus/system_bus_socket","/run/systemd/private",
        "/run/systemd/journal/socket","/run/containerd/containerd.sock","/run/docker.sock",
        "/etc/resolv.conf","/sys/class/net"};
    for (unsigned i=0;i<NE;i++) {
        if ((!seeded && (i==0 || i==2 || i==3)) || (i==7 && !covers[0].verified))
            r.field[NM+i]=DEFERRED;
        else r.field[NM+i]=endpoint(fixed[i],i==7 && covers[0].verified);
    }
    int safe=1;
    for (unsigned i=0;i<NM+NE;i++) if (r.field[i]) safe=0;
    static const char *trees[NT]={"/run","/dev","/tmp","/var/tmp","/work"};
    for (unsigned i=0;i<NT;i++) r.field[NM+NE+i]=safe ? walk_view(trees[i],0) : DEFERRED;
    for (unsigned i=0;i<NM+NE+NT;i++) if (r.field[i]) reject_view(&r);
}
