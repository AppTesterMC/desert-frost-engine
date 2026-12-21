	// Private observation only: the source snapshot is never changed here.
	if (const char *path = getenv("DUNE_ATOMICS_SNAPSHOT")) {
		FILE *file = fopen(path, "wb");
		if (!file || fwrite(_state.vars, 1, sizeof(_state.vars), file) != sizeof(_state.vars))
			exit(41);
		fclose(file);
	}
