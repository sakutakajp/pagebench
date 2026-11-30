#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <dirent.h>
#include <ftw.h>
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

static void stop(const char *label) {
    dprintf(1,"PB1 %s\n",label);
    _exit(1);
}

static int has_line(const char *key,const char *expected) {
    FILE *f=fopen("/proc/self/status","r");
    if (!f) return 0;
    char line[512],name[80],value[256];
    int match=0;
    while (fgets(line,sizeof line,f))
        if (sscanf(line,"%79[^:]: %255s",name,value)==2 && !strcmp(name,key))
            match=!strcmp(value,expected);
    fclose(f);
    return match;
}

static int pipes_ok(void) {
    struct stat a,b,c;
    if (fstat(0,&a)||fstat(1,&b)||fstat(2,&c)||
        !S_ISFIFO(a.st_mode)||!S_ISFIFO(b.st_mode)||!S_ISCHR(c.st_mode)||
        (a.st_dev==b.st_dev && a.st_ino==b.st_ino)) return 0;
    struct stat nil;
    if (stat("/dev/null",&nil)||c.st_rdev!=nil.st_rdev) return 0;
    for (int i=0;i<2;i++) {
        char name[32],link[128]={0};
        snprintf(name,sizeof name,"/proc/self/fd/%d",i);
        if (readlink(name,link,sizeof link-1)<0||strncmp(link,"pipe:[",6)||
            (fcntl(i,F_GETFL)&O_ACCMODE)!=(i?O_WRONLY:O_RDONLY)) return 0;
    }
    DIR *d=opendir("/proc/self/fd"); if (!d) return 0;
    struct dirent *e;
    int ok=1;
    while ((e=readdir(d))) {
        char *end; long n=strtol(e->d_name,&end,10);
        if (!*end && n>2 && n!=dirfd(d)) ok=0;
    }
    closedir(d);
    return ok;
}

static int unix_connect(const char *name,int abstract) {
    int s=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
    if (s<0) return -1;
    struct sockaddr_un a={.sun_family=AF_UNIX};
    size_t len=strlen(name);
    memcpy(a.sun_path+abstract,name,len);
    int rc=connect(s,(struct sockaddr *)&a,offsetof(struct sockaddr_un,sun_path)+len+1);
    int err=rc<0?errno:0;
    close(s); return err;
}

static unsigned int entries;
static int check_entry(const char *p,const struct stat *st,int type,struct FTW *walk) {
    (void)walk;
    if (++entries>4096 || type==FTW_NS || S_ISSOCK(st->st_mode)) return 1;
    if (type==FTW_DNR)
        return !((!strcmp(p,"/run/user")||!strcmp(p,"/dev/hugepages")||!strcmp(p,"/dev/mqueue"))
                 && st->st_uid==0 && (st->st_mode&0777)==0);
    if (S_ISLNK(st->st_mode)) {
        struct stat target;
        if (stat(p,&target)==0 && S_ISSOCK(target.st_mode)) return 1;
    }
    return 0;
}

static int tmpfs(const char *path) {
    FILE *f=fopen("/proc/self/mountinfo","r");
    if (!f) return 0;
    char *line=NULL; size_t size=0; int found=0;
    while (getline(&line,&size,f)>0) {
        char point[256];
        if (sscanf(line,"%*s %*s %*s %*s %255s",point)==1 && !strcmp(point,path)) {
            found=!!strstr(line," - tmpfs ");
        }
    }
    free(line);fclose(f);return found;
}

static int loopback_only(void) {
    FILE *f=fopen("/proc/self/net/dev","r");
    if (!f) return 0;
    char line[1024]; int count=0;
    while (fgets(line,sizeof line,f)) {
        char *colon=strchr(line,':');
        if (!colon) continue;
        char *name=line+strspn(line," \t");
        if (colon-name!=2 || strncmp(name,"lo",2)) {fclose(f);return 0;}
        count++;
    }
    fclose(f);return count==1;
}

static void inner_boundary(void) {
    if (getuid()<61184||getuid()>65519||getuid()!=geteuid()||!has_line("NoNewPrivs","1")||
        !has_line("Seccomp","2")) stop("IDENTITY");
    gid_t groups[4];
    int count=getgroups(4,groups);
    if (count<0||getgid()!=getuid()||getegid()!=getgid()) stop("IDENTITY");
    for (int i=0;i<count;i++) if (groups[i]!=getgid()) stop("IDENTITY");
    const char *names[]={"CapEff","CapPrm","CapInh","CapBnd","CapAmb"};
    for (size_t i=0;i<sizeof names/sizeof *names;i++)
        if (!has_line(names[i],"0000000000000000")) stop("CAPABILITIES");
    unsigned long long hostnet,hostmnt;
    FILE *f=fopen("/boundary","r"); struct stat net,mnt;
    if (!f||fscanf(f,"%llu %llu",&hostnet,&hostmnt)!=2) stop("NAMESPACE");
    fclose(f);
    if (stat("/proc/self/ns/net",&net)||stat("/proc/self/ns/mnt",&mnt)||
        net.st_ino==hostnet||mnt.st_ino==hostmnt||!loopback_only()) stop("NAMESPACE");
    struct statvfs root;
    if (statvfs("/",&root)||!(root.f_flag&ST_RDONLY)||
        access("/proc/1/root/.",F_OK)==0) stop("ROOT_VIEW");
    if (!tmpfs("/work")||!tmpfs("/dev/shm")||!tmpfs("/run")) stop("MOUNT_VIEW");
    const int families[]={AF_INET,AF_INET,AF_INET6,AF_INET6,AF_NETLINK,AF_PACKET};
    const int types[]={SOCK_STREAM,SOCK_DGRAM,SOCK_STREAM,SOCK_DGRAM,SOCK_RAW,SOCK_RAW};
    for (size_t i=0;i<sizeof families/sizeof *families;i++) {
        int fd=socket(families[i],types[i],0);
        if (fd>=0) {close(fd);stop("SOCKET_POLICY");}
        if (errno!=EAFNOSUPPORT && errno!=EPERM) stop("SOCKET_POLICY");
    }
    if (unix_connect("/tmp/pb-stock-isolation-canary.sock",0)!=ENOENT||
        unix_connect("pb-stock-isolation-canary",1)!=ECONNREFUSED) stop("HOST_UNIX");
    const char *hidden[]={"/dev/log","/run/dbus/system_bus_socket","/run/systemd/private",
        "/run/systemd/journal/socket","/run/containerd/containerd.sock","/run/docker.sock",
        "/run/credentials","/etc/resolv.conf","/sys/class/net"};
    for (size_t i=0;i<sizeof hidden/sizeof *hidden;i++)
        if (access(hidden[i],F_OK)==0) stop("HOST_VIEW");
    const char *trees[]={"/run","/dev","/tmp","/var/tmp","/work"};
    for (size_t i=0;i<sizeof trees/sizeof *trees;i++)
        if (nftw(trees[i],check_entry,8,FTW_PHYS)!=0) stop("HOST_VIEW");
    int fd=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0);
    struct sockaddr_un addr={.sun_family=AF_UNIX,.sun_path="/tmp/pb-local-ipc"};
    if (fd<0||bind(fd,(struct sockaddr *)&addr,sizeof addr)||listen(fd,1)||
        unix_connect(addr.sun_path,0)!=0) stop("PRIVATE_IPC");
    int client=accept4(fd,NULL,NULL,SOCK_CLOEXEC);
    if (client<0) stop("PRIVATE_IPC");
    close(client);close(fd);unlink(addr.sun_path);
}

int main(int argc,char **argv) {
    if (argc!=2 || !pipes_ok()) stop("DESCRIPTORS");
    if (!strcmp(argv[1],"--fd-control")) {
        char x;
        if (read(0,&x,1)!=1||x!='F') stop("FRAME");
        return write(1,"F",1)==1?0:1;
    }
    if (strcmp(argv[1],"--chrome")) stop("ARGUMENTS");
    inner_boundary();
    if (mkdir("/work/profile",0700)) stop("PROFILE");
    if (dup2(0,3)!=3||dup2(1,4)!=4) stop("DESCRIPTORS");
    if (write(4,"PB1 ISOLATED\n",13)!=13) return 1;
    char grant;
    if (read(3,&grant,1)!=1||grant!='G') return 1;
    if (dup2(2,0)!=0||dup2(2,1)!=1) return 1;
    char *args[]={"/opt/google/chrome/chrome","--headless=new","--remote-debugging-pipe",
        "--no-startup-window","--no-first-run","--no-default-browser-check","--lang=en-US",
        "--user-data-dir=/work/profile","--disable-background-networking",NULL};
    char *env[]={"PATH=/nonexistent","LANG=C","HOME=/work/profile","TMPDIR=/work",NULL};
    execve(args[0],args,env);
    return 1;
}
