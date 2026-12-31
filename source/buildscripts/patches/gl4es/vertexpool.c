// OPENMW_ANDROID_GL4ES_VERTEX_POOL
#include "vertexpool.h"

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "../glx/hardext.h"
#include "envvars.h"
#include "gl4es.h"
#include "glstate.h"
#include "init.h"
#include "loader.h"
#include "logs.h"

#define MAP_WRITE           0x0002
#define MAP_FLUSH_EXPLICIT  0x0010
#define MAP_PERSISTENT      0x0040
#define MAP_COHERENT        0x0080

vertexpool_t vertexpool = {0};

static unsigned int frame = 1000;

static struct {
    int     es;         // 10*major+minor
    int     adreno;
    const char *extensions;
    void (APIENTRY_GLES *BufferStorage)(GLenum target, GLsizeiptr size, const void *data, GLbitfield flags);
    void* (APIENTRY_GLES *MapBufferRange)(GLenum target, GLintptr offset, GLsizeiptr length, GLbitfield access);
    void (APIENTRY_GLES *FlushMappedBufferRange)(GLenum target, GLintptr offset, GLsizeiptr length);
    void* (APIENTRY_GLES *FenceSync)(GLenum condition, GLbitfield flags);
    GLenum (APIENTRY_GLES *ClientWaitSync)(void *sync, GLbitfield flags, uint64_t timeout);
    void (APIENTRY_GLES *DeleteSync)(void *sync);
    void (APIENTRY_GLES *DrawElementsBaseVertex)(GLenum mode, GLsizei count, GLenum type, const void *indices, GLint base);
} driver;

static void* driver_proc(const char *name) {
    void *ret = proc_address(gles, name);
    if(!ret) {
        LOAD_EGL(eglGetProcAddress);
        ret = (void*)egl_eglGetProcAddress(name);
    }
    return ret;
}

// hardext comes from an ES2 test context, where some drivers hide what the game's context has.
static void driver_open(void) {
    LOAD_GLES(glGetString);
    const char *version = (const char*)gles_glGetString(GL_VERSION);
    const char *renderer = (const char*)gles_glGetString(GL_RENDERER);
    driver.extensions = (const char*)gles_glGetString(GL_EXTENSIONS);
    if(!driver.extensions) driver.extensions = "";
    driver.adreno = renderer && strstr(renderer, "Adreno");
    if(version && !strncmp(version, "OpenGL ES ", 10) && strlen(version)>=13)
        driver.es = (version[10]-'0')*10 + version[12]-'0';
    if(driver.es<30 || !strstr(driver.extensions, "GL_EXT_buffer_storage"))
        return;
    driver.BufferStorage = driver_proc("glBufferStorageEXT");
    driver.MapBufferRange = driver_proc("glMapBufferRange");
    driver.FlushMappedBufferRange = driver_proc("glFlushMappedBufferRange");
    driver.FenceSync = driver_proc("glFenceSync");
    driver.ClientWaitSync = driver_proc("glClientWaitSync");
    driver.DeleteSync = driver_proc("glDeleteSync");
    if(driver.es>=32)
        driver.DrawElementsBaseVertex = driver_proc("glDrawElementsBaseVertex");
    else if(strstr(driver.extensions, "GL_EXT_draw_elements_base_vertex"))
        driver.DrawElementsBaseVertex = driver_proc("glDrawElementsBaseVertexEXT");
    else if(strstr(driver.extensions, "GL_OES_draw_elements_base_vertex"))
        driver.DrawElementsBaseVertex = driver_proc("glDrawElementsBaseVertexOES");
}

// Only tested on Adreno, other GPUs need the variable set to 1.
static int wanted(const char *variable) {
    return globals4es.usevbo && hardext.esversion>1 && ReturnEnvVarIntDef(variable, driver.adreno);
}

static char* storage_open(GLenum target, GLuint *buffer, GLsizeiptr size, GLbitfield mode) {
    LOAD_GLES(glGenBuffers);
    LOAD_GLES(glGetError);
    for(int i=0; i<8 && gles_glGetError(); ++i);
    gles_glGenBuffers(1, buffer);
    bindBuffer(target, *buffer);
    driver.BufferStorage(target, size, NULL, MAP_WRITE | MAP_PERSISTENT | (mode&MAP_COHERENT));
    char *map = NULL;
    if(!gles_glGetError())
        map = driver.MapBufferRange(target, 0, size, MAP_WRITE | MAP_PERSISTENT | mode);
    if(!map) {
        for(int i=0; i<8 && gles_glGetError(); ++i);
        deleteSingleBuffer(*buffer);
    }
    return map;
}

void buffer_settle(glbuffer_t *buff) {
    if(!buff->stale)
        return;
    buff->stale = 0;
    buff->ring_lap = 0;
    LOAD_GLES(glBufferData);
    bindBuffer(GL_ARRAY_BUFFER, buff->real_buffer);
    gles_glBufferData(GL_ARRAY_BUFFER, buff->size, buff->data, buff->usage);
}

// Ring for vertex buffers that change in every frame
// A copy is used only while its segment is the current one. A segment gets a fence after the frame that left it,
// and the fence is waited for before the segment is written again.
#define RING_SEGMENTS       8
#define RING_SEGMENT_SIZE   (2*1024*1024)
// 16 arrays of one draw have to fit in fewer segments than there are
#define RING_MAX_BUFFER     (512*1024)
#define RING_HOT            2
#define RING_GAP            16
#define RING_COLD           32

static struct {
    char    *map;
    GLuint  buffer;
    unsigned int lap;   // counts the segments entered
    int     segment;
    GLsizeiptr head;
    int     lost;
    unsigned int unfenced;
    void    *fence[RING_SEGMENTS];
} ring = { .lap = 1 };

static void ring_open(void) {
    if(wanted("LIBGL_STREAMRING") && driver.BufferStorage && driver.MapBufferRange
        && driver.FenceSync && driver.ClientWaitSync && driver.DeleteSync)
        ring.map = storage_open(GL_ARRAY_BUFFER, &ring.buffer, RING_SEGMENTS*RING_SEGMENT_SIZE, MAP_COHERENT);
    SHUT_LOGD("Vertex stream ring %s\n", ring.map?"open":"not used");
}

static void ring_fence(int segment) {
    ring.unfenced &= ~(1u<<segment);
    ring.fence[segment] = driver.FenceSync(0x9117 /*GL_SYNC_GPU_COMMANDS_COMPLETE*/, 0);
    if(!ring.fence[segment])
        ring.lost = 1;
}

static int ring_next_segment(void) {
    const int next = (ring.segment+1)%RING_SEGMENTS;
    if(ring.unfenced & (1u<<next))
        ring_fence(next);   // the whole ring was written in one frame
    if(!ring.lost && ring.fence[next]) {
        GLenum ret = driver.ClientWaitSync(ring.fence[next], 0, 0);
        if(ret==0x911B /*GL_TIMEOUT_EXPIRED*/)
            ret = driver.ClientWaitSync(ring.fence[next], 1 /*GL_SYNC_FLUSH_COMMANDS_BIT*/, 1000000000);
        if(ret!=0x911A /*GL_ALREADY_SIGNALED*/ && ret!=0x911C /*GL_CONDITION_SATISFIED*/)
            ring.lost = 1;
        else {
            driver.DeleteSync(ring.fence[next]);
            ring.fence[next] = NULL;
        }
    }
    if(ring.lost) {
        LOGE("Vertex stream ring stopped, no fence\n");
        vertexpool.ring = 0;
        return 0;
    }
    ring.unfenced |= 1u<<ring.segment;
    ring.segment = next;
    ring.head = 0;
    if(!++ring.lap)
        ring.lap = 1;
    return 1;
}

void ring_source(glbuffer_t *buff, GLuint *real_buffer, const GLvoid **real_pointer) {
    if(vertexpool.ring && buff->ring_lap!=ring.lap && buff->size<=RING_MAX_BUFFER && frame-buff->ring_frame<=RING_COLD
        && (ring.head+buff->size<=RING_SEGMENT_SIZE || ring_next_segment())) {
        buff->ring_offset = ring.segment*(GLintptr)RING_SEGMENT_SIZE + ring.head;
        buff->ring_lap = ring.lap;
        ring.head += (buff->size+63)&~(GLsizeiptr)63;
        memcpy(ring.map+buff->ring_offset, buff->data, buff->size);
    }
    if(!vertexpool.ring || buff->ring_lap!=ring.lap) {
        buffer_settle(buff);
        return;
    }
    *real_buffer = ring.buffer;
    *real_pointer = (const GLvoid*)((uintptr_t)*real_pointer + buff->ring_offset);
}

int ring_takes_data(glbuffer_t *buff, GLsizeiptr size) {
    if(!vertexpool.ring || buff->ring_heat<RING_HOT || frame-buff->ring_frame>RING_COLD
        || !buff->real_buffer || size<=0 || size>RING_MAX_BUFFER || buff==glstate->vao->elements)
        return 0;
    buff->stale = 1;
    buff->ring_lap = 0;
    return 1;
}

int ring_takes_subdata(glbuffer_t *buff) {
    if(!vertexpool.ring)
        return 0;
    if(buff->ring_frame!=frame) {
        buff->ring_heat = (frame-buff->ring_frame<=RING_GAP)?buff->ring_heat+1:0;
        buff->ring_frame = frame;
    }
    return ring_takes_data(buff, buff->size);
}

// Pool for static meshes: vertices and indices in two large buffers. Each vertex format has a fixed area, so draws of
// different meshes differ only in the base vertex and in the place of the indices.
#define POOL_ENTRIES        16384
#define POOL_BUCKETS        16384
// copied in one frame; the rest is drawn from its own buffers until it is its turn
#define POOL_FRAME_BYTES    (1024*1024)
#define POOL_FRAME_COPIES   64
// frames without a change after which a buffer counts as static
#define POOL_AGE            8
// frames until freed space is written again; the swap chain never has that many in flight
#define POOL_DELAY          16
#define POOL_SWEEP          128
// frames after which the driver's own copy of a pooled buffer is released, and how many in one frame
#define POOL_RELEASE_AGE    60
#define POOL_RELEASES       8

enum { AREA_POSITION, AREA_NORMAL, AREA_COLOR_F, AREA_COLOR_UB, AREA_TEXCOORD, AREAS };
static const struct { GLint size; GLenum type; int normalized; int bytes; } formats[AREAS] = {
    {3, GL_FLOAT, 0, 12}, {3, GL_FLOAT, 0, 12}, {4, GL_FLOAT, 0, 16}, {4, GL_UNSIGNED_BYTE, 1, 4}, {2, GL_FLOAT, 0, 8}
};

enum { ENTRY_FREE, ENTRY_READY, ENTRY_REFUSED, ENTRY_DEAD };
typedef struct {
    unsigned int elements, vertices;    // pool ids of the source buffers
    unsigned int index_offset, position_offset;
    int          count;
    unsigned int copied;                // areas
    struct { unsigned int id, offset; } source[AREAS];
    int          first, start, min, range;
    int          state;
    int          next;
    unsigned int frame;                 // of the last copy, or of the death
} pool_entry_t;

typedef struct { int start, length; } pool_range_t;
typedef struct { pool_range_t *ranges; int count, capacity; } pool_space_t;

static struct {
    char         *map, *index_map;      // permanently mapped
    GLuint       buffer, index_buffer;
    GLintptr     offset[AREAS];
    vertexattrib_t attrib[AREAS];
    pool_entry_t *entries;
    int          *buckets;
    int          free;
    int          sweep, sweep_left;
    glbuffer_t   **owners;              // by pool id, NULL if the content is gone
    unsigned int ids, id_capacity;
    unsigned int full;                  // frame
    int          bytes, copies;
    pool_space_t vertices, indices;
    int          first, base;           // of the current draw
} pool;

// the pointer of a pooled attribute is an offset, as it is with a real buffer
static glbuffer_t no_buffer = {0};

static void space_open(pool_space_t *space, int length) {
    space->ranges = malloc(sizeof(pool_range_t));
    space->ranges[0] = (pool_range_t){0, length};
    space->count = space->capacity = 1;
}

static int space_take(pool_space_t *space, int length) {
    int best = -1;
    for(int i=0; i<space->count; ++i)
        if(space->ranges[i].length>=length && (best<0 || space->ranges[i].length<space->ranges[best].length))
            best = i;
    if(best<0)
        return -1;
    const int start = space->ranges[best].start;
    space->ranges[best].start += length;
    space->ranges[best].length -= length;
    if(!space->ranges[best].length)
        memmove(space->ranges+best, space->ranges+best+1, (--space->count-best)*sizeof(pool_range_t));
    return start;
}

static void space_give(pool_space_t *space, int start, int length) {
    int low = 0, high = space->count;
    while(low<high) {
        const int middle = (low+high)/2;
        if(space->ranges[middle].start<start) low = middle+1; else high = middle;
    }
    pool_range_t *next = space->ranges+low, *previous = next-1;
    const int joins_previous = low>0 && previous->start+previous->length==start;
    const int joins_next = low<space->count && start+length==next->start;
    if(joins_previous && joins_next) {
        previous->length += length+next->length;
        memmove(next, next+1, (--space->count-low)*sizeof(pool_range_t));
    } else if(joins_previous)
        previous->length += length;
    else if(joins_next) {
        next->start = start;
        next->length += length;
    } else {
        if(space->count==space->capacity)
            space->ranges = realloc(space->ranges, (space->capacity*=2)*sizeof(pool_range_t));
        memmove(space->ranges+low+1, space->ranges+low, (space->count++-low)*sizeof(pool_range_t));
        space->ranges[low] = (pool_range_t){start, length};
    }
}

static void pool_open(void) {
    const int64_t memory = (int64_t)sysconf(_SC_PHYS_PAGES)*sysconf(_SC_PAGESIZE);
    // 120 MB, or 60 MB on phones with 4 GB; these report less than they have
    const int vertices = (memory>=(5ll<<30))?2*1024*1024:1024*1024;
    const int indices = 4*vertices;
    if(wanted("LIBGL_VERTEXPOOL") && sizeof(void*)>=8 && memory>=(3ll<<30) && hardext.maxvattrib>8
        && driver.BufferStorage && driver.MapBufferRange && driver.FlushMappedBufferRange && driver.DrawElementsBaseVertex) {
        GLintptr size = 0;
        for(int i=0; i<AREAS; ++i) {
            pool.offset[i] = size;
            size += (GLintptr)vertices*formats[i].bytes;
        }
        pool.map = storage_open(GL_ARRAY_BUFFER, &pool.buffer, size, MAP_FLUSH_EXPLICIT);
        if(pool.map)
            pool.index_map = storage_open(GL_ELEMENT_ARRAY_BUFFER, &pool.index_buffer, indices*sizeof(GLushort), MAP_FLUSH_EXPLICIT);
        if(pool.map && !pool.index_map) {
            deleteSingleBuffer(pool.buffer);
            pool.map = NULL;
        }
        wantBufferIndex(0);
    }
    SHUT_LOGD("Vertex pool %s\n", pool.map?"open":"not used");
    if(!pool.map)
        return;
    for(int i=0; i<AREAS; ++i)
        pool.attrib[i] = (vertexattrib_t){ .size = formats[i].size, .type = formats[i].type, .normalized = formats[i].normalized,
            .enabled = 1, .buffer = &no_buffer, .pointer = (const GLvoid*)pool.offset[i],
            .real_buffer = pool.buffer, .real_pointer = (const GLvoid*)pool.offset[i] };
    pool.entries = calloc(POOL_ENTRIES, sizeof(pool_entry_t));
    pool.buckets = malloc(POOL_BUCKETS*sizeof(int));
    for(int i=0; i<POOL_BUCKETS; ++i)
        pool.buckets[i] = -1;
    for(int i=0; i<POOL_ENTRIES; ++i)
        pool.entries[i].next = i+1<POOL_ENTRIES?i+1:-1;
    space_open(&pool.vertices, vertices);
    space_open(&pool.indices, indices);
}

static unsigned int pool_id(glbuffer_t *buff) {
    if(!buff->pool_id) {
        if(++pool.ids>=pool.id_capacity) {
            pool.id_capacity = pool.id_capacity?pool.id_capacity*2:4096;
            pool.owners = realloc(pool.owners, pool.id_capacity*sizeof(glbuffer_t*));
        }
        buff->pool_id = pool.ids;
        pool.owners[pool.ids] = buff;
    }
    return buff->pool_id;
}

void vertexpool_forget(glbuffer_t *buff) {
    const unsigned int age = frame-buff->pool_frame;
    buff->pool_frame = frame;
    if(!buff->pool_id)
        return;
    pool.owners[buff->pool_id] = NULL;
    buff->pool_id = 0;
    buff->pool_released = 0;
    buff->pool_changes = (age<600)?buff->pool_changes+1:0;
    pool.sweep_left = POOL_ENTRIES;
}

static unsigned int pool_bucket(unsigned int elements, unsigned int vertices, unsigned int index_offset, unsigned int position_offset) {
    unsigned int h = elements*0x9E3779B1u ^ vertices*0x85EBCA77u ^ index_offset*0xC2B2AE3Du ^ position_offset*0x27D4EB2Fu;
    return (h^(h>>15))%POOL_BUCKETS;
}

// The driver's own copy goes; a draw that does not use the pool brings it back for good.
static int pool_release(unsigned int id) {
    glbuffer_t *buff = pool.owners[id];
    if(buff->pool_released || buff->stale || !buff->real_buffer)
        return 0;
    LOAD_GLES(glBufferData);
    bindBuffer(GL_ARRAY_BUFFER, buff->real_buffer);
    gles_glBufferData(GL_ARRAY_BUFFER, 0, NULL, buff->usage);
    buff->stale = 1;
    buff->ring_lap = 0;
    buff->pool_released = 1;
    return 1;
}

static void pool_sweep(void) {
    int releases = 0;
    for(int n=0; n<POOL_SWEEP && pool.sweep_left>0 && releases<POOL_RELEASES; ++n, --pool.sweep_left, pool.sweep = (pool.sweep+1)%POOL_ENTRIES) {
        pool_entry_t *e = pool.entries+pool.sweep;
        if(e->state==ENTRY_READY || e->state==ENTRY_REFUSED) {
            int dead = !pool.owners[e->elements] || !pool.owners[e->vertices];
            for(int a=0; a<AREAS; ++a)
                if(e->copied&(1u<<a)) dead |= !pool.owners[e->source[a].id];
            if(!dead) {
                if(e->state==ENTRY_REFUSED)
                    continue;
                if(frame-e->frame<POOL_RELEASE_AGE) {
                    pool.sweep_left = POOL_ENTRIES;
                    continue;
                }
                releases += pool_release(e->elements);
                for(int a=0; a<AREAS; ++a)
                    if(e->copied&(1u<<a)) releases += pool_release(e->source[a].id);
                continue;
            }
            int *link = pool.buckets+pool_bucket(e->elements, e->vertices, e->index_offset, e->position_offset);
            while(*link!=pool.sweep)
                link = &pool.entries[*link].next;
            *link = e->next;
            e->state = ENTRY_DEAD;
            e->frame = frame;
            pool.sweep_left = POOL_ENTRIES;
        } else if(e->state==ENTRY_DEAD) {
            if(frame-e->frame<POOL_DELAY) {
                pool.sweep_left = POOL_ENTRIES;
                continue;
            }
            if(e->range) {
                space_give(&pool.vertices, e->start, e->range);
                space_give(&pool.indices, e->first, (e->count+1)&~1);
            }
            e->state = ENTRY_FREE;
            e->next = pool.free;
            pool.free = pool.sweep;
        }
    }
}

void vertexpool_frame(void) {
    static int opened = 0;
    static EGLContext context;
    LOAD_EGL(eglGetCurrentContext);
    const EGLContext current = egl_eglGetCurrentContext();
    if(!opened && current) {
        opened = 1;
        context = current;
        driver_open();
        ring_open();
        pool_open();
    }
    // the mappings belong to the context they were made in
    const int usable = opened && current==context;
    vertexpool.ring = usable && ring.map && !ring.lost;
    vertexpool.on = usable && pool.map;
    ++frame;
    if(vertexpool.ring)
        while(ring.unfenced)
            ring_fence(__builtin_ctz(ring.unfenced));
    pool.bytes = pool.copies = 0;
    if(vertexpool.on && pool.sweep_left>0)
        pool_sweep();
}

static int pool_static(const glbuffer_t *buff) {
    return buff->real_buffer && buff->usage==GL_STATIC_DRAW && !buff->mapped && buff->pool_changes<3
        && frame-buff->pool_frame>=POOL_AGE;
}

static void pool_copy(GLenum target, GLintptr offset, const void *data, GLsizeiptr size) {
    const int vertices = target==GL_ARRAY_BUFFER;
    memcpy((vertices?pool.map:pool.index_map)+offset, data, size);
    bindBuffer(target, vertices?pool.buffer:pool.index_buffer);
    driver.FlushMappedBufferRange(target, offset, size);
    pool.bytes += size;
    ++pool.copies;
}

static int pool_waits(void) {
    return pool.bytes>=POOL_FRAME_BYTES || pool.copies>=POOL_FRAME_COPIES;
}

static int pool_enter(glbuffer_t *elements, const vertexattrib_t *position, unsigned int index_offset, GLsizei count) {
    if(!pool_static(elements) || !pool_static(position->source) || pool.free<0 || frame-pool.full<600 || pool_waits())
        return -1;
    const unsigned int position_offset = (uintptr_t)position->real_pointer;
    const GLushort *indices = (const GLushort*)((const char*)elements->data+index_offset);
    int min = 65535, max = 0;
    for(int i=0; i<count; ++i) {
        if(indices[i]<min) min = indices[i];
        if(indices[i]>max) max = indices[i];
    }
    int range = max-min+1;
    int start = -1, first = -1;
    if(position_offset+(max+1)*(GLsizeiptr)formats[AREA_POSITION].bytes<=position->source->size) {
        start = space_take(&pool.vertices, range);
        first = space_take(&pool.indices, (count+1)&~1);
        if(start<0 || first<0) {
            if(start>=0) space_give(&pool.vertices, start, range);
            if(first>=0) space_give(&pool.indices, first, (count+1)&~1);
            if(range>1024)
                elements->pool_changes = 3; // one large mesh must not close the pool for the others
            else
                pool.full = frame;
            return -1;
        }
        pool_copy(GL_ELEMENT_ARRAY_BUFFER, first*(GLintptr)sizeof(GLushort), indices, count*sizeof(GLushort));
    } else
        range = 0;
    const int i = pool.free;
    pool_entry_t *e = pool.entries+i;
    pool.free = e->next;
    memset(e, 0, sizeof(*e));
    e->elements = pool_id(elements);
    e->vertices = pool_id(position->source);
    e->index_offset = index_offset;
    e->position_offset = position_offset;
    e->count = count;
    e->first = first;
    e->start = start;
    e->min = min;
    e->range = range;
    e->state = range?ENTRY_READY:ENTRY_REFUSED;
    e->frame = frame;
    int *bucket = pool.buckets+pool_bucket(e->elements, e->vertices, index_offset, position_offset);
    e->next = *bucket;
    *bucket = i;
    pool.sweep_left = POOL_ENTRIES;
    return i;
}

static int pool_find(glbuffer_t *elements, const vertexattrib_t *position, unsigned int index_offset, GLsizei count) {
    const unsigned int position_offset = (uintptr_t)position->real_pointer;
    #define MATCHES(e) ((e)->elements==elements->pool_id && (e)->vertices==position->source->pool_id && (e)->index_offset==index_offset \
        && (e)->position_offset==position_offset && (e)->count==count)
    if(elements->pool_id && position->source->pool_id) {
        int i = elements->pool_hint;
        if(MATCHES(pool.entries+i) && pool.entries[i].state!=ENTRY_FREE)
            return i;
        for(i = pool.buckets[pool_bucket(elements->pool_id, position->source->pool_id, index_offset, position_offset)]; i>=0; i = pool.entries[i].next)
            if(MATCHES(pool.entries+i))
                return elements->pool_hint = i;
    }
    #undef MATCHES
    const int i = pool_enter(elements, position, index_offset, count);
    if(i>=0)
        elements->pool_hint = i;
    return i;
}

unsigned int vertexpool_select(const int *va_size, GLsizei count, GLenum type, const GLvoid *indices) {
    glbuffer_t *elements = glstate->vao->elements;
    if(type!=GL_UNSIGNED_SHORT || count<=0 || !elements || !elements->real_buffer || elements->mapped || !elements->data
        || (const char*)indices<(const char*)elements->data)
        return 0;
    const uintptr_t index_offset = (uintptr_t)indices-(uintptr_t)elements->data;
    if(index_offset+count*sizeof(GLushort)>elements->size || (index_offset&1))
        return 0;
    const vertexattrib_t *va = glstate->vao->vertexattrib;
    unsigned int mask = 0;
    int area_of[ARB_MULTITEXCOORD0+1];
    for(int i=0; i<hardext.maxvattrib; ++i) {
        const vertexattrib_t *w = va+i;
        if(!va_size[i] || !w->enabled)
            continue;
        int area = -1;
        switch(i) {
            case ARB_VERTEX: area = AREA_POSITION; break;
            case ARB_NORMAL: area = AREA_NORMAL; break;
            case ARB_COLOR: area = (w->type==GL_FLOAT)?AREA_COLOR_F:AREA_COLOR_UB; break;
            case ARB_MULTITEXCOORD0: area = AREA_TEXCOORD; break;
        }
        if(area<0 || !w->real_buffer || !w->source || w->source->real_buffer!=w->real_buffer || w->source->mapped
            || w->divisor || w->integer || w->size!=formats[area].size || w->type!=formats[area].type
            || (w->type!=GL_FLOAT && !w->normalized) || (w->stride && w->stride!=formats[area].bytes))
            return 0;
        area_of[i] = area;
        mask |= 1u<<i;
    }
    if(!(mask&(1u<<ARB_VERTEX)))
        return 0;
    const int found = pool_find(elements, va+ARB_VERTEX, index_offset, count);
    if(found<0)
        return 0;
    pool_entry_t *e = pool.entries+found;
    if(e->state!=ENTRY_READY)
        return 0;
    for(unsigned int m=mask; m; m&=m-1) {
        const int i = __builtin_ctz(m);
        const int area = area_of[i];
        const vertexattrib_t *w = va+i;
        const unsigned int offset = (uintptr_t)w->real_pointer;
        if(!(e->copied&(1u<<area))) {
            const int bytes = formats[area].bytes;
            if(!pool_static(w->source) || offset+(e->min+e->range)*(GLsizeiptr)bytes>w->source->size || pool_waits())
                return 0;
            pool_copy(GL_ARRAY_BUFFER, pool.offset[area]+e->start*(GLintptr)bytes,
                (const char*)w->source->data+offset+e->min*(GLintptr)bytes, e->range*(GLsizeiptr)bytes);
            e->source[area].id = pool_id(w->source);
            e->source[area].offset = offset;
            e->copied |= 1u<<area;
            e->frame = frame;
        } else if(e->source[area].id!=w->source->pool_id || e->source[area].offset!=offset)
            return 0;
        vertexpool.attrib[i] = pool.attrib+area;
    }
    pool.first = e->first;
    pool.base = e->start-e->min;
    return mask;
}

void vertexpool_draw(GLenum mode, GLsizei count) {
    bindBuffer(GL_ELEMENT_ARRAY_BUFFER, pool.index_buffer);
    driver.DrawElementsBaseVertex(mode, count, GL_UNSIGNED_SHORT, (const void*)(pool.first*(uintptr_t)sizeof(GLushort)), pool.base);
    wantBufferIndex(0);
}
