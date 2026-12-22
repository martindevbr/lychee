/* The same as postgres.lych with libpq: cc -O2 postgres.c -o postgres /usr/lib/x86_64-linux-gnu/libpq.so.5
   The few functions are declared here, so that the headers of libpq need not be installed. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct pg_conn PGconn;
typedef struct pg_result PGresult;
PGconn *PQconnectdb(const char *);
int PQstatus(const PGconn *);
char *PQerrorMessage(const PGconn *);
PGresult *PQexec(PGconn *, const char *);
PGresult *PQexecParams(PGconn *, const char *, int, const unsigned *, const char *const *, const int *, const int *, int);
int PQsendQueryParams(PGconn *, const char *, int, const unsigned *, const char *const *, const int *, const int *, int);
int PQresultStatus(const PGresult *);
int PQntuples(const PGresult *);
char *PQgetvalue(const PGresult *, int, int);
void PQclear(PGresult *);

static double now(void) {
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}

static PGresult *ok(PGconn *c, PGresult *r) {
	int s = PQresultStatus(r);
	if (s != 1 && s != 2) {
		fprintf(stderr, "%s", PQerrorMessage(c));
		exit(1);
	}
	return r;
}

int main(int argc, char **argv) {
	PGconn *c = PQconnectdb(argv[1]);
	if (PQstatus(c) != 0) {
		fprintf(stderr, "%s", PQerrorMessage(c));
		return 1;
	}
	const char *way = argv[2];
	int n = atoi(argv[3]);
	char a[40], b[40];
	const char *args[2] = {a, b};
	long seen = 0;
	double t0 = now();
	if (!strcmp(way, "one")) {
		for (int i = 0; i < n; i++) {
			sprintf(a, "%d", i % 1000 + 1);
			PGresult *r = ok(c, PQexecParams(c, "select id, name, price, note from items where id = $1", 1, NULL, args, NULL, NULL, 0));
			seen += strlen(PQgetvalue(r, 0, 1));
			PQclear(r);
		}
	}
	if (!strcmp(way, "rows")) {
		sprintf(a, "%d", n);
		PGresult *r = ok(c, PQexecParams(c, "select id, name, price, note from items limit $1", 1, NULL, args, NULL, NULL, 0));
		for (int i = 0; i < PQntuples(r); i++) seen += strlen(PQgetvalue(r, i, 1));
		PQclear(r);
	}
	if (!strcmp(way, "insert")) {
		PQclear(ok(c, PQexec(c, "begin")));
		for (int i = 0; i < n; i++) {
			sprintf(a, "name %d", i);
			strcpy(b, "1.5");
			PQclear(ok(c, PQexecParams(c, "insert into fresh (name, price) values ($1, $2)", 2, NULL, args, NULL, NULL, 0)));
		}
		PQclear(ok(c, PQexec(c, "commit")));
		seen = n;
	}
	printf("%.0f %ld\n", now() - t0, seen);
	return 0;
}
