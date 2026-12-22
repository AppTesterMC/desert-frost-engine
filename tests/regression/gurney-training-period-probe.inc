	// Private test-only continuation from a captured original floppy DS.
	if (const char *inputPath = getenv("DUNE_TRAIN_PROBE_DS")) {
		const char *outputPath = getenv("DUNE_TRAIN_PROBE_OUT");
		FILE *input = fopen(inputPath, "rb");
		if (!input || fread(_state.vars, 1, 4718, input) != 4718) exit(41);
		fclose(input);
		// Optional synthetic comparison: Gurney is not settled in the place.
		if (const char *testCase = getenv("DUNE_TRAIN_PROBE_CASE")) {
			if (Common::String(testCase) == "absent") _state.setW(0x101a, 0);
			if (Common::String(testCase) == "desert") _state.setW(0x101a, 0x1700);
		}
		const char *beforePath = getenv("DUNE_TRAIN_PROBE_BEFORE");
		FILE *before = beforePath ? fopen(beforePath, "wb") : nullptr;
		if (!before || fwrite(_state.vars, 1, 4718, before) != 4718) exit(42);
		fclose(before);
		_world.advanceTime(1);
		FILE *output = outputPath ? fopen(outputPath, "wb") : nullptr;
		if (!output || fwrite(_state.vars, 1, 4718, output) != 4718) exit(43);
		fclose(output);
		exit(0);
	}
