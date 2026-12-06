/* 
 * DarkOS Bare-Metal Kernel Prototype (C)
 * Um kernel minimalista que pode rodar em modo protegido (ou simulado)
 */

#define DARK_MAGIC 0xDA720522

struct KernelHeader {
    unsigned int magic;
    unsigned int version;
    char system_name[16];
};

void kernel_main(void) {
    struct KernelHeader header;
    header.magic = DARK_MAGIC;
    header.version = 1;
    
    // Copia o nome do sistema byte a byte para evitar strings óbvias na binária
    header.system_name[0] = 'D';
    header.system_name[1] = 'A';
    header.system_name[2] = 'R';
    header.system_name[3] = 'K';
    header.system_name[4] = '_';
    header.system_name[5] = 'O';
    header.system_name[6] = 'S';
    header.system_name[7] = '\0';

    // Aqui entrariam as rotinas de interrupção, gerenciamento de memória 
    // e o interpretador de opcodes em C de baixo nível.
}

int main(int argc, char *argv[]) {
    kernel_main();
    return 0;
}
