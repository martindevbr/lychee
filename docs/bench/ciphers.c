// The two ciphers of OpenSSL as ciphers.lych uses those of std/crypto, but with the key set up
// once and one buffer for the output. For Linux; ciphers.py builds it. The functions are declared
// here because the headers of OpenSSL are often not installed.
//   gcc -O2 docs/bench/ciphers.c -o ciphers -l:libcrypto.so.3
#include <stdio.h>
#include <string.h>
#include <time.h>

void *EVP_CIPHER_CTX_new(void);
const void *EVP_aes_128_gcm(void);
const void *EVP_chacha20_poly1305(void);
int EVP_EncryptInit_ex(void *, const void *, void *, const unsigned char *, const unsigned char *);
int EVP_EncryptUpdate(void *, unsigned char *, int *, const unsigned char *, int);
int EVP_EncryptFinal_ex(void *, unsigned char *, int *);
int EVP_CIPHER_CTX_ctrl(void *, int, int, void *);

static double now(void) {
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static unsigned char in[16384], out[16400];

int main(int argc, char **argv) {
	unsigned char key[32] = {1}, iv[12] = {2}, aad[13] = {3}, tag[16];
	int len, aes = !strcmp(argv[1], "aes");
	void *x = EVP_CIPHER_CTX_new();
	EVP_EncryptInit_ex(x, aes ? EVP_aes_128_gcm() : EVP_chacha20_poly1305(), 0, key, iv);
	for (int turn = 0; turn < 8; turn++) {
		double t = now();
		long n = 0;
		while (now() - t < 25) {
			for (int i = 0; i < 50; i++) {
				EVP_EncryptInit_ex(x, 0, 0, 0, iv);
				EVP_EncryptUpdate(x, 0, &len, aad, 13);
				EVP_EncryptUpdate(x, out, &len, in, 16384);
				EVP_EncryptFinal_ex(x, out + len, &len);
				EVP_CIPHER_CTX_ctrl(x, 16, 16, tag);
			}
			n += 50;
		}
		printf("%.0f\n", n * 16.384 / (now() - t));
	}
}
