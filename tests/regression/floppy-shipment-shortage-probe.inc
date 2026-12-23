	if (const char *outputPath = getenv("DUNE_SHIPMENT_PROBE_OUT")) {
		FILE *file = fopen(outputPath, "w");
		FILE *input = fopen(getenv("DUNE_SHIPMENT_PROBE_DS"), "rb");
		if (!file || !input || fread(_state.vars, 1, sizeof(_state.vars), input) != sizeof(_state.vars)) exit(21);
		fclose(input);
		byte seed[sizeof(_state.vars)];
		memcpy(seed, _state.vars, sizeof(seed));
		for (uint stock : {0u, 20u, 54u, 125u}) {
			memcpy(_state.vars, seed, sizeof(seed));
			_state.setW(0xa0, stock);
			_state.setW(0xbc, 435);
			_state.setW(0x1170, 7);
			_state.setB(0xbf, 0); // no preceding short shipment
			_state.setB(0x1008 + 15, 0); // no character-settle side effect
			_world.shipSpice(54);
			fprintf(file, "%u %u %u %u %u\n", stock, 54u, _state.w(0xa0), _state.w(0x1170), _state.b(0xbe));
		}
		fclose(file);
		exit(0);
	}
