// OPENMW_ANDROID_GL4ES_VERTEX_POOL
#ifndef _GL4ES_VERTEXPOOL_H_
#define _GL4ES_VERTEXPOOL_H_

#include "buffers.h"

typedef struct {
    int             ring;       // changed vertex buffers may go through the ring
    int             on;         // static meshes may be drawn from the pool
    int             pending;    // a glDrawElements that may use the pool is being set up
    unsigned int    mask;       // attributes the current draw takes from the pool, 0 if it does not use it
    const vertexattrib_t *attrib[MAX_VATTRIB];
} vertexpool_t;

extern vertexpool_t vertexpool;

// after the buffer swap
void vertexpool_frame(void);

// Ring: a stale buffer has its latest content only in the CPU copy.
// A glBufferData or glBufferSubData of an array buffer; returns 1 if the driver does not need the new content.
int ring_takes_data(glbuffer_t *buff, GLsizeiptr size);
int ring_takes_subdata(glbuffer_t *buff);
// replaces buffer and pointer of a stale buffer by its copy in the ring, or brings real_buffer up to date
void ring_source(glbuffer_t *buff, GLuint *real_buffer, const GLvoid **real_pointer);
// brings real_buffer up to date
void buffer_settle(glbuffer_t *buff);

// Pool
// the content of the buffer changes or the buffer is deleted
void vertexpool_forget(glbuffer_t *buff);
unsigned int vertexpool_select(const int *va_size, GLsizei count, GLenum type, const GLvoid *indices);
void vertexpool_draw(GLenum mode, GLsizei count);

#endif
