CC = gcc
CPPFLAGS = -D_POSIX_C_SOURCE=200809L
CFLAGS = -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror

build/paging: src/paging.c | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) $< $(LDLIBS) -o $@

build:
	mkdir -p $@

.PHONY: check clean
check: build/paging
	python3 scripts/verify.py

clean:
	$(RM) build/paging
