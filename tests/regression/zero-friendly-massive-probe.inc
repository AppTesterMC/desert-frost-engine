	// Private staged probe; never used in a normal game.
	if (const char *outputPath = getenv("DUNE_ZERO_FORCE_OUT")) {
		FILE *input = fopen(getenv("DUNE_ZERO_FORCE_DS"), "rb");
		byte seed[sizeof(_state.vars)];
		if (!input || fread(seed, 1, sizeof(seed), input) != sizeof(seed) || fclose(input)) exit(21);
		FILE *out = fopen(outputPath, "w"); if (!out) exit(22);
		// With the assisted campaign seed mode, this gives an initial
		// Harkonnen strike and a zero masked roll for the captured troop.
		ConfMan.setInt("dune_rng_seed", 141);
		for (uint job : {4u, 6u}) {
			memcpy(_state.vars, seed, sizeof(seed));
			const uint place = 2, loc = Location::kTableOffset + place * Location::kRecordSize;
			byte *a = _state.vars + World::kTroopTable, *b = a + World::kTroopSize;
			memset(a, 0, 2 * World::kTroopSize);
			a[0] = 1; a[1] = 2; a[3] = job; a[21] = 50; a[23] = 50;
			b[0] = 2; b[3] = 4; b[0x10] = 0x80; b[21] = 50; b[23] = 50; b[26] = 100;
			WRITE_LE_UINT16(a + 4, loc); WRITE_LE_UINT16(b + 4, loc);
			_state.vars[loc + 8] = 3; _state.vars[loc + 9] = 1; _state.vars[loc + 10] = 2;
			_state.setW(0x114e, loc); _state.setB(7, place + 1); _state.setB(8, 3);
			_world.seedRandom();
			const bool won = _world.massiveAttack(place);
			fprintf(out, "%u %u %u %u %u %u %u %u\n", job, won ? 1 : 0,
			        _state.vars[loc + 10], _state.w(0x94), _state.w(0x96), a[3], a[26], a[25]);
		}
		fclose(out); exit(0);
	}
