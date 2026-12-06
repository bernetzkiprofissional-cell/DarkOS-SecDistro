/* 
 * DarkOS Advanced Kernel Prototype (C)
 * Inclui: Gerenciamento de Memória Primitivo e Criptografia Prorietária
 */

static unsigned char memory_pool[4096];
static unsigned int mem_head = 0;

void* dark_alloc(unsigned int size) {
    if (mem_head + size > 4096) {
        return (void*)0;
    }
    void* ptr = &memory_pool[mem_head];
    mem_head += size;
    return ptr;
}

void dark_encrypt_block(unsigned char *data, unsigned int len, unsigned char key) {
    for (unsigned int i = 0; i < len; i++) {
        data[i] = (data[i] ^ key) + (i % 7);
        data[i] = (data[i] << 3) | (data[i] >> 5);
    }
}

void dark_decrypt_block(unsigned char *data, unsigned int len, unsigned char key) {
    for (unsigned int i = 0; i < len; i++) {
        data[i] = (data[i] >> 3) | (data[i] << 5);
        data[i] = (data[i] - (i % 7)) ^ key;
    }
}

// Entrypoint para -nostdlib (evita o aviso de linkagem e permite execução bare-metal)
void _start(void) {
    unsigned char *buffer = (unsigned char*) dark_alloc(64);
    if (!buffer) {
        return;
    }

    char *secret = "DARK_OS_ACTIVE";
    unsigned int i = 0;
    while (secret[i] != '\0' && i < 63) {
        buffer[i] = secret[i];
        i++;
    }
    buffer[i] = '\0';

    dark_encrypt_block(buffer, i, 0x5A);
    dark_decrypt_block(buffer, i, 0x5A);

    // Syscall de saída (exit no Linux ARM64/x86 simulado ou loop infinito de halt)
    #if defined(__aarch64__)
    __asm__ volatile("mov x8, #93\n\t" "mov x0, #0\n\t" "svc #0");
    #elif defined(__x86_64__)
    __asm__ volatile("mov $60, %rax\n\t" "xor %rdi, %rdi\n\t" "syscall");
    #else
    while(1);
    #endif
}
