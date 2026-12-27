// OPENMW_ANDROID_GL4ES_SHADER_CACHE
// Converted shader sources, kept in one file between sessions. Used by the GL thread only.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <dlfcn.h>
#include <fcntl.h>
#include <link.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#include "../glx/hardext.h"
#include "envvars.h"
#include "init.h"
#include "logs.h"
#include "shader.h"
#include "shaderconv.h"

#define MAX_FILE (16<<20)
#define MAX_START (12<<20)  // a larger file is started anew, so that old records cannot fill it for good

typedef struct {
    char    magic[8];
    uint8_t build[24];      // GNU build id of this library
} header_t;

typedef struct {
    uint64_t hash;          // of everything behind this field
    uint64_t key;
    uint32_t source;        // length of the unconverted text
    uint32_t text;          // length of the converted text, which follows with its final 0
    shaderconv_need_t need;
} record_t;

typedef struct {
    uint64_t key;
    off_t    offset;
    uint32_t source, text;
} entry_t;

static header_t header = {.magic = "GL4ESSC2"};
static int      fd = -1;
static off_t    file_end = 0;
static entry_t *entries = NULL;
static int      count = 0, capacity = 0;

static uint64_t mix(uint64_t h, const void *data, size_t n) {
    const uint8_t *p = (const uint8_t*)data;
    uint64_t w;
    for (; n>=8; n-=8, p+=8) {
        memcpy(&w, p, 8);
        h = (h^w)*0x9E3779B97F4A7C15ull;
        h ^= h>>32;
    }
    w = n;
    memcpy((uint8_t*)&w+1, p, n);
    h = (h^w)*0x9E3779B97F4A7C15ull;
    return h^(h>>29);
}

static size_t record_size(uint32_t text) {
    return (sizeof(record_t) + text + 1 + 7) & ~(size_t)7;
}

static uint64_t record_hash(const record_t *r) {
    return mix(1, (const char*)r + sizeof(r->hash), record_size(r->text) - sizeof(r->hash));
}

static int read_build_id(void) {
    Dl_info info;
    if (!dladdr(&header, &info) || !info.dli_fbase)
        return 0;
    const char *base = (const char*)info.dli_fbase;
    const ElfW(Ehdr) *elf = (const ElfW(Ehdr)*)base;
    const ElfW(Phdr) *segment = (const ElfW(Phdr)*)(base + elf->e_phoff);
    for (int i=0; i<elf->e_phnum; ++i) {
        if (segment[i].p_type!=PT_NOTE)
            continue;
        const char *p = base + segment[i].p_vaddr, *end = p + segment[i].p_memsz;
        while (p+sizeof(ElfW(Nhdr))<=end) {
            const ElfW(Nhdr) *note = (const ElfW(Nhdr)*)p;
            const char *name = p + sizeof(*note), *id = name + ((note->n_namesz+3)&~3u);
            if (note->n_type==NT_GNU_BUILD_ID && note->n_namesz==4 && !memcmp(name, "GNU", 4)) {
                memcpy(header.build, id, note->n_descsz<sizeof(header.build)?note->n_descsz:sizeof(header.build));
                return 1;
            }
            p = id + ((note->n_descsz+3)&~3u);
        }
    }
    return 0;
}

static void close_cache(void) {
    if (fd>=0)
        close(fd);
    fd = -1;
    count = 0;
}

// Returns NULL if the record is damaged.
static record_t *read_record(off_t offset, uint32_t text) {
    size_t size = record_size(text);
    record_t *r = (record_t*)malloc(size);
    if (r && (pread(fd, r, size, offset)!=(ssize_t)size || r->text!=text || record_hash(r)!=r->hash)) {
        free(r);
        r = NULL;
    }
    return r;
}

static int add_entry(const record_t *r, off_t offset) {
    if (count==capacity) {
        entry_t *larger = (entry_t*)realloc(entries, (capacity+256)*sizeof(entry_t));
        if (!larger)
            return 0;
        entries = larger;
        capacity += 256;
    }
    entries[count++] = (entry_t){r->key, offset, r->source, r->text};
    return 1;
}

static void open_cache(void) {
    const char *folder = GetEnvVar("LIBGL_SHADERCACHE");
    if (!folder || folder[0]!='/' || !read_build_id())
        return;
    char path[4096];
    if (snprintf(path, sizeof(path), "%s/gl4es.shadercache", folder)>=(int)sizeof(path))
        return;
    fd = open(path, O_RDWR|O_CREAT|O_CLOEXEC, 0600);
    struct stat st;
    // a second process runs without the cache
    if (fd<0 || flock(fd, LOCK_EX|LOCK_NB) || fstat(fd, &st)) {
        LOGD("shader cache: %s is not available\n", path);
        close_cache();
        return;
    }
    header_t found;
    file_end = 0;
    if (st.st_size<=MAX_START && pread(fd, &found, sizeof(found), 0)==sizeof(found) && !memcmp(&found, &header, sizeof(header))) {
        file_end = sizeof(header);
        record_t head;
        while (pread(fd, &head, sizeof(head), file_end)==sizeof(head) && head.text<st.st_size) {
            record_t *r = read_record(file_end, head.text);
            if (!r || !add_entry(r, file_end)) {
                free(r);
                break;
            }
            free(r);
            file_end += record_size(head.text);
        }
    }
    // cuts off a damaged tail, or everything that another build left
    if (ftruncate(fd, file_end) || (!file_end && pwrite(fd, &header, sizeof(header), 0)!=sizeof(header))) {
        close_cache();
        return;
    }
    if (!file_end)
        file_end = sizeof(header);
    LOGD("shader cache: %d shaders, %d KB\n", count, (int)(file_end>>10));
}

static void store(uint64_t key, size_t source, const char *text, const shaderconv_need_t *need) {
    size_t length = strlen(text), size = record_size(length);
    if (file_end+size>MAX_FILE)
        return;
    record_t *r = (record_t*)calloc(1, size);
    if (!r)
        return;
    r->key = key;
    r->source = source;
    r->text = length;
    r->need = *need;
    memcpy(r+1, text, length);
    r->hash = record_hash(r);
    if (pwrite(fd, r, size, file_end)!=(ssize_t)size) {
        if (ftruncate(fd, file_end)) {}     // the next start cuts it off otherwise
        close_cache();
    } else if (add_entry(r, file_end))
        file_end += size;
    free(r);
}

char *ConvertShaderCached(const char *source, int isVertex, shaderconv_need_t *need) {
    static int opened = 0;
    if (!opened) {
        opened = 1;
        open_cache();
    }
    if (fd<0 || globals4es.dbgshaderconv)
        return ConvertShader(source, isVertex, need);

    // everything the converter reads; the build id in the header stands for its code
    size_t length = strlen(source);
    uint64_t key = mix(2+isVertex, need, sizeof(*need));
    key = mix(key, &globals4es, sizeof(globals4es));
    key = mix(key, &hardext, sizeof(hardext));
    key = mix(key, source, length);

    for (int i=0; i<count; ++i) {
        if (entries[i].key!=key || entries[i].source!=length)
            continue;
        record_t *r = read_record(entries[i].offset, entries[i].text);
        if (!r) {
            close_cache();
            return ConvertShader(source, isVertex, need);
        }
        InitVertexAttribNames();
        *need = r->need;
        memmove(r, r+1, r->text+1);
        return (char*)r;
    }
    char *text = ConvertShader(source, isVertex, need);
    if (text)
        store(key, length, text, need);
    return text;
}
