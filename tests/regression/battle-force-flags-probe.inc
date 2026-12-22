	if (const char *outputPath = getenv("DUNE_BATTLE_FLAG_OUT")) {
		FILE *file = fopen(outputPath, "w"); if (!file) exit(20);
		if (!loadDialogue()) exit(22);
		const char *snapshot = getenv("DUNE_BATTLE_FLAG_DS");
		if (!snapshot) exit(21);
		FILE *input = fopen(snapshot, "rb");
		if (!input || fread(_state.vars, 1, sizeof(_state.vars), input) != sizeof(_state.vars)) exit(21);
		fclose(input);
		byte seed[sizeof(_state.vars)]; memcpy(seed, _state.vars, sizeof(seed));
		for (uint speech : {0u, 0x400u}) for (uint stale : {0u, 0x400u}) {
			memcpy(_state.vars, seed, sizeof(seed));
			const uint place = 2, loc = Location::kTableOffset + place * Location::kRecordSize;
			byte *t = _state.vars + World::kTroopTable; memset(t, 0, World::kTroopSize);
			t[0] = 1; t[3] = 4; t[21] = 50; t[23] = 50; t[26] = 100;
			WRITE_LE_UINT16(t+4, (uint16)loc); WRITE_LE_UINT16(t+0x12, speech);
			_state.vars[loc+9] = 1; _state.setW(0x5c,0); _state.setW(0x5e,stale);
			uint h=0, f=0; _world.battleForces(place, h, f);
			fprintf(file, "%u %u %u %u %d\n", speech, stale, _state.w(0x5c), _state.w(0x5e), _conditions->evaluate(296, _state));
		}
		fclose(file); exit(0);
	}
