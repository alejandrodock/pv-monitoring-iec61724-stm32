/* Llamadas mínimas al sistema para newlib-nano (sin sistema operativo) */
#include <errno.h>
#include <stdint.h>
#include <sys/stat.h>

extern uint8_t _end;     /* Fin de .bss (definido en el linker script) */
extern uint8_t _estack;  /* Tope de la pila */
extern uint32_t _Min_Stack_Size;

static uint8_t *heap_end = NULL;

void *_sbrk(ptrdiff_t incr)
{
    const uint8_t *max_heap = &_estack - (uint32_t)&_Min_Stack_Size;
    uint8_t *prev;

    if (heap_end == NULL)
    {
        heap_end = &_end;
    }
    if (heap_end + incr > max_heap)
    {
        errno = ENOMEM;
        return (void *)-1;
    }
    prev = heap_end;
    heap_end += incr;
    return prev;
}

int _close(int file) { (void)file; return -1; }
int _fstat(int file, struct stat *st) { (void)file; st->st_mode = S_IFCHR; return 0; }
int _isatty(int file) { (void)file; return 1; }
int _lseek(int file, int ptr, int dir) { (void)file; (void)ptr; (void)dir; return 0; }
int _read(int file, char *ptr, int len) { (void)file; (void)ptr; (void)len; return 0; }
int _getpid(void) { return 1; }
int _kill(int pid, int sig) { (void)pid; (void)sig; errno = EINVAL; return -1; }
void _exit(int status) { (void)status; while (1) { } }
