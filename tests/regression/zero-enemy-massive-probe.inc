	// Private staged probe; never used in a normal game.
	if (const char *outputPath = getenv("DUNE_ZERO_FORCE_OUT")) {
		FILE *input = fopen(getenv("DUNE_ZERO_FORCE_DS"), "rb");
		byte seed[sizeof(_state.vars)];
		if (!input || fread(seed, 1, sizeof(seed), input) != sizeof(seed) || fclose(input)) exit(21);
		FILE *out = fopen(outputPath, "w");
		if (!out) exit(22);
		ConfMan.setInt("dune_rng_seed", 0);
		for (uint job : {4u, 6u}) for (uint population : {100u, 0u}) {
			memcpy(_state.vars, seed, sizeof(seed));
			const uint place = 2, loc = Location::kTableOffset + place * Location::kRecordSize;
			byte *t = _state.vars + World::kTroopTable;
			memset(t, 0, World::kTroopSize);
			t[0] = 1; t[3] = job; t[21] = 50; t[23] = 50; t[26] = population;
			WRITE_LE_UINT16(t + 4, loc);
			_state.vars[loc + 8] = 3; _state.vars[loc + 9] = 1; _state.vars[loc + 10] = 2;
			_state.setW(0x114e, loc);
			_state.setB(7, place + 1); _state.setB(8, 3);
			_world.seedRandom();
			const bool won = _world.massiveAttack(place);
			fprintf(out, "%u %u %u %u %u %u\n", job, population, won ? 1 : 0,
			        _state.vars[loc + 10], _state.w(0x94), _state.w(0x96));
		}
		fclose(out); exit(0);
	}
