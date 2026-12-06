CC = clang
CFLAGS = -Wall -O3 -fno-stack-protector -nostdlib

all: dark_kernel_bin

dark_kernel_bin: dark_os_kernel.c
	$(CC) $(CFLAGS) dark_os_kernel.c -o dark_kernel_bin

clean:
	rm -f dark_kernel_bin
